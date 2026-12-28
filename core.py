"""Dryspace Photo Converter - engine (no GUI).

Three modes:
  convert : HEIC/other photo -> clean JPG (all metadata removed), verified, optional delete of HEIC original
  copy    : copy the file untouched under a new name (any file type, metadata kept)
  rename  : rename the original files in place (any file type, metadata kept)
All work is local. Nothing is uploaded anywhere.
"""
from __future__ import annotations

import os
import re
import shutil
import uuid
import zipfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import pillow_heif
from PIL import Image, ImageOps

pillow_heif.register_heif_opener()

HEIC_EXT = {".heic", ".heif"}
IMG_EXT = HEIC_EXT | {".jpg", ".jpeg", ".png", ".webp", ".tif", ".tiff", ".bmp"}
ZIP_EXT = {".zip"}
PDF_EXT = {".pdf"}
PDF_DPI = 200          # page render quality for normal documents
PDF_MAX_SIDE = 4096    # long side cap in pixels (photo pages are already large)
BAD_NAME_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


@dataclass(eq=False)
class Item:
    path: Path            # file to read (for zip items: the extracted temp copy)
    base_dir: Path        # folder the output goes in (or its subfolder goes in)
    from_zip: bool = False
    origin: str = ""      # label shown to the user
    fixed_out: bool = False   # zip items always save to base_dir itself

    @property
    def is_heic(self) -> bool:
        return self.path.suffix.lower() in HEIC_EXT


@dataclass
class Options:
    mode: str = "convert"        # convert | copy | rename
    quality: int = 92
    max_side: int = 0            # 0 = keep full size
    delete_heic: bool = False    # convert mode only, and only after the JPG is verified
    permanent_delete: bool = False  # False = Recycle Bin (recommended)


@dataclass(eq=False)
class Job:
    item: Item
    out_dir: Path
    stem: str | None = None      # None = keep the original file name


@dataclass
class Result:
    src: Path
    out: Path | None = None
    ok: bool = False
    error: str = ""
    deleted: bool = False
    note: str = ""


def natural_key(p: Path | str):
    s = str(p).lower()
    return [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", s)]


RESERVED_NAMES = {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))}
MAX_NAME = 80


def clean_name(s: str, fallback: str = "Photo") -> str:
    """Make a section name safe as a Windows folder/file name."""
    s = BAD_NAME_CHARS.sub("", s).strip().strip(". ")
    s = s[:MAX_NAME].rstrip(". ")
    if s.split(".")[0].strip().upper() in RESERVED_NAMES:
        s += "_"
    return s or fallback


def is_image(p: Path) -> bool:
    return p.suffix.lower() in IMG_EXT


def resolve_out(item: Item, subfolder: str) -> Path:
    """Default output folder for an item (before any 'choose a folder' override)."""
    if item.fixed_out:
        return item.base_dir
    if subfolder:
        return item.base_dir / subfolder
    return item.path.parent


# ---------------------------------------------------------------- collecting
def safe_extract_images(zip_path: Path, dest: Path) -> list[Path]:
    """Extract only image files from a zip, defending against path tricks (zip-slip)."""
    out: list[Path] = []
    dest = dest.resolve()
    with zipfile.ZipFile(zip_path) as zf:
        for info in zf.infolist():
            if info.is_dir():
                continue
            name = info.filename.replace("\\", "/")
            if name.startswith("__MACOSX/") or os.path.basename(name).startswith("."):
                continue
            if Path(name).suffix.lower() not in IMG_EXT:
                continue
            base = re.sub(r'[<>:"/\\|?*]', "_", os.path.basename(name)) or "image"
            target = (dest / base).resolve()
            n = 1
            while target.exists():
                target = (dest / f"{Path(base).stem}_{n}{Path(base).suffix}").resolve()
                n += 1
            if dest not in target.parents:
                continue
            with zf.open(info) as src, open(target, "wb") as dst:
                shutil.copyfileobj(src, dst)
            out.append(target)
    return sorted(out, key=natural_key)


