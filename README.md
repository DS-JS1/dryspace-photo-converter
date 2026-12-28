# Dryspace Photo Converter (friends edition)

A free Windows app from Dryspace Solutions. It turns iPhone HEIC photos (and PNG, WebP and other images) into clean JPGs, removes hidden GPS and photo data, splits PDF pages into photos, sorts photos into named sections and numbers them.

All work happens on your own computer. Nothing is uploaded.

## Install
1. Open the [latest release](https://github.com/DS-JS1/dryspace-photo-converter/releases/latest).
2. Download `DryspacePhotoConverter_Setup_x.y.z.exe` and run it. No admin rights are needed.
3. Windows may show a blue box, "Windows protected your PC", because the app is not signed with a paid certificate. Click **More info**, then **Run anyway**.

## Use
- Drag photos, a folder, a PDF or a zip onto the window. Each PDF page becomes a photo.
- Drag photos into sections, put them in order, tick **Rename photos**, choose **Convert to JPG**, then click **Convert photos**.
- Click the menu icon (top right) for the step-by-step guide, the video guide, feedback and update check.
- The original files are kept unless you tick the delete option. Deleted files go to the Recycle Bin, and only after the new JPG is checked.

## Feedback
The menu has **Send feedback**. It opens an email to the developer. Please do not include private details.

## Build from source
Needs Python 3, Pillow, pillow-heif, pypdfium2, tkinterdnd2, send2trash, PyInstaller and [Inno Setup 6](https://jrsoftware.org/isinfo.php). Download `Dryspace_Photo_Converter_User_Guide.mp4` from the latest release into a `media` folder (it is not kept in git), then run `powershell -File Build.ps1`. The installer puts the video next to the app, so the guide works offline.

## Licence
Source code: GNU GPL v3 or later (see `LICENSE`). The Windows build of pillow-heif bundles GPL and LGPL libraries, listed in `THIRD_PARTY_NOTICES.txt`. The Dryspace name and logo belong to Dryspace Solutions and are not covered by the licence. Provided as it is, with no warranty.

## What's new in 1.0.3
- Section header: photo count on the left and a wide name box, so long names fit.
- Move sections up and down with the arrow buttons.
- The mouse wheel scrolls continuously, including over section headers.
- Put one photo in several sections: "Copy to...", Ctrl+C then Ctrl+V, or Ctrl+D to duplicate. Your original files are never changed.
- Zoom the large preview with the mouse wheel; drag to move, double-click to reset.
- Autosave: your sections and photos are saved as you work, and the app offers to restore them if it was closed or stopped unexpectedly.

## What's new in 1.0.4
- "Recently removed": photos you remove are kept in a red section at the bottom. Drag them back, or click Restore all.
- After a run, the app asks whether to clear the finished photos instead of clearing them straight away.
- Section names show the safe folder name they will be saved under when it differs from what you typed.

## What's new in 1.0.5
- New video guide and in-app guide (13 steps) that show every feature, including sections, copying photos, zoom, autosave and Recently removed.

## What's new in 1.0.6

- Fixed: opening the app by right-clicking the desktop or a very large folder could close or freeze it. It now asks first when a folder holds more than 200 photos, and holds up to 2,000 photos at a time.
