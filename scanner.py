"""Flatbed scanner discovery and acquisition through SANE or Windows WIA."""

import base64
from collections import Counter
from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import subprocess
from sys import platform
from tempfile import TemporaryDirectory

import cv2
import numpy as np


@dataclass(frozen=True)
class Scanner:
    device_id: str
    name: str


def find_scanners():
    if platform == "win32":
        devices = json.loads(_run_wia("list", timeout=25))
        names = Counter(device["name"] for device in devices)
        scanners = []
        for device in devices:
            device_id, name = device["id"], device["name"]
            if names[name] > 1:
                name = f"{name} [{device_id}]"
            scanners.append(Scanner(device_id, name))
        return scanners

    try:
        out = subprocess.run(["scanimage", "-L"], capture_output=True,
                             text=True, errors="replace", timeout=25).stdout
    except (subprocess.SubprocessError, FileNotFoundError):
        return []

    def rank(device):
        name = device.lower()
        return (not any(backend in name for backend in ("airscan", "escl", "hpaio")), device)

    devices = re.findall(r"device `([^']+)'", out)
    devices = sorted((d for d in devices if not d.lower().startswith("v4l:")), key=rank)
    return [Scanner(device, device) for device in devices]


def _run_wia(operation, *, timeout, **parameters):
    script = Path(__file__).with_name("scan-wia.ps1").read_text(encoding="utf-8")
    command = base64.b64encode(script.encode("utf-16-le")).decode("ascii")
    powershell = (Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32"
                  / "WindowsPowerShell" / "v1.0" / "powershell.exe")
    env = dict(os.environ, PHOTOSCAN_WIA_ACTION=operation, **parameters)
    try:
        result = subprocess.run(
            [str(powershell), "-NoProfile", "-NonInteractive", "-STA", "-EncodedCommand", command],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            env=env, timeout=timeout, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except OSError as exc:
        raise RuntimeError(f"Could not start Windows PowerShell for scanning: {exc}") from exc
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or f"Windows WIA exited {result.returncode}")
    return result.stdout


def _scan_sane(device, dpi, timeout):
    command = ["scanimage", "-d", device, "--resolution", str(dpi),
               "--format=png", "--mode=color"]
    result = subprocess.run(command + ["--source=Flatbed"], capture_output=True, timeout=timeout)
    if result.returncode:
        # Some SANE backends use a different name or omit the source option.
        result = subprocess.run(command, capture_output=True, timeout=timeout)
    if result.returncode:
        raise RuntimeError(result.stderr.decode(errors="replace").strip()
                           or f"scanimage exited {result.returncode}")
    return result.stdout


def scan_to_image(device, dpi=300, timeout=180):
    """Read the selected flatbed into an OpenCV BGR image."""
    if platform == "win32":
        with TemporaryDirectory(prefix="photoscan-") as folder:
            path = Path(folder) / "scan.bmp"
            _run_wia("scan", timeout=timeout, PHOTOSCAN_WIA_DEVICE=device,
                     PHOTOSCAN_WIA_DPI=str(dpi), PHOTOSCAN_WIA_OUTPUT=str(path))
            image_bytes = path.read_bytes() if path.is_file() else b""
    else:
        image_bytes = _scan_sane(device, dpi, timeout)

    image = cv2.imdecode(np.frombuffer(image_bytes, np.uint8), cv2.IMREAD_COLOR) if image_bytes else None
    if image is None:
        raise RuntimeError("The scanner returned unreadable image data.")
    return image