def render_pdf_pages(pdf_path: Path, dest: Path) -> list[Path]:
    """Render every page of a PDF to a JPG in dest (local, read-only on the PDF)."""
    import pypdfium2 as pdfium

    out: list[Path] = []
    pdf = pdfium.PdfDocument(str(pdf_path))
    try:
        n = len(pdf)
        width = max(2, len(str(n)))
        stem = clean_name(pdf_path.stem, "PDF")
        for i in range(n):
            page = pdf[i]
            try:
                w, h = page.get_size()
                scale = min(PDF_DPI / 72, PDF_MAX_SIDE / max(w, h))
                img = page.render(scale=scale).to_pil().convert("RGB")
            finally:
                page.close()
            target = dest / f"{stem}_p{i + 1:0{width}d}.jpg"
            img.save(target, "JPEG", quality=95)
            out.append(target)
    finally:
        pdf.close()
    return out


def count_images(folder: Path, subfolder: str) -> tuple[int, int, int]:
    """(all photos, photos directly in the folder, online-only photos) without opening any file."""
    skip_dir = subfolder.lower() if subfolder else None
    total = top = online = 0
    for root, dirs, files in os.walk(folder):
        dirs[:] = [d for d in dirs if not d.startswith(".") and d.lower() != skip_dir]
        for f in files:
            fp = Path(root) / f
            if not is_image(fp):
                continue
            total += 1
            top += Path(root) == folder
            try:
                online += bool(getattr(os.stat(fp), "st_file_attributes", 0) & 0x400000)   # cloud file, not on this PC yet
            except OSError:
                pass
    return total, top, online


def collect(paths: list[str | Path], subfolder: str, tmp_root: Path,
            shallow: frozenset | set = frozenset()) -> tuple[list[Item], list[str]]:
    """Turn dropped files / folders / zips into a flat list of Items."""
    items: list[Item] = []
    notes: list[str] = []
    skip_dir = subfolder.lower() if subfolder else None

    for raw in paths:
        p = Path(raw)
        if not p.exists():
            notes.append(f"Not found: {p}")
            continue
        if p.is_dir():
            found = 0
            for root, dirs, files in os.walk(p):
                if p in shallow:
                    dirs[:] = []
                else:
                    dirs[:] = sorted((d for d in dirs if not d.startswith(".") and d.lower() != skip_dir), key=natural_key)
                for f in sorted(files, key=natural_key):
                    fp = Path(root) / f
                    if is_image(fp):
                        items.append(Item(fp, p, False, p.name))
                        found += 1
            if not found:
                notes.append(f"No photos found in folder: {p.name}")
        elif p.suffix.lower() in ZIP_EXT:
            try:
                dest = Path(tmp_root) / f"zip_{uuid.uuid4().hex[:8]}"
                dest.mkdir(parents=True, exist_ok=True)
                extracted = safe_extract_images(p, dest)
            except zipfile.BadZipFile:
                notes.append(f"Not a valid zip: {p.name}")
                continue
            if not extracted:
                notes.append(f"No photos inside zip: {p.name}")
            out_dir = p.parent / f"{p.stem}_converted"
            for e in extracted:
                items.append(Item(e, out_dir, True, p.name, fixed_out=True))
        elif p.suffix.lower() in PDF_EXT:
            try:
                dest = Path(tmp_root) / f"pdf_{uuid.uuid4().hex[:8]}"
                dest.mkdir(parents=True, exist_ok=True)
                pages = render_pdf_pages(p, dest)
            except Exception as e:  # damaged, password-protected, etc.
                notes.append(f"Could not read PDF {p.name}: {e}")
                continue
            if not pages:
                notes.append(f"No pages in PDF: {p.name}")
            else:
                notes.append(f"PDF {p.name}: {len(pages)} page(s) turned into photos.")
            out_dir = p.parent / f"{p.stem}_converted"
            for pg in pages:
                items.append(Item(pg, out_dir, True, p.name, fixed_out=True))
        elif is_image(p):
            items.append(Item(p, p.parent, False, p.parent.name))
        else:
            notes.append(f"Skipped (not a photo): {p.name}")
    return items, notes


