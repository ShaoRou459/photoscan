import base64
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import cv2
import numpy as np
from PIL import Image

import scanner


ROOT = Path(__file__).resolve().parents[1]
POWERSHELL = shutil.which("powershell") or shutil.which("pwsh")
MODEL_SUBPATH = Path(".local/share/photoscan/models/face_detection_yunet.onnx")


class ScannerTests(unittest.TestCase):
    @unittest.skipUnless(os.environ.get("PHOTOSCAN_TEST_SANE") == "1",
                         "Set PHOTOSCAN_TEST_SANE=1 to exercise an installed scanimage")
    def test_installed_sane_virtual_scanner(self):
        with TemporaryDirectory() as folder, patch.dict(os.environ, SANE_CONFIG_DIR=folder):
            (Path(folder) / "dll.conf").write_text("test\n", encoding="ascii")
            self.assertIn(scanner.Scanner("test:0", "test:0"), scanner.find_scanners())
            scan = scanner.scan_to_image("test:0", dpi=150, timeout=15)
            self.assertGreater(scan.size, 0)
            self.assertEqual(scan.shape[2], 3)

    def test_sane_discovery_and_flatbed_fallback(self):
        devices = "device `usb:0'\ndevice `v4l:0'\ndevice `airscan:0'\n"
        pixels = np.full((20, 30, 3), (10, 20, 30), dtype=np.uint8)
        encoded = cv2.imencode(".png", pixels)[1].tobytes()
        results = [
            subprocess.CompletedProcess([], 0, devices, ""),
            subprocess.CompletedProcess([], 1, b"", b"Unknown source"),
            subprocess.CompletedProcess([], 0, encoded, b""),
        ]
        for platform in ("linux", "darwin"):
            with self.subTest(platform=platform), patch.object(scanner, "platform", platform), \
                    patch.object(scanner.subprocess, "run", side_effect=results) as command:
                self.assertEqual([device.device_id for device in scanner.find_scanners()],
                                 ["airscan:0", "usb:0"])
                np.testing.assert_array_equal(scanner.scan_to_image("usb:0", 600), pixels)
                self.assertEqual(command.call_args_list[1].args[0],
                                 ["scanimage", "-d", "usb:0", "--resolution", "600",
                                  "--format=png", "--mode=color", "--source=Flatbed"])
                self.assertEqual(command.call_args_list[2].args[0],
                                 command.call_args_list[1].args[0][:-1])

    def test_sane_missing_backend_and_invalid_scan(self):
        with patch.object(scanner, "platform", "darwin"):
            with patch.object(scanner.subprocess, "run", side_effect=FileNotFoundError):
                self.assertEqual(scanner.find_scanners(), [])
            result = subprocess.CompletedProcess([], 0, b"garbled image", b"")
            with patch.object(scanner.subprocess, "run", return_value=result):
                with self.assertRaisesRegex(RuntimeError, "unreadable"):
                    scanner.scan_to_image("usb:0")

    def test_wia_discovery_arguments_and_duplicate_names(self):
        devices = [{"id": "ID1", "name": "Épreuve"}, {"id": "ID2", "name": "Épreuve"}]
        result = subprocess.CompletedProcess([], 0, json.dumps(devices, ensure_ascii=False), "")
        with patch.object(scanner, "platform", "win32"), \
                patch.object(scanner.subprocess, "run", return_value=result) as command:
            self.assertEqual(scanner.find_scanners(), [scanner.Scanner("ID1", "Épreuve [ID1]"),
                                                       scanner.Scanner("ID2", "Épreuve [ID2]")])
        self.assertEqual(command.call_args.kwargs["env"]["PHOTOSCAN_WIA_ACTION"], "list")
        self.assertEqual(command.call_args.kwargs["encoding"], "utf-8")
        args = command.call_args.args[0]
        self.assertTrue(args[0].endswith("powershell.exe"))
        self.assertEqual(args[1:5], ["-NoProfile", "-NonInteractive", "-STA", "-EncodedCommand"])
        script = base64.b64decode(args[5]).decode("utf-16-le")
        self.assertEqual(script, (ROOT / "scan-wia.ps1").read_text(encoding="utf-8"))

    @unittest.skipUnless(POWERSHELL, "PowerShell is required to execute the WIA script")
    def test_wia_script_and_python_backend_together(self):
        real_run = subprocess.run
        fixture = (ROOT / "tests" / "mock-wia.ps1").read_text(encoding="utf-8")
        with TemporaryDirectory() as folder:
            bmp = Path(folder) / "example scan.bmp"
            Image.new("RGB", (30, 20), (30, 20, 10)).save(bmp)
            transfer_path = None

            def run_mock_wia(args, **options):
                nonlocal transfer_path
                options["env"]["PHOTOSCAN_TEST_BMP"] = str(bmp)
                transfer_path = options["env"].get("PHOTOSCAN_WIA_OUTPUT")
                script = base64.b64decode(args[-1]).decode("utf-16-le")
                encoded = base64.b64encode((fixture + "\n" + script).encode("utf-16-le")).decode("ascii")
                host_flags = ["-STA"] if os.name == "nt" else []
                return real_run([POWERSHELL, "-NoProfile", "-NonInteractive", *host_flags,
                                 "-EncodedCommand", encoded], **options)

            with patch.object(scanner, "platform", "win32"), \
                    patch.object(scanner.subprocess, "run", side_effect=run_mock_wia):
                self.assertEqual(scanner.find_scanners(), [scanner.Scanner("flatbed {01}", "Épreuve"),
                                                           scanner.Scanner("legacy {02}", "Legacy scanner")])
                for device in ("flatbed {01}", "legacy {02}"):
                    with self.subTest(device=device):
                        image = scanner.scan_to_image(device, dpi=600)
                        self.assertEqual(image.shape, (20, 30, 3))
                        self.assertEqual(tuple(image[0, 0]), (10, 20, 30))
                        self.assertFalse(Path(transfer_path).parent.exists())
                with self.assertRaisesRegex(RuntimeError, "unavailable"):
                    scanner.scan_to_image("missing scanner")
                with self.assertRaisesRegex(RuntimeError, r"1200 DPI\. Supported: 150, 300, 600 DPI"):
                    scanner.scan_to_image("flatbed {01}", dpi=1200)
                with patch.dict(os.environ, PHOTOSCAN_TEST_MISSING_EXTENT="1"), \
                        self.assertRaisesRegex(RuntimeError, "does not expose the scan area setting"):
                    scanner.scan_to_image("flatbed {01}", dpi=600)
                with patch.dict(os.environ, PHOTOSCAN_TEST_NO_SCANNERS="1"):
                    self.assertEqual(scanner.find_scanners(), [])


