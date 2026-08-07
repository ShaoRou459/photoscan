# Photo Scan

This tool enables you to scan several physical photos at once, split them into individual files, and detect and fix the rotation of each one.

This project has two parts:

| Part | What it does | Interface |
|---|---|---|
| `photoscan` | Scans the bed, splits photos, saves them | GUI |
| `photo-orient` | Detects rotation, rotates photos | Command line |

---

## Why this tool exists

Old physical photos do not scan well one at a time. You must place each
photo on the glass, scan it, and save it. This takes a long time for a
large collection.

With this tool, you place several photos on the glass at once. Leave a
small gap between them. The tool scans the whole bed in one pass. It
finds each photo and saves it as a separate file.

A scanned photo is often sideways. The tool can detect the correct
orientation (0, 90, 180, or 270 degrees) and rotate the photo before it
saves.

---

## How it fits together

![Photo Batch Scanner flow](photoscan-flow.excalidraw)

The diagram shows the full flow: photos on the glass, one scan, photo
detection, optional rotation, then per-photo save. Open the file in
Obsidian or on excalidraw.com to view it.

## Screenshots

![App: scan preview with detected photos](screenshots/app-scan-preview.png)

The app after a scan. The left side shows the scan with green boxes
around each photo. The right panel shows each photo after processing.
Here, two photos were rotated 270 degrees.

![CLI: photo-orient dry run](screenshots/cli-demo.png)

The command-line tool in dry-run mode. It reports the rotation for each
photo and writes nothing.

More images in the `screenshots/` folder:
- `demo_sheet.jpg` — three demo photos on one page, ready to scan
- `rotate_gui_bed.png` — a synthetic scan bed for testing
- `orient5_bed.png` — test bed with four tilted photos

---

## Requirements

- Python 3.11 or newer
- OpenCV 5 (`opencv-python-headless`)
- NumPy
- Pillow
- A SANE-compatible scanner (the HP OfficeJet Pro 8710 works)
- Tkinter (comes with most Python installs)

Install the Python packages with this command:

```
pip install opencv-python-headless numpy pillow
```

The rotation tool downloads a small face-detection model on its first
run. It stores the model in `~/.local/share/photoscan/models/`.

---

## Install

Copy both scripts to a folder on your PATH (for example
`~/.local/bin/`), and make them executable:

```
chmod +x photoscan photo-orient
```

Both scripts use `python3` from your PATH. Make sure that your `python3`
has OpenCV installed. If your shell uses a different Python than the one
where you installed OpenCV, install OpenCV into that Python too.

---

## Use the GUI (`photoscan`)

1. Place the photos on the scanner glass. Leave a gap between them.
2. Start the app: `photoscan`
3. Select the scanner and the resolution (300 DPI is a good default).
4. Press **Scan**.
5. Check the preview. The green boxes show the detected photos.
6. Check the right panel. It shows each photo after processing.
7. Press **Save Photos to Folder** and choose a folder.

The tool names each saved photo with a random 16-character name, for
example `Xk2mQp9Lwz7VbT4a.jpg`. Random names never overwrite older
photos, so you can save several batches into the same folder.

### Auto-rotate

Tick the **Auto-rotate** box to fix sideways photos. The dropdown next
to it selects the delivery method:

| Option | Result |
|---|---|
| Rotate in place | The rotated photo replaces the unrotated one. |
| Keep original + _fixed | The tool saves the rotated photo and the original. |
| Subfolder FIXED/ | All photos go into a `FIXED/` subfolder. |

The tool rotates a photo only when it is confident about the correct
orientation. If the signals are weak, it keeps the photo as-is. It never
guesses.

---

## Use the command line (`photo-orient`)

```
photo-orient IMAGE [IMAGE...]
photo-orient FOLDER
photo-orient FOLDER --out DIR
photo-orient FOLDER --dry-run
```

| Command | Result |
|---|---|
| `photo-orient photo.jpg` | Fixes the photo. Writes `photo_fixed.jpg`. |
| `photo-orient FOLDER` | Fixes all images in the folder. |
| `photo-orient FOLDER --out DIR` | Packaged mode. Writes the complete set (fixed and already-good photos) into `DIR`. A relative `DIR` is created next to the photos. |
| `photo-orient FOLDER --dry-run` | Reports the changes. Writes nothing. |

The tool never overwrites an original photo. It writes a `_fixed`
sibling, or a copy in the output folder.

---

## How the photo splitting works

The scanner bed is white. Each photo casts a thin shadow at its edge.
The tool follows these steps:

1. Scan the bed at high resolution.
2. Convert the image to grayscale and find edges.
3. Dilate the edges to make closed shapes.
4. Keep shapes that are large and rectangular.
5. Crop each shape out of the scan.
6. Remove small rotation with an affine transform.

The tool ignores dust, lint, and other small specks because they are too
small to be photos.

## How the rotation detection works

The rotation tool scores each possible rotation (0, 90, 180, 270
degrees) and selects the best score. It uses three signals:

| Signal | What it measures |
|---|---|
| Face confidence | A neural network detects faces. Its confidence is highest when faces are upright. |
| Sky position | Blue pixels belong at the top of an outdoor photo. |
| Brightness gradient | The sky is usually brighter than the ground. |

The tool rotates the photo only when the best score beats the second
score by a clear margin. With no clear signal, it leaves the photo
untouched.

### Reference project

The rotation tool was inspired by
[picture-rotation-fixer](https://github.com/JustinGuese/picture-rotation-fixer)
by Justin Guese. That project detects faces with a Haar cascade, and
falls back to YOLOv8 object detection when no face is found.

This project improves on that approach in three ways:

- It scores all four rotations and selects the best one. The reference
  project uses the first rotation where detection succeeds.
- It uses the YuNet face detector. OpenCV 5 removed the Haar cascade
  API, so the reference approach no longer works on current OpenCV.
- It combines face, sky, and brightness signals. The reference project
  uses faces and objects only.

The reference project is licensed under GPL-3.0. This project reuses
its ideas, not its code.

---

## Project structure

```
photoscan          GUI app (tkinter)
photo-orient       CLI rotation tool (OpenCV + YuNet)
~/.local/share/photoscan/models/
                   YuNet face model (downloaded on first run)
```

---

## Limitations

- Photos with no faces and no clear sky/ground layout stay untouched.
  The tool does not risk a wrong rotation.
- The tool reads image files at the top level of a folder only. It does
  not scan subfolders.
- Check old scans after auto-rotation. No detector is perfect.

## License

This project is for personal use. The face model (YuNet) comes from the
OpenCV model zoo. See its license for distribution terms.