# ---------------------------------------------------------------- converting
def unique_path(folder: Path, stem: str, ext: str = ".jpg") -> Path:
    cand = folder / f"{stem}{ext}"
    n = 1
    while cand.exists():
        cand = folder / f"{stem}_{n}{ext}"
        n += 1
    return cand


def render_jpg(src: Path, out: Path, quality: int, max_side: int) -> tuple[int, int]:
    """Decode src, fix rotation, drop every piece of metadata, save a clean JPG."""
    with Image.open(src) as im:
        im.load()
        icc = im.info.get("icc_profile")
        im = ImageOps.exif_transpose(im)          # bake rotation into pixels
        if im.mode in ("RGBA", "LA", "P"):
            im = im.convert("RGBA")
            bg = Image.new("RGB", im.size, (255, 255, 255))
            bg.paste(im, mask=im.split()[-1])
            im = bg
        elif im.mode != "RGB":
            im = im.convert("RGB")
        if max_side and max(im.size) > max_side:
            im.thumbnail((max_side, max_side), Image.LANCZOS)
        size = im.size
        # No exif=/xmp= passed, so nothing but pixels (and the colour profile) is written.
        im.save(out, "JPEG", quality=quality, optimize=True, icc_profile=icc)
    return size


def verify_jpg(out: Path, expected_size: tuple[int, int]) -> str:
    """Return "" if the output is a good, metadata-free JPG, otherwise the reason it isn't."""
    try:
        if not out.exists() or out.stat().st_size < 200:
            return "output missing or too small"
        with Image.open(out) as im:
            if im.format != "JPEG":
                return "output is not a JPEG"
            im.verify()
        with Image.open(out) as im:
            im.load()                              # full decode must succeed
            if im.size != expected_size:
                return f"size mismatch {im.size} vs {expected_size}"
            if len(im.getexif()) or im.info.get("exif") or im.info.get("xmp") or im.info.get("photoshop"):
                return "metadata still present"
        return ""
    except Exception as e:  # noqa: BLE001 - any failure means "not verified"
        return f"verify failed: {e}"


def delete_original(path: Path, permanent: bool) -> None:
    if permanent:
        path.unlink()
    else:
        from send2trash import send2trash
        send2trash(str(path))


def _convert_one(job: Job, opts: Options, delete_ok: bool = True) -> Result:
    it = job.item
    res = Result(src=it.path)
    try:
        job.out_dir.mkdir(parents=True, exist_ok=True)
        stem = job.stem or it.path.stem
        out = unique_path(job.out_dir, stem, ".jpg")
        if job.stem and out.stem != stem:
            res.note = f"name {stem}.jpg was taken, used {out.name}"
        size = render_jpg(it.path, out, opts.quality, opts.max_side)
        problem = verify_jpg(out, size)
        if problem:
            res.error = problem
            try:
                out.unlink()
            except OSError:
                pass
            return res
        res.out, res.ok = out, True
        if opts.delete_heic and delete_ok and it.is_heic and not it.from_zip:
            try:
                delete_original(it.path, opts.permanent_delete)
                res.deleted = True
            except Exception as e:  # noqa: BLE001
                res.note = f"converted OK but could not delete original: {e}"
    except Exception as e:  # noqa: BLE001
        res.error = str(e)
    return res


def _copy_one(job: Job) -> Result:
    it = job.item
    res = Result(src=it.path)
    try:
        job.out_dir.mkdir(parents=True, exist_ok=True)
        stem = job.stem or it.path.stem
        out = unique_path(job.out_dir, stem, it.path.suffix)
        if job.stem and out.stem != stem:
            res.note = f"name {stem}{out.suffix} was taken, used {out.name}"
        shutil.copy2(it.path, out)
        if not out.exists() or out.stat().st_size != it.path.stat().st_size:
            res.error = "copy does not match the original"
            try:
                out.unlink()
            except OSError:
                pass
            return res
        res.out, res.ok = out, True
    except Exception as e:  # noqa: BLE001
        res.error = str(e)
    return res