class PhotoTests(unittest.TestCase):
    def test_detect_and_crop_demo_sheet(self):
        gui = runpy.run_path(str(ROOT / "photoscan"))
        with Image.open(ROOT / "screenshots" / "demo_sheet.jpg") as sheet:
            scan = cv2.cvtColor(np.asarray(sheet), cv2.COLOR_RGB2BGR)
        regions = gui["detect_photos"](scan)
        self.assertEqual(len(regions), 3)
        for region in regions:
            self.assertGreater(gui["crop_rotated"](scan, region).size, 0)
        self.assertIsNotNone(gui["get_orientation_ns"]())

    def test_cli_unicode_paths_and_rotation(self):
        with TemporaryDirectory() as folder:
            base = Path(folder) / "photos Épreuve"
            base.mkdir()
            landscape = base / "été.jpg"
            pixels = np.zeros((180, 300, 3), dtype=np.uint8)
            pixels[:90, :] = (30, 70, 30)
            pixels[90:, :] = (55, 165, 235)
            Image.fromarray(pixels).save(landscape)
            neutral = base / "gris.png"
            Image.new("RGB", (300, 180), (127, 127, 127)).save(neutral)
            invalid = base / "vide.jpg"
            invalid.touch()
            original = landscape.read_bytes()
            output = base / "Résultats"
            model_home = Path(folder) / "Profil Épreuve"
            cached_model = Path.home() / MODEL_SUBPATH
            if cached_model.is_file():
                (model_home / MODEL_SUBPATH).parent.mkdir(parents=True)
                shutil.copy2(cached_model, model_home / MODEL_SUBPATH)

            def run(*args):
                launcher = ("import runpy, sys; from pathlib import Path; "
                            "home = Path(sys.argv[1]); sys.argv = sys.argv[2:]; "
                            "Path.home = classmethod(lambda cls: home); "
                            "runpy.run_path(sys.argv[0], run_name='__main__')")
                return subprocess.run([sys.executable, "-c", launcher, str(model_home),
                                       str(ROOT / "photo-orient"), *args],
                                      check=True, capture_output=True, encoding="utf-8",
                                      env=dict(os.environ, PYTHONIOENCODING="utf-8"), timeout=90).stdout

            self.assertIn("rotate 180°", run(str(base), "--out", output.name, "--dry-run"))
            self.assertFalse(output.exists())
            self.assertIn("unreadable, skipped", run(str(base), "--out", output.name))
            self.assertEqual((output / neutral.name).read_bytes(), neutral.read_bytes())
            with Image.open(output / landscape.name) as rotated:
                self.assertGreater(rotated.getpixel((150, 20))[2], rotated.getpixel((150, 160))[2])
            run(str(landscape))
            self.assertTrue((base / "été_fixed.jpg").is_file())
            self.assertEqual(landscape.read_bytes(), original)


if __name__ == "__main__":
    unittest.main()
