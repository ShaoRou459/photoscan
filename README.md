# Photo Batch Scanner

Scan several physical photos in one pass, then crop, deskew, and save each
one separately. The GUI can also correct photos that are sideways or
upside down. The standalone CLI can correct the orientation of existing files.

![App: scan preview with detected photos](screenshots/app-scan-preview.png)

## Setup

Both tools require Python 3.11 or newer and run on Windows, macOS, and Linux.
For the CLI alone, you can skip the scanner driver and Tkinter setup.

Run both tools from a clone of this repository. `photoscan` loads
`scanner.py`, `scan-wia.ps1`, and `photo-orient` from its own folder, so
keep these files together if you copy the tools elsewhere.

### Windows (x64 and ARM64)

Install Python for your CPU architecture with Tcl/Tk enabled. For the GUI,
install your scanner's Windows Image Acquisition (WIA) driver and check that
the scanner works in Windows Scan. On ARM64, the scanner also needs an
ARM64-compatible driver supplied by Windows or the vendor.

From the repository directory, run in PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --only-binary=:all: -r requirements.txt
.\.venv\Scripts\python.exe photoscan
.\.venv\Scripts\python.exe photo-orient photo.jpg
```

### macOS (Apple silicon and Intel)

Current OpenCV wheels are available for macOS 15 or newer. To set up Python,
Tkinter, and SANE with Homebrew:

```sh
brew install python@3.13 python-tk@3.13 sane-backends
scanimage -L
python3.13 -m venv .venv
source .venv/bin/activate
python -m pip install --only-binary=:all: -r requirements.txt
```

The GUI needs a SANE-compatible flatbed that appears in `scanimage -L`.

### Linux

On Debian or Ubuntu, install Tkinter and SANE and check for your scanner:

```sh
sudo apt install python3-venv python3-tk sane-utils
scanimage -L
```

From the repository directory, create a virtual environment and install
the Python dependencies:

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --only-binary=:all: -r requirements.txt
```

The first time you use automatic rotation, the app or CLI downloads the
YuNet face detection model and caches it in
`~/.local/share/photoscan/models/`. Scanning and image processing run
locally. The CLI's packaged mode copies unchanged images as-is, including
any embedded metadata.

## Scan photos

1. Place several photos on the scanner glass with gaps between them.
2. Run `python photoscan` with the virtual environment active, then select
   your scanner and DPI and click **Scan**. On Windows, use the PowerShell
   command from setup.
   300 DPI is a good starting point.
3. Review the detected photos. Enable **Auto-rotate** to correct sideways
   or upside-down photos.
4. Click **Save Photos to Folder** and select a destination. Each photo is
   saved as a JPEG with a random 16-character filename.

With **Auto-rotate** enabled, select how to save the results:

| Option | Output |
| --- | --- |
| Rotate in place | One JPEG per photo, with rotation applied where detected |
| Keep original + _fixed | An additional `_orig.jpg` copy for each auto-rotated photo |
| Subfolder FIXED/ | JPEGs saved in a `FIXED/` subfolder of the destination |

You can print the [demo sheet](screenshots/demo_sheet.jpg) to try a batch scan.

## Orient existing photos

On macOS and Linux, run these commands with the virtual environment active.
On Windows, replace `./photo-orient` with `.\.venv\Scripts\python.exe photo-orient`.

```sh
./photo-orient photo.jpg
./photo-orient ./scans
./photo-orient ./scans --out FIXED
./photo-orient ./scans --out FIXED --dry-run
```

By default, a rotated image is saved alongside its input as
`photo_fixed.jpg`. For a complete batch, use `--out` with a separate
directory. It receives all images under their original filenames, with
rotation applied where detected. A relative output path is resolved from
the first input's directory. Folder inputs cover top-level images.

`--dry-run` reports the planned changes and skips writing output images.
For example, with a synthetic sample:

```text
$ ./photo-orient ./scans --dry-run
    0°: score=-2.76
    90°: score=0.14
    180°: score=2.76
    270°: score=-0.14
→ landscape.jpg: would rotate 180° (score 2.8)
```

![CLI: photo-orient dry run](screenshots/cli-demo.png)

Keep personal photos outside the repository, or use the ignored
`scans/` directory for local input and `output/` for GUI exports.

## How it works

![Batch scanning and rotation flow](photoscan-flow.png)

The editable source of the diagram is `photoscan-flow.excalidraw`.

The GUI uses edges and contours to find photo-sized regions, then crops
the photos and corrects small tilts. Auto-rotation scores all four
orientations using face detection, sky color, vegetation, and brightness.
When the scores are close or the image has few visual cues, the photo
stays as-is. Review the results before saving.

## Limitations

- Photos with no faces and no clear sky/ground layout stay untouched.
  The tool does not risk a wrong rotation.
- The CLI reads image files at the top level of a folder only. It does
  not scan subfolders.
- Check old scans after auto-rotation. No detector is perfect.

## Tests

Run `python -m unittest discover -s tests -v` with the virtual environment
active. The suite uses simulated scanners. With `scanimage` installed, set
`PHOTOSCAN_TEST_SANE=1` to also scan with SANE's virtual test device.

## License

The source code and written documentation are available under the
[MIT License](LICENSE). The YuNet model is downloaded separately from the
OpenCV Model Zoo under its
[own MIT license](https://github.com/opencv/opencv_zoo/blob/main/models/face_detection_yunet/LICENSE).

## Rotation algorithm reference

The rotation tool was inspired by
[picture-rotation-fixer](https://github.com/JustinGuese/picture-rotation-fixer)
by Justin Guese. That project detects faces with a Haar cascade, and
falls back to YOLOv8 object detection when no face is found.

This project differs from that approach in three ways:

- It scores all four rotations and selects the best one. The reference
  project uses the first rotation where detection succeeds.
- It uses the YuNet face detector. OpenCV 5 removed the Haar cascade
  API, so the reference approach no longer works on current OpenCV.
- It combines face, sky, vegetation, and brightness signals. The
  reference project uses faces and objects only.

The reference project is licensed under GPL-3.0. This project reuses
its ideas, not its code.