def _rename_in_place(jobs: list[Job], log, progress, cancelled) -> list[Result]:
    """Two-phase rename so that swapping/shifting names inside a batch never clashes."""
    results: list[Result] = []
    srcs = {j.item.path for j in jobs}
    taken: set[Path] = set()
    plan: list[tuple[Job, Path, Result]] = []
    for j in jobs:
        it = j.item
        res = Result(src=it.path)
        if it.from_zip:
            res.error = "photos from a zip can't be renamed in place (use Copy)"
            results.append(res)
            log(f"FAIL {it.path.name}: {res.error}")
            continue
        stem = j.stem or it.path.stem
        d, ext = it.path.parent, it.path.suffix
        cand, n = d / f"{stem}{ext}", 1
        while (cand.exists() and cand not in srcs) or cand in taken:
            cand = d / f"{stem}_{n}{ext}"
            n += 1
        taken.add(cand)
        if cand.name != f"{stem}{ext}":
            res.note = f"name {stem}{ext} was taken, used {cand.name}"
        plan.append((j, cand, res))

    total = len(plan)
    staged: list[tuple[Job, Path, Path, Result]] = []
    for j, cand, res in plan:                       # phase 1: move out of the way
        src = j.item.path
        if cand == src:
            res.ok, res.out = True, src
            res.note = res.note or "name unchanged"
            results.append(res)
            continue
        tmp = src.with_name(f".dspc_{uuid.uuid4().hex[:10]}{src.suffix}")
        try:
            src.rename(tmp)
            staged.append((j, tmp, cand, res))
        except Exception as e:  # noqa: BLE001
            res.error = str(e)
            results.append(res)
            log(f"FAIL {src.name}: {res.error}  (original kept)")
    for i, (j, tmp, cand, res) in enumerate(staged):   # phase 2: final names
        src = j.item.path
        try:
            tmp.rename(cand)
            if not cand.exists() or tmp.exists():
                raise OSError("rename could not be confirmed")
            res.ok, res.out = True, cand
            log(f"OK   {src.name} -> {cand.name}" + (f"  [{res.note}]" if res.note else ""))
        except Exception as e:  # noqa: BLE001
            res.error = str(e)
            try:
                tmp.rename(src)
            except OSError:
                res.error += f" (file is saved as {tmp.name})"
            log(f"FAIL {src.name}: {res.error}")
        results.append(res)
        progress(i + 1, total)
        if cancelled() and i + 1 < len(staged):      # finish what is staged, never leave temp names
            log("Stop requested - finishing the files already started so none keep temporary names.")
    return results


def run_jobs(
    jobs: list[Job],
    opts: Options,
    log: Callable[[str], None] = lambda s: None,
    progress: Callable[[int, int], None] = lambda i, n: None,
    cancelled: Callable[[], bool] = lambda: False,
) -> list[Result]:
    if opts.mode == "rename":
        return _rename_in_place(jobs, log, progress, cancelled)
    results: list[Result] = []
    total = len(jobs)
    # A photo can sit in several sections. Delete its original only after the LAST copy is made, and never if any copy failed.
    last = {job.item.path: i for i, job in enumerate(jobs)}
    failed: set[Path] = set()
    for i, job in enumerate(jobs):
        if cancelled():
            log("Stopped by user.")
            break
        delete_ok = last[job.item.path] == i and job.item.path not in failed
        res = _copy_one(job) if opts.mode == "copy" else _convert_one(job, opts, delete_ok)
        if not res.ok:
            failed.add(job.item.path)
        results.append(res)
        if res.ok:
            extra = " (original deleted)" if res.deleted else ""
            log(f"OK   {job.item.path.name} -> {res.out.name}{extra}" + (f"  [{res.note}]" if res.note else ""))
        else:
            log(f"FAIL {job.item.path.name}: {res.error}  (original kept)")
        progress(i + 1, total)
    return results
