"""Dryspace Photo Converter - thumbnail board, sections, drag and drop, right-click hand-off.

Run:  python app.py [--auto] [paths...]
  paths   files / folders / zips to load (used by the right-click menu and Send To)
  --auto  convert straight away with the saved settings (right-click "convert now")
"""
from __future__ import annotations

import json
import math
import os
import queue
import re
import shutil
import socket
import sys
import wave
import tempfile
import threading
from dataclasses import replace
import webbrowser
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from tkinter.scrolledtext import ScrolledText

from PIL import Image, ImageOps, ImageTk

try:
    import winsound
except ImportError:  # not Windows
    winsound = None
from tkinterdnd2 import DND_FILES, TkinterDnD

import core

APP_NAME = "Dryspace Photo Converter"
VERSION = "1.0.6"
MAX_PHOTOS = 2000        # more than this on the board runs Windows out of graphics handles and the app crashes
ASK_ABOVE = 200          # ask before loading a folder with more photos than this
REPO = "DS-JS1/dryspace-photo-converter"
FEEDBACK_EMAIL = "jamie@dryspace.com.au"
RELEASES_URL = f"https://github.com/{REPO}/releases/latest"
VIDEO_URL = f"https://github.com/{REPO}/releases/latest/download/Dryspace_Photo_Converter_User_Guide.mp4"
GUIDE_STEPS = [
    ('Add your photos', 'Drag photos, a folder, a PDF, or a Google Photos zip file straight onto the window, right-click a PDF, or click Add photos. Drop a PDF on a section to put all its pages there. Each PDF page becomes a photo.'),
    ('Look at and zoom each photo', 'Hover your pointer over any photo to see it large at the top right. Scroll your mouse wheel over the preview to zoom in up to 8x, then drag to pan around. Double-click the preview or click Fit to reset the view.'),
    ('Make and name sections', 'Click + Add section, then type a clear name in the wide name box. Each section shows its photo count on the left. If a name uses a character Windows does not allow in folders, a small note shows the safe folder name it will use instead.'),
    ('Group and scroll your sections', 'Click the up or down arrow buttons on a section header to move sections into the order you want. The top Photos section always stays at the top. Scroll your mouse wheel anywhere over the list, even over section headers, to scroll smoothly.'),
    ('Move photos into sections', 'Drag a single photo straight into a section to file it. To move several at once, drag a box around the photos you want, then drag them together or click Move to in the toolbar. They stay in order.'),
    ('Use a photo in more than one section', 'Select a photo, click Copy to, and choose another section. You can also press Ctrl+C, click a section, and press Ctrl+V, or press Ctrl+D to copy a photo right next to itself. The original file is never changed.'),
    ('Put the photos in order', 'Drag any photo left or right inside a section to change its order. The number on each card updates automatically.'),
    ('Get back a removed photo', 'When you select a photo and click Remove or press Delete, a red Recently removed section appears at the bottom. Photos inside it are not converted. Drag a photo back into any section, click Restore all to bring them all back, or click Empty to clear the list for good.'),
    ('Set the new names', 'Tick Rename photos so each section is numbered on its own, like Garage_01, Garage_02, and Garage_03.'),
    ('Choose what to do and where to save', 'Select Convert to JPG to remove hidden metadata, and save the clean files in a subfolder called JPG, or in <name>_converted for zip files and PDFs.'),
    ('Convert the photos', 'Click Convert photos. The app converts and checks every JPG, then shows a done message. When it finishes, it asks whether to clear the finished photos from the board. Click No to keep them and run again, or Yes to clear photos and keep your empty sections.'),
    ('Find your new photos and autosave', "Click Open output folder to jump straight to your new JPGs. The app also autosaves your sections and photos as you work. Next time you open the app, click Yes on 'Restore your last session?' to bring everything back."),
    ('Working with PDFs', 'Drag a PDF onto the window, drop it onto a section, right-click a PDF, or click Add photos and choose a PDF. Each page becomes a photo in page order. Pages save as clean JPGs with no metadata in <name>_converted next to the PDF (200 DPI normal pages, up to 4096 px photo pages). Photos from a zip or PDF are never deleted. Password-protected or damaged PDFs are logged and skipped.'),
]
GUIDE_WARNING = 'Warning: The delete option sends your HEIC files to the Recycle Bin. It does this only after the app checks each JPG. Photos from a zip or PDF are never deleted.'
PORT = 47615  # loopback only: lets several right-click launches join one window
SESSION = Path(os.environ.get("APPDATA", str(Path.home()))) / "Dryspace_Photo_Converter_Friends" / "session.json"
WORK = SESSION.parent / "work"     # extracted zip/PDF pages, kept so a saved session can be restored
SETTINGS = Path(os.environ.get("APPDATA", str(Path.home()))) / "Dryspace_Photo_Converter_Friends" / "settings.json"
NAVY, GOLD, TEAL, GREY = "#1E335B", "#EFAB13", "#1B9DBD", "#F3F5F8"
RES = Path(getattr(sys, "_MEIPASS", Path(__file__).parent))
PREVIEW_W, PREVIEW_H = 330, 250
MODES = {
    "convert": "Convert to JPG and remove all metadata",
    "copy": "Copy with new names (no changes to the photo)",
    "rename": "Rename the original files in place",
}


def ver_tuple(v: str) -> tuple:
    return tuple(int(p) for p in re.findall(r"\d+", str(v))[:4])


def read_latest() -> dict | None:
    """Ask GitHub for the newest release. Sends only a normal web request (your IP address), nothing else."""
    import urllib.request
    try:
        req = urllib.request.Request(f"https://api.github.com/repos/{REPO}/releases/latest",
                                     headers={"User-Agent": "DryspacePhotoConverter", "Accept": "application/vnd.github+json"})
        with urllib.request.urlopen(req, timeout=6) as r:
            d = json.loads(r.read().decode("utf-8"))
        return {"version": str(d.get("tag_name", "0")).lstrip("vV"), "notes": str(d.get("name", "") or "").strip()}
    except (OSError, ValueError):
        return None


# ------------------------------------------------------------ single instance
def send_to_running(paths: list[str], auto: bool) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", PORT), timeout=1.5) as s:
            s.sendall((json.dumps({"paths": paths, "auto": auto}) + "\n").encode("utf-8"))
        return True
    except OSError:
        return False


def start_server(inbox: queue.Queue) -> socket.socket | None:
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        srv.bind(("127.0.0.1", PORT))
    except OSError:
        return None
    srv.listen(8)

    def loop():
        while True:
            try:
                conn, _ = srv.accept()
            except OSError:
                return
            with conn:
                try:
                    msg = json.loads(conn.makefile("rb").readline().decode("utf-8"))
                    inbox.put((list(map(str, msg.get("paths", []))), bool(msg.get("auto"))))
                except (OSError, ValueError):
                    pass

    threading.Thread(target=loop, daemon=True).start()
    return srv


# ----------------------------------------------------------------- data model
class Tile:
    def __init__(self, item: core.Item):
        self.item = item


class Section:
    def __init__(self, name: str, trash: bool = False):
        self.trash = trash                # the "Recently removed" holding section (never converted)
        self.name = tk.StringVar(value=name)
        self.tiles: list[Tile] = []
        self.frame: tk.Frame | None = None
        self.count: tk.Label | None = None
        self.entry: tk.Entry | None = None
        self.up: tk.Button | None = None
        self.warn: tk.Label | None = None
        self.down: tk.Button | None = None


class ScrollFrame(ttk.Frame):
    """A vertically scrolling container for the option boxes on the right."""

    def __init__(self, parent):
        super().__init__(parent)
        self.cv = tk.Canvas(self, highlightthickness=0, borderwidth=0)
        sb = ttk.Scrollbar(self, orient="vertical", command=self.cv.yview)
        self.cv.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.cv.pack(side="left", fill="both", expand=True)
        self.inner = ttk.Frame(self.cv)
        self.win = self.cv.create_window(0, 0, window=self.inner, anchor="nw")
        self.inner.bind("<Configure>", lambda e: self.cv.configure(scrollregion=self.cv.bbox("all")))
        self.cv.bind("<Configure>", lambda e: self.cv.itemconfigure(self.win, width=e.width))

    def bind_wheel(self, widget=None):
        widget = widget or self.inner
        widget.bind("<MouseWheel>", lambda e: self.cv.yview_scroll(int(-e.delta / 120) * 2, "units"))
        for ch in widget.winfo_children():
            self.bind_wheel(ch)


# ---------------------------------------------------------------------- board
class Board:
    """One scrolling canvas showing a group of sections (the pinned top one, or all the others)."""
    PAD = 8

    def __init__(self, app: App, parent, first_only: bool):
        self.app = app
        self.first_only = first_only
        self.frame = ttk.Frame(parent)
        self.canvas = c = tk.Canvas(self.frame, bg="white", highlightthickness=1, highlightbackground="#C9D3E0",
                                    height=290 if first_only else 200, width=400)
        sb = ttk.Scrollbar(self.frame, orient="vertical", command=c.yview)
        c.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        c.pack(side="left", fill="both", expand=True)
        self.rects: list[tuple] = []     # (x0, y0, x1, y1, tile)
        self.bands: list[tuple] = []     # (y0, y1, global section index, tile_y0)
        self.cols = 1
        self.cw = self.ch = 100
        c.bind("<Configure>", lambda e: app.schedule_layout())
        c.bind("<ButtonPress-1>", lambda e: app.on_press(self, e))
        c.bind("<B1-Motion>", app.on_motion)
        c.bind("<ButtonRelease-1>", app.on_release)
        c.bind("<Double-Button-1>", lambda e: app.on_double(self, e))
        c.bind("<Motion>", lambda e: app.on_hover(self, e))
        c.bind("<Leave>", lambda e: app.on_leave())
        c.bind("<MouseWheel>", lambda e: c.yview_scroll(int(-e.delta / 120) * 2, "units"))
        for key in ("Left", "Right", "Up", "Down", "Home", "End"):
            c.bind(f"<{key}>", lambda e, k=key: app.on_key(k, e))
        c.bind("<space>", lambda e: app.on_space())
        c.bind("<Delete>", lambda e: app.remove())
        c.bind("<Control-a>", lambda e: app.select_all())
        for k in ("c", "C"):
            c.bind(f"<Control-{k}>", lambda e: app.copy_clip())
        for k in ("v", "V"):
            c.bind(f"<Control-{k}>", lambda e: app.paste_clip())
        for k in ("d", "D"):
            c.bind(f"<Control-{k}>", lambda e: app.duplicate_selected())
        c.drop_target_register(DND_FILES)
        c.dnd_bind("<<Drop>>", app.on_drop)

    def my_sections(self) -> list[tuple[int, Section]]:
        return [(i, s) for i, s in enumerate(self.app.sections) if (i == 0) == self.first_only]

    def layout(self):
        app, c = self.app, self.canvas
        c.delete("all")
        self.rects.clear()
        self.bands.clear()
        W = max(c.winfo_width(), 300)
        T = app.thumb_size
        cw, ch = T + 16, int(T * 0.8) + 54
        cols = max(1, (W - 2 * self.PAD - 4) // cw)
        self.cols, self.cw, self.ch = cols, cw, ch
        y = self.PAD
        secs = self.my_sections()
        if not secs:
            c.create_text(W // 2, 60, text="Click  + Add section  to make a section here,\nthen drag photos into it.",
                          fill="#8A96A8", font=("Segoe UI", 11, "italic"), justify="center")
        for gi, sec in secs:
            top = y
            n = len(sec.tiles)
            sec.count.configure(text=f"{n} photo{'s' if n != 1 else ''}")
            if sec.warn is not None:
                typed, safe = sec.name.get().strip(), core.clean_name(sec.name.get(), "Section")
                sec.warn.configure(text=f"Folder name: {safe}" if typed and typed != safe else "")
            if sec.up is not None:
                sec.up.configure(state="normal" if gi > 1 else "disabled")
                sec.down.configure(state="normal" if gi < app.last_movable else "disabled")
            c.create_window(self.PAD, y, anchor="nw", window=sec.frame, width=max(100, W - 2 * self.PAD - 4))
            y += 38
            rows = max(1, math.ceil(n / cols))
            tile_y0 = y
            c.create_rectangle(self.PAD, y - 2, W - self.PAD - 4, y + rows * ch + 4, fill=GREY, outline="#C9D3E0")
            if n == 0:
                c.create_text(W // 2, y + 28, text="Drag photos here", fill="#8A96A8", font=("Segoe UI", 11, "italic"))
            for idx, t in enumerate(sec.tiles):
                r, cc = divmod(idx, cols)
                self._draw_tile(sec, idx, t, self.PAD + 4 + cc * cw, y + 2 + r * ch, cw - 6, ch - 6)
            y += rows * ch + 16
            self.bands.append((top, y, gi, tile_y0))
        c.configure(scrollregion=(0, 0, W, y + 10))

    def _draw_tile(self, sec: Section, idx: int, t: Tile, x0: int, y0: int, w: int, h: int):
        app, c = self.app, self.canvas
        sel = t in app.selected
        c.create_rectangle(x0, y0, x0 + w, y0 + h, fill="white", outline=GOLD if sel else "#D5DBE5", width=3 if sel else 1)
        c.create_image(x0 + w // 2, y0 + 4 + int(app.thumb_size * 0.8) // 2, image=app.photo(t, app.thumb_size))
        c.create_rectangle(x0 + 2, y0 + 2, x0 + 24, y0 + 17, fill=NAVY, outline="")
        c.create_text(x0 + 13, y0 + 10, text=str(idx + 1), fill="white", font=("Segoe UI", 8, "bold"))
        name = app.display_name(sec, idx, t)
        maxc = max(8, w // 7)
        shown = name if len(name) <= maxc else name[: maxc - 3] + "..."
        c.create_text(x0 + w // 2, y0 + h - 22, text=shown, font=("Segoe UI", 8, "bold"), fill=NAVY)
        if app.stem_for(sec, idx, t):
            orig = t.item.path.name
            orig = orig if len(orig) <= maxc else orig[: maxc - 3] + "..."
            c.create_text(x0 + w // 2, y0 + h - 9, text=orig, font=("Segoe UI", 7), fill="#7A8699")
        self.rects.append((x0, y0, x0 + w, y0 + h, t))

    # ---- geometry helpers (canvas coordinates)
    def tile_at(self, cx, cy) -> Tile | None:
        for x0, y0, x1, y1, t in self.rects:
            if x0 <= cx <= x1 and y0 <= cy <= y1:
                return t
        return None

    def rect_of(self, tile: Tile):
        for r in self.rects:
            if r[4] is tile:
                return r
        return None

    def band_at(self, cy) -> int | None:
        if not self.bands:
            return None
        for y0, y1, gi, _ in self.bands:
            if y0 <= cy < y1:
                return gi
        return self.bands[-1][2] if cy >= self.bands[-1][1] else self.bands[0][2]

    def drop_target(self, cx, cy):
        gi = self.band_at(cy)
        if gi is None:
            return None
        sec = self.app.sections[gi]
        tile_y0 = next(b[3] for b in self.bands if b[2] == gi)
        rows = max(1, math.ceil(len(sec.tiles) / self.cols))
        r = min(rows - 1, max(0, int((cy - tile_y0) // self.ch)))
        col = min(self.cols, max(0, int((cx - self.PAD + self.cw / 2) // self.cw)))
        return gi, min(len(sec.tiles), r * self.cols + col), tile_y0

    def show_indicator(self, gi: int, idx: int, tile_y0: int):
        r, cc = divmod(idx, self.cols)
        x = self.PAD + 2 + cc * self.cw
        y0 = tile_y0 + 2 + r * self.ch
        self.canvas.create_line(x, y0, x, y0 + self.ch - 8, fill=GOLD, width=4, tags="ind")

    def see(self, tile: Tile):
        r = self.rect_of(tile)
        if not r:
            return
        c = self.canvas
        total = float(c.cget("scrollregion").split()[3]) if c.cget("scrollregion") else 1.0
        top, bottom = c.canvasy(0), c.canvasy(c.winfo_height())
        if r[1] < top:
            c.yview_moveto(max(0.0, (r[1] - 6) / total))
        elif r[3] > bottom:
            c.yview_moveto(max(0.0, (r[3] - c.winfo_height() + 6) / total))


# ------------------------------------------------------------------------ GUI
class App:
    def __init__(self, root: TkinterDnD.Tk, inbox: queue.Queue):
        self.root = root
        root.title(f"{APP_NAME}  v{VERSION}")
        root.geometry("1340x880")
        root.minsize(1120, 740)
        self._session_ok = False          # autosave stays off until the restore question has been answered
        self._save_job = None
        self._last_bak = 0.0
        try:
            WORK.mkdir(parents=True, exist_ok=True)
            self.tmp = WORK
        except OSError:
            self.tmp = Path(tempfile.mkdtemp(prefix="dspc_"))
        self.q: queue.Queue = queue.Queue()
        self.inbox = inbox
        self.cancel = False
        self.busy = False
        self.auto_pending = False
        self.last_arrival = 0.0
        self.out_dirs: list[Path] = []
        self.sections: list[Section] = []
        self.selected: set[Tile] = set()
        self.anchor: Tile | None = None
        self.cursor: Tile | None = None
        self.thumbs: dict[Path, Image.Image] = {}
        self.photos: dict[tuple, ImageTk.PhotoImage] = {}
        self.thumb_q: queue.Queue = queue.Queue()
        self.thumb_wanted: set[Path] = set()
        self.thumb_size = 150
        self.big: dict[Path, Image.Image] = {}       # larger copies for the preview panel
        self.big_q: queue.Queue = queue.Queue()
        self.prev_tile: Tile | None = None
        self.active_sec: Section | None = None
        self._clip: list[core.Item] = []
        self.pzoom, self.pcx, self.pcy = 1.0, 0.5, 0.5
        self._pdisp: tuple[int, int] | None = None
        self._pdrag = None
        self.prev_photo = None
        self._press = None
        self._dragging = False
        self._ghost: tk.Toplevel | None = None
        self._relayout_job = None
        self.boards: list[Board] = []
        self.v: dict[str, tk.Variable] = {}
        self._load_settings()
        self._build()
        self.sections.append(Section("Photos"))
        self._make_section_widgets(self.sections[0], self.boards[0].canvas, deletable=False)
        for _ in range(2):
            threading.Thread(target=self._thumb_worker, daemon=True).start()
        threading.Thread(target=self._big_worker, daemon=True).start()
        root.protocol("WM_DELETE_WINDOW", self._close)
        root.after(200, self._poll)
        root.after(150, self._init_split)
        root.after(2500, self.check_updates)
        root.after(500, self._offer_restore)
        root.after(30000, self._autosave_tick)

    def _init_split(self):
        self.layout()

    # ---- autosave: the board (sections, names, photo order) is saved a moment after every change
    @staticmethod
    def _read_session(p: Path) -> dict | None:
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
            return d if isinstance(d.get("sections"), list) else None
        except (OSError, ValueError, AttributeError):
            return None

    @staticmethod
    def _count_session(d: dict | None) -> int:
        return sum(len(s.get("tiles", [])) for s in d["sections"]) if d else 0

    def _session_data(self) -> dict:
        return {"saved": time.strftime("%Y-%m-%d %H:%M:%S"), "version": VERSION, "sections": [
            {"name": s.name.get(), "trash": s.trash, "tiles": [
                {"path": str(t.item.path), "base_dir": str(t.item.base_dir), "from_zip": t.item.from_zip,
                 "origin": t.item.origin, "fixed_out": t.item.fixed_out} for t in s.tiles]}
            for s in self.sections]}

    def _autosave_soon(self):
        if self._session_ok and self._save_job is None:
            self._save_job = self.root.after(1200, self.autosave)

    def _autosave_tick(self):
        self.autosave()
        self.root.after(30000, self._autosave_tick)

    def autosave(self):
        self._save_job = None
        if not self._session_ok:
            return
        try:
            SESSION.parent.mkdir(parents=True, exist_ok=True)
            data = self._session_data()
            old = self._read_session(SESSION)
            n_new = self._count_session(data)
            # keep a backup of the last session that had photos (not more than every 5 minutes, or at once if the board is emptied)
            if old and self._count_session(old) and (n_new == 0 or time.monotonic() - self._last_bak > 300):
                if n_new == 0 or json.dumps(old["sections"]) != json.dumps(data["sections"]):
                    shutil.copy2(SESSION, SESSION.with_suffix(".bak"))
                    self._last_bak = time.monotonic()
            tmp = SESSION.with_suffix(".tmp")
            tmp.write_text(json.dumps(data, indent=1), encoding="utf-8")
            os.replace(tmp, SESSION)
        except OSError:
            pass

    def _offer_restore(self):
        d = self._read_session(SESSION)
        src = "your last session"
        if not self._count_session(d):
            d = self._read_session(SESSION.with_suffix(".bak"))
            src = "an earlier session that was emptied"
        n = self._count_session(d)
        if d and n and not self.busy:
            when = d.get("saved", "")
            if messagebox.askyesno(APP_NAME, f"Restore {src}?\n\n{n} photo(s) in {len(d['sections'])} section(s), saved {when}.\n\n"
                                   "Yes puts your sections and photos back exactly as you left them.\n"
                                   "No starts empty (the saved copy is kept until you add new photos)."):
                self._restore(d)
        self._session_ok = True
        self.autosave()

    def _restore(self, d: dict):
        have = {t.item.path for t in self.flat()}
        missing = 0
        for i, sd in enumerate(d["sections"]):
            if sd.get("trash"):
                sec = self._get_trash()
            elif i == 0:
                sec = self.sections[0]
            else:
                sec = Section(sd.get("name", f"Section {i}"))
                self._make_section_widgets(sec, self.boards[1].canvas, deletable=True)
                self.sections.insert(self.last_movable + 1, sec)
            if i == 0 and sd.get("name"):
                sec.name.set(sd["name"])
            for td in sd.get("tiles", []):
                p = Path(td["path"])
                if not p.exists():
                    missing += 1
                    continue
                if i == 0 and p in have:             # already added by a right-click this launch
                    continue
                it = core.Item(p, Path(td["base_dir"]), bool(td.get("from_zip")), td.get("origin", ""), bool(td.get("fixed_out")))
                sec.tiles.append(Tile(it))
                self._want_thumb(p)
        self.log(f"Restored your last session ({len(self.flat())} photo(s))."
                 + (f" {missing} photo(s) could not be found on disk and were skipped." if missing else ""))
        self.layout()

    # ---- settings
    def _load_settings(self):
        d = {"mode": "convert", "dest_mode": "sub", "subfolder": "JPG", "dest": "", "per_section": False,
             "rename": False, "start": 1, "digits": 2, "quality": 92, "max_side": 0}
        try:
            d.update(json.loads(SETTINGS.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            pass
        if d["mode"] not in MODES or d["mode"] == "rename":
            d["mode"] = "convert"        # rename-in-place is always a deliberate choice
        self.v = {
            "mode": tk.StringVar(value=d["mode"]), "dest_mode": tk.StringVar(value=d["dest_mode"]),
            "subfolder": tk.StringVar(value=d["subfolder"]), "dest": tk.StringVar(value=d["dest"]),
            "per_section": tk.BooleanVar(value=d["per_section"]), "rename": tk.BooleanVar(value=d["rename"]),
            "start": tk.StringVar(value=str(d["start"])), "digits": tk.StringVar(value=str(d["digits"])),
            "quality": tk.StringVar(value=str(d["quality"])), "max_side": tk.StringVar(value=str(d["max_side"])),
            "delete_heic": tk.BooleanVar(value=False), "permanent": tk.BooleanVar(value=False),
        }

    def _save_settings(self):
        d = {k: var.get() for k, var in self.v.items() if k not in ("delete_heic", "permanent")}
        try:
            SETTINGS.parent.mkdir(parents=True, exist_ok=True)
            SETTINGS.write_text(json.dumps(d, indent=1), encoding="utf-8")
        except OSError:
            pass

    @staticmethod
    def _int(s, default: int, lo: int = 0, hi: int = 10**6) -> int:
        try:
            return max(lo, min(hi, int(str(s).strip())))
        except ValueError:
            return default

    def options(self) -> core.Options:
        v = self.v
        return core.Options(
            mode=v["mode"].get(), quality=self._int(v["quality"].get(), 92, 40, 100),
            max_side=self._int(v["max_side"].get(), 0),
            delete_heic=v["delete_heic"].get() and v["mode"].get() == "convert",
            permanent_delete=v["permanent"].get(),
        )

    def subfolder(self) -> str:
        return core.clean_name(self.v["subfolder"].get(), "") if self.v["dest_mode"].get() == "sub" else ""

    # ---- layout of the window
    def _build(self):
        r = self.root
        try:
            self._icon = tk.PhotoImage(file=str(RES / "icon.png"))
            r.iconphoto(True, self._icon)
        except tk.TclError:
            pass
        head = tk.Frame(r, bg="white")
        head.pack(fill="x")
        try:
            lg = Image.open(RES / "logo.png").convert("RGBA")
            h = 46
            lg = lg.resize((int(lg.width * h / lg.height), h), Image.LANCZOS)
            self._logo = ImageTk.PhotoImage(lg)
            tk.Label(head, image=self._logo, bg="white").pack(side="left", padx=14, pady=6)
        except (OSError, tk.TclError):
            tk.Label(head, text="DRYSPACE SOLUTIONS", bg="white", fg=TEAL, font=("Segoe UI", 14, "bold")).pack(side="left", padx=14)
        tk.Label(head, text="Photo Converter", bg="white", fg=NAVY, font=("Segoe UI", 16, "bold")).pack(side="left", padx=(6, 0))
        self.burger = tk.Menubutton(head, text="\u2630", font=("Segoe UI", 18), bg="white", fg=NAVY, relief="flat",
                                    bd=0, activebackground="#E8ECF2", cursor="hand2", padx=10)
        bm = tk.Menu(self.burger, tearoff=0)
        bm.add_command(label="How to use this app (guide)", command=self.show_guide)
        bm.add_command(label="Watch the video guide", command=self.watch_video)
        bm.add_command(label="Send feedback...", command=self.feedback_dialog)
        bm.add_command(label="Check for updates", command=lambda: self.check_updates(manual=True))
        bm.add_separator()
        bm.add_command(label=f"About (version {VERSION})", command=self.about)
        self.burger["menu"] = bm
        self.burger.pack(side="right", padx=(0, 8))
        tk.Label(head, text=f"v{VERSION}   |   HEIC to JPG, removes all EXIF/GPS, sorts and numbers photos",
                 bg="white", fg="#555", font=("Segoe UI", 10)).pack(side="right", padx=6)
        self._gold = tk.Frame(r, bg=GOLD, height=4)
        self._gold.pack(fill="x")
        self.banner = tk.Label(r, bg="#FFF0C2", fg=NAVY, font=("Segoe UI", 10, "bold"), cursor="hand2", pady=5)
        self.banner.bind("<Button-1>", lambda e: self.do_update())

        body = ttk.Frame(r, padding=8)
        body.pack(fill="both", expand=True)
        self.hpw = ttk.PanedWindow(body, orient="horizontal")
        self.hpw.pack(fill="both", expand=True)
        left = ttk.Frame(self.hpw)
        right = ttk.Frame(self.hpw, width=PREVIEW_W + 20)
        self.hpw.add(left, weight=1)
        self.hpw.add(right, weight=0)
        self.right = right

        # toolbar
        bar = ttk.Frame(left)
        bar.pack(fill="x", pady=(0, 4))
        for text, cmd in (("Add photos...", self.add_files), ("Add folder...", self.add_folder),
                          ("+ Add section", self.add_section)):
            ttk.Button(bar, text=text, command=cmd).pack(side="left", padx=(0, 4))
        self.movebtn = ttk.Menubutton(bar, text="Move to...")
        self.movemenu = tk.Menu(self.movebtn, tearoff=0, postcommand=self._fill_move_menu)
        self.movebtn["menu"] = self.movemenu
        self.movebtn.pack(side="left", padx=(0, 4))
        self.copybtn = ttk.Menubutton(bar, text="Copy to...")
        self.copymenu = tk.Menu(self.copybtn, tearoff=0, postcommand=self._fill_copy_menu)
        self.copybtn["menu"] = self.copymenu
        self.copybtn.pack(side="left", padx=(0, 4))
        for text, cmd in (("Sort A-Z", self.sort_name), ("Sort by date", self.sort_date),
                          ("Remove", self.remove), ("Clear all", self.clear)):
            ttk.Button(bar, text=text, command=cmd).pack(side="left", padx=(0, 4))
        ttk.Label(bar, text="Size").pack(side="left", padx=(10, 2))
        ttk.Scale(bar, from_=90, to=300, value=self.thumb_size, length=110, command=self._size_changed).pack(side="left")

        tip = tk.Label(left, anchor="w", justify="left", wraplength=700, bg="#FFF6DC", fg=NAVY, padx=8, pady=3, font=("Segoe UI", 9),
                 text="Drop photos, PDFs or zip files here. Drag a photo into a section. To select many photos, drag a box, or use Ctrl or Shift. "
                      "Ctrl+C then Ctrl+V puts a copy of a photo in another section. Point at a photo to see it large at the top right "
                      "(use the mouse wheel there to zoom). Double-click a photo for a full-size view."
                 )
        tip.pack(fill="x", pady=(0, 4))
        tip.bind("<Configure>", lambda e: tip.configure(wraplength=max(300, e.width - 20)))

        # two boards in a resizable split: pinned top section above, scrolling sections below
        self.pw = ttk.PanedWindow(left, orient="vertical")
        self.pw.pack(fill="both", expand=True)
        self.boards = [Board(self, self.pw, True), Board(self, self.pw, False)]
        self.pw.add(self.boards[0].frame, weight=0)
        self.pw.add(self.boards[1].frame, weight=1)
        self.boards[0].frame.configure(height=300)
        r.drop_target_register(DND_FILES)
        r.dnd_bind("<<Drop>>", self.on_drop)

        self.prog = ttk.Progressbar(left, mode="determinate")
        self.prog.pack(fill="x", pady=(6, 2))
        self.logbox = ScrolledText(left, height=5, state="disabled", font=("Consolas", 9))
        self.logbox.pack(fill="x")

        # right-hand column: large preview on top, buttons pinned at the bottom, options in between
        pv = tk.Frame(right, bg="#E8ECF2", width=PREVIEW_W, height=PREVIEW_H)
        pv.pack(fill="x", padx=(8, 0))
        pv.pack_propagate(False)
        self.pv, self.pv_w, self.pv_h = pv, PREVIEW_W, PREVIEW_H
        right.bind("<Configure>", self._right_resized)
        self.preview = tk.Label(pv, bg="#E8ECF2", text="Hover over or select a photo\nto see it large here",
                                fg="#6B778A", font=("Segoe UI", 10))
        self.preview.pack(fill="both", expand=True)
        zb = tk.Frame(right)
        zb.pack(fill="x", padx=(8, 0), pady=(2, 0))
        for text, cmd in (("\u2212", lambda: self._pz_set(self.pzoom / 1.4)), ("+", lambda: self._pz_set(self.pzoom * 1.4)),
                          ("Fit", lambda: self._pz_set(1.0))):
            ttk.Button(zb, text=text, width=4, command=cmd).pack(side="left", padx=(0, 3))
        self.zlabel = tk.Label(zb, text="Zoom 100%. Mouse wheel zooms, drag moves, double-click resets.", fg="#6B778A", font=("Segoe UI", 8))
        self.zlabel.pack(side="left", padx=4)
        self.preview.bind("<MouseWheel>", self._pz_wheel)
        self.preview.bind("<ButtonPress-1>", self._pz_press)
        self.preview.bind("<B1-Motion>", self._pz_drag)
        self.preview.bind("<Double-Button-1>", lambda e: self._pz_set(1.0))
        self.prevcap = tk.Label(right, anchor="w", justify="left", fg=NAVY, font=("Segoe UI", 9, "bold"), wraplength=PREVIEW_W)
        self.prevcap.pack(fill="x", pady=(2, 4), padx=(8, 0))

        self.openbtn = ttk.Button(right, text="Open output folder", command=self.open_out, state="disabled")
        self.openbtn.pack(side="bottom", fill="x", pady=(4, 0))
        self.stop = ttk.Button(right, text="Stop", command=self._stop, state="disabled")
        self.stop.pack(side="bottom", fill="x")
        self.go = ttk.Button(right, text="Convert photos", command=self.start)
        self.go.pack(side="bottom", fill="x", pady=(8, 2), ipady=6)

        sf = ScrollFrame(right)
        sf.pack(fill="both", expand=True, padx=(8, 0))
        box = sf.inner

        m = ttk.LabelFrame(box, text="What to do", padding=6)
        m.pack(fill="x")
        for key, text in MODES.items():
            ttk.Radiobutton(m, text=text, value=key, variable=self.v["mode"], command=self._mode_changed).pack(anchor="w")
        self.modenote = ttk.Label(m, foreground="#555", wraplength=PREVIEW_W - 40, justify="left")
        self.modenote.pack(anchor="w", pady=(2, 0))

        o = ttk.LabelFrame(box, text="Where to save", padding=6)
        o.pack(fill="x", pady=(6, 0))
        self.rb_sub = ttk.Radiobutton(o, text="In a subfolder next to the photos:", value="sub",
                                      variable=self.v["dest_mode"], command=self._mode_changed)
        self.rb_sub.grid(row=0, column=0, columnspan=2, sticky="w")
        self.sub_entry = ttk.Entry(o, textvariable=self.v["subfolder"], width=16)
        self.sub_entry.grid(row=1, column=0, sticky="w", padx=(20, 0))
        self.rb_dir = ttk.Radiobutton(o, text="In a folder I choose:", value="dir",
                                      variable=self.v["dest_mode"], command=self._mode_changed)
        self.rb_dir.grid(row=2, column=0, columnspan=2, sticky="w", pady=(4, 0))
        self.dest_entry = ttk.Entry(o, textvariable=self.v["dest"], width=24)
        self.dest_entry.grid(row=3, column=0, sticky="we", padx=(20, 4))
        self.browse = ttk.Button(o, text="Browse...", width=9, command=self.browse_dest)
        self.browse.grid(row=3, column=1)
        self.persec = ttk.Checkbutton(o, text="Put each section in its own folder", variable=self.v["per_section"])
        self.persec.grid(row=4, column=0, columnspan=2, sticky="w", pady=(4, 0))
        ttk.Label(o, text="Photos from a zip or PDF go in <name>_converted\nnext to the zip or PDF (unless you choose a folder).",
                  foreground="#555").grid(row=5, column=0, columnspan=2, sticky="w")

        s = ttk.LabelFrame(box, text="Names (each section is numbered on its own)", padding=6)
        s.pack(fill="x", pady=(6, 0))
        ttk.Checkbutton(s, text="Rename photos as  SectionName_01, _02 ...", variable=self.v["rename"],
                        command=self.schedule_layout).grid(row=0, column=0, columnspan=4, sticky="w")
        ttk.Label(s, text="Start at").grid(row=1, column=0, sticky="w")
        ttk.Entry(s, textvariable=self.v["start"], width=5).grid(row=1, column=1, sticky="w", padx=4)
        ttk.Label(s, text="Digits").grid(row=1, column=2, sticky="e")
        ttk.Entry(s, textvariable=self.v["digits"], width=3).grid(row=1, column=3, sticky="w", padx=4)
        for k in ("start", "digits"):
            self.v[k].trace_add("write", lambda *a: self.schedule_layout())

        self.qf = ttk.LabelFrame(box, text="Quality", padding=6)
        ttk.Label(self.qf, text="JPG quality (40-100)").grid(row=0, column=0, sticky="w")
        ttk.Entry(self.qf, textvariable=self.v["quality"], width=5).grid(row=0, column=1, padx=4)
        ttk.Label(self.qf, text="Longest side px (0 = full)").grid(row=1, column=0, sticky="w")
        ttk.Entry(self.qf, textvariable=self.v["max_side"], width=6).grid(row=1, column=1, padx=4)

        self.df = ttk.LabelFrame(box, text="Original HEIC files", padding=6)
        ttk.Checkbutton(self.df, text="Delete each HEIC after its JPG\nis converted AND verified",
                        variable=self.v["delete_heic"]).pack(anchor="w")
        ttk.Checkbutton(self.df, text="Delete permanently (skip Recycle Bin)", variable=self.v["permanent"]).pack(anchor="w")
        ttk.Label(self.df, text="Default: Recycle Bin. Failed photos are never deleted.\nPhotos from a zip or PDF are never deleted.",
                  foreground="#555").pack(anchor="w")
        sf.bind_wheel()
        self.sf = sf
        self._mode_changed()

    def _right_resized(self, e):
        w = max(240, e.width - 10)
        h = max(180, min(int(w * 0.75), int(self.root.winfo_height() * 0.42)))
        if (w, h) != (self.pv_w, self.pv_h):
            self.pv_w, self.pv_h = w, h
            self.pv.configure(width=w, height=h)
            self.prevcap.configure(wraplength=w)
            self.modenote.configure(wraplength=max(200, w - 40))
            self._render_preview()

    def _mode_changed(self):
        mode, dm = self.v["mode"].get(), self.v["dest_mode"].get()
        inplace = mode == "rename"
        notes = {
            "convert": "New clean JPG files. Originals are left alone unless you tick delete below.",
            "copy": "Copies of the files under their new names. Any file type. Metadata is kept.",
            "rename": "The files themselves get new names. No copies, and they stay in their own folders. Metadata is kept.",
        }
        self.modenote.configure(text=notes[mode])
        self.go.configure(text={"convert": "Convert photos", "copy": "Copy with new names", "rename": "Rename files"}[mode])
        for w, off in ((self.rb_sub, inplace), (self.rb_dir, inplace), (self.sub_entry, inplace or dm != "sub"),
                       (self.dest_entry, inplace or dm != "dir"), (self.browse, inplace or dm != "dir"),
                       (self.persec, inplace)):
            w.configure(state="disabled" if off else "normal")
        for f in (self.qf, self.df):
            f.pack_forget()
        if mode == "convert":
            self.qf.pack(fill="x", pady=(6, 0))
            self.df.pack(fill="x", pady=(6, 0))
            self.sf.bind_wheel(self.qf)
            self.sf.bind_wheel(self.df)
        self.schedule_layout()

    def browse_dest(self):
        d = filedialog.askdirectory(title="Choose where to save the photos", mustexist=False)
        if d:
            self.v["dest"].set(os.path.normpath(d))
            self.v["dest_mode"].set("dir")
            self._mode_changed()

    def log(self, s: str):
        self.logbox.configure(state="normal")
        self.logbox.insert("end", s + "\n")
        self.logbox.see("end")
        self.logbox.configure(state="disabled")

    # ---- sections
    def _make_section_widgets(self, sec: Section, parent, deletable: bool):
        f = tk.Frame(parent, bg=NAVY)
        sec.count = tk.Label(f, text="", bg=NAVY, fg=GOLD, font=("Segoe UI", 9, "bold"), width=10, anchor="w")
        sec.count.pack(side="left", padx=(8, 4))
        tk.Label(f, text="Section name:", bg=NAVY, fg="white", font=("Segoe UI", 9)).pack(side="left", padx=(0, 4))
        if deletable:
            tk.Button(f, text="Remove section", command=lambda: self.remove_section(sec), relief="flat",
                      bg="#33497A", fg="white", font=("Segoe UI", 8)).pack(side="right", padx=(4, 8))
            sec.down = tk.Button(f, text="\u25BC", width=3, command=lambda: self.move_section(sec, 1), relief="flat",
                                 bg="#33497A", fg="white", disabledforeground="#6F7FA3", font=("Segoe UI", 8))
            sec.down.pack(side="right", padx=1)
            sec.up = tk.Button(f, text="\u25B2", width=3, command=lambda: self.move_section(sec, -1), relief="flat",
                               bg="#33497A", fg="white", disabledforeground="#6F7FA3", font=("Segoe UI", 8))
            sec.up.pack(side="right", padx=1)
        sec.warn = tk.Label(f, text="", bg=NAVY, fg=GOLD, font=("Segoe UI", 8, "italic"))
        sec.warn.pack(side="right", padx=(0, 6))
        e = tk.Entry(f, textvariable=sec.name, width=10, font=("Segoe UI", 10, "bold"))
        e.pack(side="left", fill="x", expand=True, pady=4, padx=(0, 6))
        e.bind("<KeyRelease>", lambda ev: self.schedule_layout())

        def wheel(ev, c=parent):          # keep scrolling when the pointer is over a section header
            c.yview_scroll(int(-ev.delta / 120) * 2, "units")
            return "break"
        for w in (f, *f.winfo_children()):
            w.bind("<MouseWheel>", wheel)
        sec.frame, sec.entry = f, e

    @property
    def last_movable(self) -> int:
        return max(i for i, s in enumerate(self.sections) if not s.trash)

    @property
    def trash(self) -> Section | None:
        return next((s for s in self.sections if s.trash), None)

    def _get_trash(self) -> Section:
        t = self.trash
        if t is None:
            t = Section("Recently removed", trash=True)
            f = tk.Frame(self.boards[1].canvas, bg="#7A2E2E")
            t.count = tk.Label(f, text="", bg="#7A2E2E", fg="#FFD27A", font=("Segoe UI", 9, "bold"), width=10, anchor="w")
            t.count.pack(side="left", padx=(8, 4))
            tk.Label(f, text="Recently removed - these are NOT converted. Drag a photo back up into a section to restore it.",
                     bg="#7A2E2E", fg="white", font=("Segoe UI", 9)).pack(side="left", padx=(0, 4), pady=6)
            for text, cmd in (("Empty", self.empty_trash), ("Restore all", self.restore_all)):
                tk.Button(f, text=text, command=cmd, relief="flat", bg="#A04545", fg="white",
                          font=("Segoe UI", 8)).pack(side="right", padx=(4, 8))

            def wheel(ev, c=self.boards[1].canvas):
                c.yview_scroll(int(-ev.delta / 120) * 2, "units")
                return "break"
            for w in (f, *f.winfo_children()):
                w.bind("<MouseWheel>", wheel)
            t.frame = f
            self.sections.append(t)                      # always the last section
        return t

    def restore_all(self):
        t = self.trash
        if t and t.tiles:
            n = len(t.tiles)
            self.sections[0].tiles.extend(t.tiles)
            t.tiles = []
            self.log(f"Restored {n} photo(s) to '{self.sections[0].name.get()}'.")
            self.layout()

    def empty_trash(self):
        t = self.trash
        if t and t.tiles and messagebox.askyesno(
                APP_NAME, f"Remove these {len(t.tiles)} photo(s) from the board for good?\n\n(Your files on disk are not touched.)"):
            self.selected -= set(t.tiles)
            t.tiles = []
            self.layout()

    def _tidy_trash(self):
        t = self.trash
        if t is not None and not t.tiles:
            self.sections.remove(t)
            t.frame.destroy()

    def move_section(self, sec: Section, d: int):
        i = self.sections.index(sec)
        j = i + d
        if sec.trash or i < 1 or j < 1 or j > self.last_movable:
            return
        self.sections[i], self.sections[j] = self.sections[j], self.sections[i]
        self.layout()
        self.root.update_idletasks()
        b = self.boards[1]
        c = b.canvas
        for y0, y1, gi, _ in b.bands:
            if gi == j:
                total = float(c.cget("scrollregion").split()[3])
                if y0 < c.canvasy(0) or y1 > c.canvasy(c.winfo_height()):
                    c.yview_moveto(max(0.0, (y0 - 6) / total))
                break

    def add_section(self):
        sec = Section(f"Section {sum(1 for s in self.sections if not s.trash)}")
        self._make_section_widgets(sec, self.boards[1].canvas, deletable=True)
        self.sections.insert(self.last_movable + 1, sec)
        self.layout()
        self.root.update_idletasks()
        self.boards[1].canvas.yview_moveto(1.0)
        sec.entry.focus_set()
        sec.entry.select_range(0, "end")

    def remove_section(self, sec: Section):
        if sec is self.sections[0]:
            return
        self.sections[0].tiles.extend(sec.tiles)
        self.sections.remove(sec)
        sec.frame.destroy()
        self.layout()

    def _fill_move_menu(self):
        self.movemenu.delete(0, "end")
        for sec in (s for s in self.sections if not s.trash):
            self.movemenu.add_command(label=sec.name.get() or "(no name)", command=lambda s=sec: self.move_selected_to(s))

    def _fill_copy_menu(self):
        self.copymenu.delete(0, "end")
        for sec in (s for s in self.sections if not s.trash):
            self.copymenu.add_command(label=sec.name.get() or "(no name)", command=lambda s=sec: self.copy_selected_to(s))

    def _selected_in_order(self) -> list[Tile]:
        return [t for t in self.flat() if t in self.selected]

    def copy_selected_to(self, target: Section):
        src = self._selected_in_order()
        if not src or target.trash:
            self.log("Select a photo first, then choose a section to copy it to.")
            return
        target.tiles.extend(Tile(replace(t.item)) for t in src)
        self.log(f"Copied {len(src)} photo(s) to '{target.name.get()}'. The originals stay where they are.")
        self.layout()

    def duplicate_selected(self):
        if self.busy:
            return "break"
        n = 0
        for s in self.sections:
            if s.trash:
                continue
            out: list[Tile] = []
            for t in s.tiles:
                out.append(t)
                if t in self.selected:
                    out.append(Tile(replace(t.item)))
                    n += 1
            s.tiles = out
        if n:
            self.log(f"Duplicated {n} photo(s) next to the original.")
            self.layout()
        return "break"

    def copy_clip(self):
        src = self._selected_in_order()
        self._clip = [t.item for t in src]
        if src:
            self.log(f"Copied {len(src)} photo(s). Click a photo or section, then press Ctrl+V to paste.")
        return "break"

    def paste_clip(self):
        if self.busy or not self._clip:
            return "break"
        target = self.active_sec if self.active_sec in self.sections and not self.active_sec.trash else self.sections[0]
        new = [Tile(replace(it)) for it in self._clip]
        at = target.tiles.index(self.cursor) + 1 if self.cursor in target.tiles else len(target.tiles)
        target.tiles[at:at] = new
        self.selected = set(new)
        self.cursor = self.anchor = new[-1]
        self.log(f"Pasted {len(new)} photo(s) into '{target.name.get()}'.")
        self.layout()
        for b in self.boards:
            b.see(new[-1])
        return "break"

    def move_selected_to(self, target: Section):
        moving = [t for t in self.flat() if t in self.selected]
        if not moving:
            return
        for s in self.sections:
            s.tiles = [t for t in s.tiles if t not in self.selected]
        target.tiles.extend(moving)
        self.layout()

    # ---- helpers
    def flat(self) -> list[Tile]:
        return [t for s in self.sections for t in s.tiles]

    def section_of(self, tile: Tile) -> Section | None:
        return next((s for s in self.sections if tile in s.tiles), None)

    def stem_for(self, sec: Section, idx: int, tile: Tile) -> str | None:
        if sec.trash or not self.v["rename"].get():
            return None
        n = self._int(self.v["start"].get(), 1) + idx
        digits = self._int(self.v["digits"].get(), 2, 1, 6)
        return f"{core.clean_name(sec.name.get())}_{n:0{digits}d}"

    def display_name(self, sec: Section, idx: int, tile: Tile) -> str:
        if sec.trash:
            return tile.item.path.name
        stem = self.stem_for(sec, idx, tile)
        ext = ".jpg" if self.v["mode"].get() == "convert" else tile.item.path.suffix
        if stem:
            return f"{stem}{ext}"
        return tile.item.path.stem + ext if self.v["mode"].get() == "convert" else tile.item.path.name

    def board_at_root(self, xr: int, yr: int) -> Board | None:
        for b in self.boards:
            c = b.canvas
            if c.winfo_rootx() <= xr < c.winfo_rootx() + c.winfo_width() and c.winfo_rooty() <= yr < c.winfo_rooty() + c.winfo_height():
                return b
        return None

    # ---- adding / removing photos
    def add_paths(self, paths: list[str], section: Section | None = None) -> int:
        if self.busy:
            self.log("Busy - add photos when the current job has finished.")
            return 0
        section = section if section is not None and not section.trash else self.sections[0]
        if any(str(p).lower().endswith(".pdf") for p in paths):
            self.log("Reading PDF pages... please wait.")
            self.root.update_idletasks()
        paths, shallow = self._check_big_folders(paths)
        if not paths:
            return 0
        items, notes = core.collect(paths, self.subfolder(), self.tmp, shallow)
        trash = self.trash
        removed = {t.item.path: t for t in trash.tiles} if trash else {}
        have = {t.item.path for t in self.flat()} - set(removed)
        added = 0
        room = MAX_PHOTOS - len(self.flat())
        skipped = 0
        for it in items:
            if it.path in have:
                continue
            if added >= room:
                skipped += 1
                continue
            if it.path in removed:                      # it was removed earlier: put that one back
                trash.tiles.remove(removed.pop(it.path))
                section.tiles.append(Tile(it))
                added += 1
                continue
            section.tiles.append(Tile(it))
            self._want_thumb(it.path)
            added += 1
        for n in notes:
            self.log(n)
        if skipped:
            notes.append(f"The app holds up to {MAX_PHOTOS:,} photos at a time. {skipped:,} photo(s) were not added.")
            messagebox.showwarning(APP_NAME, notes[-1] + "\n\nConvert and clear these first, then add the rest.")
            self.log(notes[-1])
        if added:
            self.log(f"Added {added} photo(s) to '{section.name.get()}'.")
        self.layout()
        self.last_arrival = time.monotonic()
        return added

    def _check_big_folders(self, paths: list[str]) -> tuple[list[str], set[Path]]:
        """Right-clicking the desktop or a top-level folder can hand over thousands of photos, so ask first."""
        keep, shallow = [], set()
        room = MAX_PHOTOS - len(self.flat())
        for raw in paths:
            p = Path(raw)
            if not p.is_dir():
                keep.append(raw)
                continue
            total, top, online = core.count_images(p, self.subfolder())
            if total <= ASK_ABOVE and total <= room:
                keep.append(raw)
                continue
            text = f"The folder '{p.name}' holds {total:,} photos, including the folders inside it."
            if online:
                text += f"\n{online:,} of them are online only and would have to be downloaded."
            top_fits = 0 < top <= room and top < total
            if total <= room:
                if top_fits:
                    ans = messagebox.askyesnocancel(APP_NAME, text + f"\n\nYes: add all {total:,}\n"
                                                    f"No: add only the {top:,} directly in this folder\nCancel: add nothing")
                else:
                    ans = True if messagebox.askyesno(APP_NAME, text + "\n\nAdd them all?", default="no") else None
            else:
                text += f"\n\nThat is more than the app can hold ({MAX_PHOTOS:,} at a time)."
                if top_fits:
                    ans = False if messagebox.askyesno(APP_NAME, text + f"\n\nAdd only the {top:,} directly in this folder?",
                                                       default="no") else None
                else:
                    messagebox.showinfo(APP_NAME, text + "\n\nOpen a smaller folder inside it instead.")
                    ans = None
            if ans is None:
                self.log(f"Nothing added from '{p.name}'.")
                continue
            keep.append(raw)
            if ans is False:
                shallow.add(p)
        return keep, shallow

    def on_drop(self, event):
        section = self.sections[0]
        b = self.board_at_root(event.x_root, event.y_root)
        if b:
            gi = b.band_at(b.canvas.canvasy(event.y_root - b.canvas.winfo_rooty()))
            if gi is not None:
                section = self.sections[gi]
        dropped = list(self.root.tk.splitlist(event.data))
        self.root.after(50, lambda: self.add_paths(dropped, section))     # let Explorer finish the drag before any question

    def add_files(self):
        f = filedialog.askopenfilenames(title="Choose photos, PDFs or zip files", filetypes=[
            ("Photos, PDFs and zips", "*.heic *.heif *.jpg *.jpeg *.png *.webp *.tif *.tiff *.bmp *.pdf *.zip"), ("All files", "*.*")])
        if f:
            self.add_paths(list(f))

    def add_folder(self):
        f = filedialog.askdirectory(title="Choose a folder of photos")
        if f:
            self.add_paths([f])

    def remove(self):
        if self.busy:
            return
        gone = [t for s in self.sections if not s.trash for t in s.tiles if t in self.selected]
        for s in self.sections:                         # photos already in "Recently removed" are dropped from the board
            s.tiles = [t for t in s.tiles if t not in self.selected]
        if gone:
            self._get_trash().tiles.extend(gone)
            self.log(f"Removed {len(gone)} photo(s). They are in 'Recently removed' at the bottom, so you can drag them back.")
        self.selected.clear()
        self.cursor = self.anchor = None
        self.layout()

    def clear(self):
        """Clear all: every photo AND every extra section (the top 'Photos' section stays)."""
        if self.busy:
            return
        if (self.flat() or len(self.sections) > 1) and not messagebox.askyesno(
                APP_NAME, "Clear all photos and sections from the board?\n\n"
                "The photos go to 'Recently removed' at the bottom so you can get them back. (Your files on disk are not touched.)"):
            return
        gone = [t for s in self.sections if not s.trash for t in s.tiles]
        trash = self.trash
        for s in self.sections[1:]:
            if not s.trash:
                s.frame.destroy()
        self.sections[:] = [self.sections[0]] + ([trash] if trash else [])
        self.sections[0].tiles.clear()
        if gone:
            self._get_trash().tiles.extend(gone)
        self.selected.clear()
        self.cursor = self.anchor = self.prev_tile = None
        self.set_preview(None)
        self.layout()

    def sort_name(self):
        for s in self.sections:
            s.tiles.sort(key=lambda t: core.natural_key(t.item.path.name))
        self.layout()

    def sort_date(self):
        def mt(t):
            try:
                return t.item.path.stat().st_mtime
            except OSError:
                return 0
        for s in self.sections:
            s.tiles.sort(key=mt)
        self.layout()

    def select_all(self):
        self.selected = set(self.flat())
        self.layout()
        return "break"

    # ---- thumbnails and big previews
    def _want_thumb(self, path: Path):
        if path not in self.thumbs and path not in self.thumb_wanted:
            self.thumb_wanted.add(path)
            self.thumb_q.put(path)

    def _thumb_worker(self):
        while True:
            path = self.thumb_q.get()
            try:
                with Image.open(path) as im:
                    try:
                        im.draft("RGB", (720, 720))
                    except Exception:  # noqa: BLE001
                        pass
                    im = ImageOps.exif_transpose(im).convert("RGB")
                    im.thumbnail((360, 360))
                    self.thumbs[path] = im.copy()
            except Exception:  # noqa: BLE001
                self.thumbs[path] = Image.new("RGB", (120, 90), (220, 220, 220))
            self.q.put(("thumb",))

    def _big_worker(self):
        while True:
            path = self.big_q.get()
            while not self.big_q.empty():       # only the most recent request matters
                path = self.big_q.get()
            if path in self.big:
                self.q.put(("big", path))
                continue
            try:
                with Image.open(path) as im:
                    try:
                        im.draft("RGB", (2000, 2000))
                    except Exception:  # noqa: BLE001
                        pass
                    im = ImageOps.exif_transpose(im).convert("RGB")
                    im.thumbnail((3000, 3000))
                    if len(self.big) > 8:
                        self.big.pop(next(iter(self.big)))
                    self.big[path] = im.copy()
            except Exception:  # noqa: BLE001
                pass
            self.q.put(("big", path))

    def photo(self, tile: Tile, size: int):
        pil = self.thumbs.get(tile.item.path)
        key = (tile.item.path, size, True) if pil is not None else (None, size, False)     # one shared placeholder per size
        ph = self.photos.get(key)
        if ph is None:
            if pil is None:
                ph = ImageTk.PhotoImage(Image.new("RGB", (size, int(size * 0.8)), (232, 236, 242)))
            else:
                im = pil.copy()
                im.thumbnail((size, max(40, int(size * 0.8))))   # fits the tile, portrait or landscape
                ph = ImageTk.PhotoImage(im)
            self.photos[key] = ph
        return ph

    def _size_changed(self, val):
        self.thumb_size = int(float(val))
        self.photos.clear()
        self.schedule_layout()

    # ---- the large preview panel (top right)
    def set_preview(self, tile: Tile | None):
        if tile is not self.prev_tile:
            self.pzoom, self.pcx, self.pcy = 1.0, 0.5, 0.5
        self.prev_tile = tile
        if tile is None:
            self.preview.configure(image="", text="Hover over or select a photo\nto see it large here")
            self.prevcap.configure(text="")
            return
        sec = self.section_of(tile)
        if sec and sec.trash:
            self.prevcap.configure(text=f"{tile.item.path.name}\nRemoved - not converted. Drag it back into a section to restore it.")
        elif sec:
            idx = sec.tiles.index(tile)
            self.prevcap.configure(text=f"{tile.item.path.name}\n{sec.name.get()}  |  will be saved as {self.display_name(sec, idx, tile)}")
        self._render_preview()
        self.big_q.put(tile.item.path)

    def _render_preview(self):
        t = self.prev_tile
        if not t:
            return
        pil = self.big.get(t.item.path) or self.thumbs.get(t.item.path)
        if pil is None:
            self.preview.configure(image="", text="Loading...")
            self._pdisp = None
            return
        z = self.pzoom
        aw, ah = max(50, self.pv_w - 4), max(50, self.pv_h - 4)
        if z > 1.0:
            W, H = pil.size
            cw, chh = max(8, int(W / z)), max(8, int(H / z))
            x0 = int(min(max(self.pcx * W - cw / 2, 0), W - cw))
            y0 = int(min(max(self.pcy * H - chh / 2, 0), H - chh))
            self.pcx, self.pcy = (x0 + cw / 2) / W, (y0 + chh / 2) / H
            im = pil.crop((x0, y0, x0 + cw, y0 + chh))
            k = min(aw / im.width, ah / im.height)
            im = im.resize((max(1, int(im.width * k)), max(1, int(im.height * k))), Image.LANCZOS)
        else:
            im = pil.copy()
            im.thumbnail((aw, ah), Image.LANCZOS)
        self._pdisp = im.size
        self.prev_photo = ImageTk.PhotoImage(im)
        self.preview.configure(image=self.prev_photo, text="")
        self.zlabel.configure(text=f"Zoom {int(z * 100)}%. Mouse wheel zooms, drag moves, double-click resets.")

    def _pz_set(self, z2: float, mx: int | None = None, my: int | None = None):
        if self.prev_tile is None or self._pdisp is None:
            return
        z = self.pzoom
        z2 = min(8.0, max(1.0, z2))
        if mx is not None and my is not None:
            dw, dh = self._pdisp
            lw, lh = self.preview.winfo_width(), self.preview.winfo_height()
            u = min(1.0, max(0.0, (mx - (lw - dw) / 2) / dw))
            v = min(1.0, max(0.0, (my - (lh - dh) / 2) / dh))
            fx, fy = self.pcx - 0.5 / z + u / z, self.pcy - 0.5 / z + v / z      # point under the pointer stays put
            self.pcx, self.pcy = fx - u / z2 + 0.5 / z2, fy - v / z2 + 0.5 / z2
        self.pzoom = z2
        if z2 <= 1.0:
            self.pcx = self.pcy = 0.5
        self._render_preview()

    def _pz_wheel(self, e):
        self._pz_set(self.pzoom * (1.25 if e.delta > 0 else 1 / 1.25), e.x, e.y)
        return "break"

    def _pz_press(self, e):
        self._pdrag = (e.x, e.y, self.pcx, self.pcy)

    def _pz_drag(self, e):
        if not self._pdrag or self.pzoom <= 1.0 or not self._pdisp:
            return
        sx, sy, cx0, cy0 = self._pdrag
        dw, dh = self._pdisp
        self.pcx = cx0 - (e.x - sx) / (dw * self.pzoom)
        self.pcy = cy0 - (e.y - sy) / (dh * self.pzoom)
        self._render_preview()

    def on_hover(self, board: Board, e):
        if self._press or self.busy:
            return
        t = board.tile_at(board.canvas.canvasx(e.x), board.canvas.canvasy(e.y))
        if t and t is not self.prev_tile:
            self.set_preview(t)

    def on_leave(self):
        if not self._press and self.cursor and self.cursor is not self.prev_tile and self.cursor in self.flat():
            self.set_preview(self.cursor)

    # ---- drawing
    def schedule_layout(self):
        if self._relayout_job is None:
            self._relayout_job = self.root.after(60, self.layout)

    def layout(self):
        self._relayout_job = None
        self._tidy_trash()
        for b in self.boards:
            b.layout()
        self._autosave_soon()

    # ---- mouse handling
    def on_press(self, board: Board, e):
        board.canvas.focus_set()
        cx, cy = board.canvas.canvasx(e.x), board.canvas.canvasy(e.y)
        hit = board.tile_at(cx, cy)
        gi_active = board.band_at(cy)
        if gi_active is not None and gi_active < len(self.sections):
            self.active_sec = self.sections[gi_active]
        self._press = (board, cx, cy, hit, e.state, e.x_root, e.y_root)
        self._dragging = False
        if self.busy:
            return
        ctrl, shift = bool(e.state & 0x4), bool(e.state & 0x1)
        if hit:
            order = self.flat()
            if ctrl:
                self.selected.symmetric_difference_update({hit})
                self.anchor = hit
            elif shift and self.anchor in order:
                a, b = sorted((order.index(self.anchor), order.index(hit)))
                self.selected = set(order[a:b + 1])
            else:
                if hit not in self.selected:
                    self.selected = {hit}
                self.anchor = hit
            self.cursor = hit
            self.set_preview(hit)
        else:
            self._band_base = set(self.selected) if ctrl else set()
            if not ctrl:
                self.selected.clear()
        self.layout()

    def _rubber_band(self, e):
        board, px, py, _, _, xr0, yr0 = self._press
        c = board.canvas
        cx, cy = c.canvasx(e.x_root - c.winfo_rootx()), c.canvasy(e.y_root - c.winfo_rooty())
        ry = e.y_root - c.winfo_rooty()
        if ry < 20:
            c.yview_scroll(-1, "units")
        elif ry > c.winfo_height() - 20:
            c.yview_scroll(1, "units")
        x0, x1, y0, y1 = min(px, cx), max(px, cx), min(py, cy), max(py, cy)
        hit = {r[4] for r in board.rects if r[0] <= x1 and r[2] >= x0 and r[1] <= y1 and r[3] >= y0}
        new = self._band_base | hit
        if new != self.selected:
            self.selected = new
            board.layout()
        c.delete("band")
        c.create_rectangle(x0, y0, x1, y1, outline=TEAL, fill="#BFE6F0", stipple="gray25", width=2, tags="band")

    def _ghost_show(self, tile: Tile, xr: int, yr: int):
        if self._ghost is None:
            g = tk.Toplevel(self.root)
            g.overrideredirect(True)
            g.attributes("-topmost", True)
            try:
                g.attributes("-alpha", 0.88)
            except tk.TclError:
                pass
            ph = self.photo(tile, 90)
            n = len(self.selected)
            lbl = tk.Label(g, image=ph, bd=3, bg=GOLD, text=f"{n} photos" if n > 1 else "", compound="bottom",
                           fg=NAVY, font=("Segoe UI", 9, "bold"))
            lbl.image = ph
            lbl.pack()
            self._ghost = g
        self._ghost.geometry(f"+{xr + 16}+{yr + 16}")

    def _ghost_hide(self):
        if self._ghost is not None:
            self._ghost.destroy()
            self._ghost = None

    def on_motion(self, e):
        if self.busy or not self._press:
            return
        if not self._press[3]:
            if self._dragging or abs(e.x_root - self._press[5]) + abs(e.y_root - self._press[6]) >= 6:
                self._dragging = True
                self._rubber_band(e)
            return
        _, _, _, hit, _, xr0, yr0 = self._press
        if not self._dragging and abs(e.x_root - xr0) + abs(e.y_root - yr0) < 8:
            return
        self._dragging = True
        for b in self.boards:
            b.canvas.delete("ind")
        self._ghost_show(hit, e.x_root, e.y_root)
        tb = self.board_at_root(e.x_root, e.y_root)
        if tb:
            c = tb.canvas
            cx, cy = c.canvasx(e.x_root - c.winfo_rootx()), c.canvasy(e.y_root - c.winfo_rooty())
            tgt = tb.drop_target(cx, cy)
            if tgt:
                tb.show_indicator(*tgt)
            ry = e.y_root - c.winfo_rooty()
            if ry < 28:
                c.yview_scroll(-1, "units")
            elif ry > c.winfo_height() - 28:
                c.yview_scroll(1, "units")

    def on_release(self, e):
        if not self._press:
            return
        self._press_board, _, _, hit, state, _, _ = self._press
        self._press = None
        self._ghost_hide()
        for b in self.boards:
            b.canvas.delete("ind")
        if self.busy:
            return
        if self._dragging and not hit:
            board0 = self._press_board
            board0.canvas.delete("band")
            ordered = [t for t in self.flat() if t in self.selected]
            if ordered:
                self.anchor = self.cursor = ordered[0] if len(ordered) == 1 else ordered[-1]
                self.set_preview(self.cursor)
        elif self._dragging and hit:
            tb = self.board_at_root(e.x_root, e.y_root)
            if tb:
                c = tb.canvas
                tgt = tb.drop_target(c.canvasx(e.x_root - c.winfo_rootx()), c.canvasy(e.y_root - c.winfo_rooty()))
                if tgt:
                    gi, idx, _ = tgt
                    target = self.sections[gi]
                    moving = [t for t in self.flat() if t in self.selected]
                    before = sum(1 for t in target.tiles[:idx] if t in self.selected)
                    for s in self.sections:
                        s.tiles = [t for t in s.tiles if t not in self.selected]
                    final = idx - before
                    target.tiles[final:final] = moving
        elif hit and not (state & 0x5) and len(self.selected) > 1:
            self.selected = {hit}
        self._dragging = False
        self.layout()

    def on_double(self, board: Board, e):
        t = board.tile_at(board.canvas.canvasx(e.x), board.canvas.canvasy(e.y))
        if t:
            self.view_large(t)

    def on_space(self):
        t = self.cursor if self.cursor in self.flat() else None
        if t:
            self.view_large(t)
        return "break"

    # ---- keyboard selection
    def on_key(self, key: str, e):
        order = self.flat()
        if not order or self.busy:
            return "break"
        cur = self.cursor if self.cursor in order else (self.anchor if self.anchor in order else order[0])
        i = order.index(cur)
        if key == "Left":
            j = i - 1
        elif key == "Right":
            j = i + 1
        elif key == "Home":
            j = 0
        elif key == "End":
            j = len(order) - 1
        else:
            j = self._vertical(order, cur, i, 1 if key == "Down" else -1)
        j = max(0, min(len(order) - 1, j))
        new = order[j]
        if e.state & 0x1:                                  # Shift: extend the range from the anchor
            a0 = order.index(self.anchor) if self.anchor in order else i
            a, b = sorted((a0, j))
            self.selected = set(order[a:b + 1])
        else:
            self.selected = {new}
            self.anchor = new
        self.cursor = new
        self.layout()
        for b in self.boards:
            if b.rect_of(new):
                b.see(new)
                b.canvas.focus_set()
        self.set_preview(new)
        return "break"

    def _vertical(self, order: list[Tile], cur: Tile, i: int, d: int) -> int:
        for b in self.boards:
            r = b.rect_of(cur)
            if not r:
                continue
            cx, cy = (r[0] + r[2]) / 2, (r[1] + r[3]) / 2
            cands = [(abs(cy - (q[1] + q[3]) / 2), abs(cx - (q[0] + q[2]) / 2), q[4]) for q in b.rects
                     if (q[1] + q[3]) / 2 * d > cy * d + b.ch / 2]
            if cands:
                near_row = min(c[0] for c in cands)
                row = [c for c in cands if c[0] - near_row < b.ch / 2]
                return order.index(min(row, key=lambda c: c[1])[2])
            return i + d * b.cols                          # no tile there: jump by one row's worth
        return i

    # ---- large viewer
    def view_large(self, tile: Tile):
        order = self.flat()
        state = {"i": order.index(tile)}
        win = tk.Toplevel(self.root)
        win.configure(bg="black")
        win.geometry("1100x820")
        lbl = tk.Label(win, bg="black")
        lbl.pack(fill="both", expand=True)
        cap = tk.Label(win, bg="black", fg="white", font=("Segoe UI", 10))
        cap.pack(fill="x")

        def show():
            t = order[state["i"]]
            win.title(f"{t.item.path.name}   ({state['i'] + 1} of {len(order)})")
            try:
                with Image.open(t.item.path) as im:
                    im = ImageOps.exif_transpose(im).convert("RGB")
                    im.thumbnail((max(win.winfo_width(), 400), max(win.winfo_height() - 40, 300)))
                    win._ph = ImageTk.PhotoImage(im)
                lbl.configure(image=win._ph, text="")
            except Exception as ex:  # noqa: BLE001
                lbl.configure(image="", text=f"Cannot show this photo\n{ex}", fg="white")
            sec = self.section_of(t)
            cap.configure(text=f"{sec.name.get() if sec else ''}   |   {t.item.path.name}   |   Left / Right arrows to move, Esc to close")

        def step(d):
            state["i"] = (state["i"] + d) % len(order)
            show()
        win.bind("<Left>", lambda e: step(-1))
        win.bind("<Right>", lambda e: step(1))
        win.bind("<Escape>", lambda e: win.destroy())
        win.focus_force()
        win.after(100, show)

    # ---- converting
    def build_jobs(self) -> list[core.Job]:
        mode, dm = self.v["mode"].get(), self.v["dest_mode"].get()
        sub = self.subfolder()
        dest = Path(self.v["dest"].get().strip()) if dm == "dir" else None
        jobs = []
        for sec in self.sections:
            if sec.trash:
                continue
            for i, t in enumerate(sec.tiles):
                if mode == "rename":
                    out = t.item.path.parent
                else:
                    out = dest if dest else core.resolve_out(t.item, sub)
                    if self.v["per_section"].get():
                        out = out / core.clean_name(sec.name.get())
                jobs.append(core.Job(t.item, out, self.stem_for(sec, i, t)))
        return jobs

    def start(self):
        if self.busy:
            return
        jobs = self.build_jobs()
        if not jobs:
            messagebox.showinfo(APP_NAME, "Add some photos first.")
            return
        mode, o = self.v["mode"].get(), self.options()
        if self.v["dest_mode"].get() == "dir" and mode != "rename" and not self.v["dest"].get().strip():
            messagebox.showinfo(APP_NAME, "Choose a folder with Browse... or switch back to 'In a subfolder'.")
            return
        paths = [j.item.path for j in jobs]
        if mode == "rename" and len(set(paths)) != len(paths):
            messagebox.showinfo(APP_NAME, "A photo is in more than one section. Renaming the original file cannot do that.\n\n"
                                "Choose 'Convert to JPG' or 'Copy with new names' instead, or remove the extra copies.")
            return
        if mode == "rename":
            if not messagebox.askyesno(APP_NAME, f"{len(jobs)} original file(s) will be RENAMED where they are.\n"
                                       "Nothing is copied. Continue?"):
                return
        elif o.delete_heic:
            n = len({j.item.path for j in jobs if j.item.is_heic and not j.item.from_zip})
            if n and not messagebox.askyesno(
                    APP_NAME, f"{n} original HEIC file(s) will be {'PERMANENTLY DELETED' if o.permanent_delete else 'sent to the Recycle Bin'} "
                    "after each JPG is verified.\n\nContinue?"):
                return
        self._save_settings()
        self.busy, self.cancel = True, False
        self.out_dirs = []
        self.go.configure(state="disabled")
        self.stop.configure(state="normal")
        self.openbtn.configure(state="disabled")
        self.prog.configure(maximum=len(jobs), value=0)
        self.log(f"--- {MODES[mode]}: {len(jobs)} photo(s) ---")

        def work():
            res = core.run_jobs(jobs, o, log=lambda s: self.q.put(("log", s)),
                                progress=lambda i, n: self.q.put(("prog", i)), cancelled=lambda: self.cancel)
            self.q.put(("done", jobs, res))
        threading.Thread(target=work, daemon=True).start()

    def _stop(self):
        self.cancel = True

    def _finish(self, jobs: list[core.Job], res: list[core.Result]):
        ok = [r for r in res if r.ok]
        bad = [r for r in res if not r.ok]
        dele = [r for r in res if r.deleted]
        self.busy = False
        self.go.configure(state="normal")
        self.stop.configure(state="disabled")
        dirs: list[Path] = []
        for r in ok:
            if r.out and r.out.parent not in dirs:
                dirs.append(r.out.parent)
        self.out_dirs = dirs
        self.openbtn.configure(state="normal" if dirs else "disabled")
        verb = {"rename": "renamed", "convert": "converted and verified", "copy": "copied and checked"}[self.v["mode"].get()]
        msg = f"Done. {len(ok)} {verb}, {len(bad)} failed" + (f", {len(dele)} original(s) deleted." if dele else ".")
        self.log(msg)
        if bad:
            self.log("Failed photos were NOT touched: " + ", ".join(r.src.name for r in bad))
        renamed = {r.src: r.out for r in ok if r.out and r.out != r.src} if self.v["mode"].get() == "rename" else {}
        for s in self.sections:                          # renamed files keep their tile, pointing at the new name
            for t in s.tiles:
                if t.item.path in renamed:
                    t.item.path = renamed[t.item.path]
                    self._want_thumb(t.item.path)
        okids = {id(j.item) for j, r in zip(jobs, res) if r.ok} if self.v["mode"].get() != "rename" else set()
        gone_ids = {id(j.item) for j, r in zip(jobs, res) if r.ok and r.deleted}      # original no longer exists
        order = self.flat()
        self.selected = {t for t in self.selected if t in order}
        if self.cursor not in order:
            self.cursor = self.anchor = None
        self.auto_pending = False
        self.layout()
        tail = "\n\nSome photos failed - see the log. Originals were kept." if bad else ""
        n_ok = len(okids) or len(renamed) or len(ok)
        if n_ok and messagebox.askyesno(
                APP_NAME, msg + tail + f"\n\nClear the {len(okids) or n_ok} finished photo(s) from the board?\n\n"
                "Yes: clear them (your sections stay, ready for the next batch).\n"
                "No: keep everything here so you can make changes and run it again.", default="no"):
            for s in self.sections:
                s.tiles = [t for t in s.tiles if id(t.item) not in okids and id(t.item) not in gone_ids]
            if renamed:
                newp = set(renamed.values())
                for s in self.sections:
                    s.tiles = [t for t in s.tiles if t.item.path not in newp]
            self.selected = {t for t in self.selected if t in self.flat()}
            if self.cursor not in self.flat():
                self.cursor = self.anchor = None
            self.layout()
        else:
            if not n_ok:
                messagebox.showinfo(APP_NAME, msg + tail)
            else:
                self.log("Board kept as it was. Use Clear all or Remove when you want to empty it.")
            if gone_ids:
                for s in self.sections:                  # originals deleted from disk: those tiles can no longer be shown
                    s.tiles = [t for t in s.tiles if id(t.item) not in gone_ids]
                self.layout()

    def open_out(self):
        dirs = [d for d in self.out_dirs if d.exists()]
        if not dirs:
            return
        if len(dirs) > 3:       # many folders: open the folder that contains them all
            try:
                common = Path(os.path.commonpath([str(d) for d in dirs]))
                dirs = [common] if common.exists() else dirs[:3]
            except ValueError:
                dirs = dirs[:3]
        for d in dirs:
            os.startfile(d)

    # ---- background polling (worker results + right-click hand-offs)
    def _poll(self):
        relayout = False
        try:
            while True:
                kind, *rest = self.q.get_nowait()
                if kind == "log":
                    self.log(rest[0])
                elif kind == "prog":
                    self.prog.configure(value=rest[0])
                elif kind == "thumb":
                    relayout = True
                    if self.prev_tile and self.prev_tile.item.path in self.thumbs:
                        self._render_preview()
                elif kind == "big":
                    if self.prev_tile and self.prev_tile.item.path == rest[0]:
                        self._render_preview()
                elif kind == "done":
                    self._finish(rest[0], rest[1])
                elif kind == "update":
                    self._show_update(rest[0], rest[1])
        except queue.Empty:
            pass
        if relayout:
            self.schedule_layout()
        try:
            while True:
                paths, auto = self.inbox.get_nowait()
                added = self.add_paths(paths)
                self.root.deiconify()
                self.root.lift()
                self.root.focus_force()
                if added and auto:          # nothing added (e.g. cancelled): never start converting
                    self.auto_pending = True
        except queue.Empty:
            pass
        if self.auto_pending and not self.busy and time.monotonic() - self.last_arrival > 1.5:
            self.auto_pending = False       # wait for other selected files to arrive first
            self.start()
        self.root.after(200, self._poll)

    # ---- updates, feedback, guide, about
    def check_updates(self, manual: bool = False):
        def work():
            info = read_latest()
            self.q.put(("update", info, manual))
        threading.Thread(target=work, daemon=True).start()

    def _show_update(self, info: dict | None, manual: bool):
        if info is None:
            if manual:
                messagebox.showinfo(APP_NAME, "The app could not check for updates. Check your internet connection and try again.")
            return
        new = str(info.get("version", "0"))
        if ver_tuple(new) > ver_tuple(VERSION):
            self.update_info = info
            notes = str(info.get("notes", "")).strip()
            self.banner.configure(text=f"A new version ({new}) is ready.  Click here to download it." + (f"   {notes}" if notes else ""))
            self.banner.pack(fill="x", after=self._gold)
            if manual:
                self.do_update()
        else:
            self.banner.pack_forget()
            if manual:
                messagebox.showinfo(APP_NAME, f"You have the latest version ({VERSION}).")

    def do_update(self):
        webbrowser.open(RELEASES_URL)
        messagebox.showinfo(APP_NAME, "Your web browser opens the download page.\n\nDownload the new Setup file and run it. "
                            "It replaces the old version. Your settings stay the same.")

    def watch_video(self):
        """Play the video that the installer put next to the app. Fall back to the online copy if it is missing."""
        name = "Dryspace_Photo_Converter_User_Guide.mp4"
        here = Path(sys.executable).parent if getattr(sys, "frozen", False) else Path(__file__).parent / "media"
        mp4 = here / name
        if mp4.exists():
            try:
                os.startfile(mp4)
                return
            except OSError:
                pass
        webbrowser.open(VIDEO_URL)

    def about(self):
        messagebox.showinfo(APP_NAME, f"{APP_NAME}\nVersion {VERSION}\n\nMade by Dryspace Solutions. Free to use and share.\n"
                            "Provided as it is, with no warranty. All work stays on your computer.\n"
                            "The app asks GitHub once at start whether a new version exists.\n\n"
                            f"Source code and licences: github.com/{REPO}")

    def feedback_dialog(self):
        win = tk.Toplevel(self.root)
        win.title("Send feedback")
        win.transient(self.root)
        win.configure(bg="white")
        win.geometry("520x470")
        pad = {"padx": 14, "anchor": "w"}
        tk.Label(win, text="Send feedback", bg="white", fg=NAVY, font=("Segoe UI", 14, "bold")).pack(pady=(12, 2), **pad)
        tk.Label(win, text="Tell us what is wrong, or what you want. Pressing Send opens an email to Jamie at Dryspace Solutions.", bg="white",
                 fg="#555", wraplength=480, justify="left").pack(**pad)
        tk.Label(win, text="Warning: Do not write names, addresses or other private details.", bg="#FFF0C2", fg=NAVY,
                 font=("Segoe UI", 9, "bold")).pack(pady=(6, 6), **pad)
        kind = tk.StringVar(value="Problem")
        row = tk.Frame(win, bg="white")
        row.pack(fill="x", padx=14)
        tk.Label(row, text="Type:", bg="white").pack(side="left")
        for k in ("Problem", "Idea", "Question"):
            ttk.Radiobutton(row, text=k, value=k, variable=kind).pack(side="left", padx=8)
        tk.Label(win, text="Your note:", bg="white").pack(pady=(8, 0), **pad)
        box = tk.Text(win, height=9, width=60, wrap="word", font=("Segoe UI", 10))
        box.pack(padx=14, pady=(2, 6), fill="both", expand=True)
        who = tk.StringVar(value="")
        row2 = tk.Frame(win, bg="white")
        row2.pack(fill="x", padx=14)
        tk.Label(row2, text="Your name (optional):", bg="white").pack(side="left")
        ttk.Entry(row2, textvariable=who, width=22).pack(side="left", padx=6)
        status = tk.Label(win, text="", bg="white", fg="#B00020", wraplength=480, justify="left")
        status.pack(padx=14, pady=(6, 0), anchor="w")

        def send():
            text = box.get("1.0", "end").strip()
            if not text:
                status.configure(text="Write a note first.")
                return
            ok, msg = self.save_feedback(kind.get(), who.get().strip() or "not given", text)
            if ok:
                messagebox.showinfo(APP_NAME, msg, parent=win)
                win.destroy()
            else:
                self.root.clipboard_clear()
                self.root.clipboard_append(f"[{kind.get()}] {text}")
                status.configure(text=msg + f"\nYour note is copied. Paste it in an email to {FEEDBACK_EMAIL}.")
        btns = tk.Frame(win, bg="white")
        btns.pack(fill="x", padx=14, pady=10)
        ttk.Button(btns, text="Send", command=send).pack(side="right")
        ttk.Button(btns, text="Cancel", command=win.destroy).pack(side="right", padx=6)
        box.focus_set()

    def save_feedback(self, kind: str, who: str, text: str) -> tuple[bool, str]:
        import urllib.parse
        import platform
        body = (f"{text}\n\n---\nFrom: {who}\nApp: {APP_NAME} {VERSION}\nWindows: {platform.version()}\n")
        q = urllib.parse.urlencode({"subject": f"{APP_NAME} feedback: {kind}", "body": body}, quote_via=urllib.parse.quote)
        try:
            os.startfile(f"mailto:{FEEDBACK_EMAIL}?{q[:1800]}")
            return True, "Your email program opens with the note ready. Press Send in your email program to send it."
        except OSError:
            return False, "The app could not open your email program."

    def show_guide(self):
        old = getattr(self, "_guide", None)
        if old is not None and old.winfo_exists():
            old.lift()
            return
        win = self._guide = tk.Toplevel(self.root)
        win.title(f"{APP_NAME} - how to use")
        win.configure(bg="white")
        DW = 940
        n = len(GUIDE_STEPS)
        slides: list[Image.Image | None] = []
        for i in range(n):
            try:
                im = Image.open(RES / "guide" / f"step_{i + 1}.png").convert("RGB")
                slides.append(im.resize((DW, int(im.height * DW / im.width)), Image.LANCZOS))
            except (OSError, ValueError):
                slides.append(None)
        DH = next((s.height for s in slides if s), 600)
        win.geometry(f"{DW + 40}x{DH + 250}")
        panel = tk.Label(win, bg="#222")
        panel.pack(padx=20, pady=(16, 8))
        step_lbl = tk.Label(win, bg="white", fg=GOLD, font=("Segoe UI", 10, "bold"))
        step_lbl.pack(anchor="w", padx=22)
        title = tk.Label(win, bg="white", fg=NAVY, font=("Segoe UI", 16, "bold"))
        title.pack(anchor="w", padx=22)
        text = tk.Label(win, bg="white", fg="#222", font=("Segoe UI", 13), justify="left", wraplength=DW - 20)
        text.pack(anchor="w", padx=22, pady=(2, 4))
        tk.Label(win, text=GUIDE_WARNING, bg="#FFF0C2", fg=NAVY, font=("Segoe UI", 10, "bold"),
                 wraplength=DW - 20, justify="left").pack(anchor="w", padx=22, pady=(2, 6))
        st = {"i": 0, "play": True, "job": None, "photo": None, "fade": None}
        voice = tk.BooleanVar(value=winsound is not None)

        def voice_file(i: int) -> Path:
            return RES / "guide" / f"voice_{i + 1}.wav"

        def voice_secs(i: int) -> float:
            try:
                with wave.open(str(voice_file(i))) as w:
                    return w.getnframes() / w.getframerate()
            except (OSError, wave.Error):
                return 0.0

        def speak():
            if winsound is None:
                return
            winsound.PlaySound(None, winsound.SND_PURGE)
            if voice.get() and voice_file(st["i"]).exists():
                winsound.PlaySound(str(voice_file(st["i"])), winsound.SND_FILENAME | winsound.SND_ASYNC)

        def silence():
            if winsound is not None:
                winsound.PlaySound(None, winsound.SND_PURGE)

        def blank() -> Image.Image:
            return Image.new("RGB", (DW, DH), (34, 34, 34))

        def put(im: Image.Image):
            st["photo"] = ImageTk.PhotoImage(im)
            panel.configure(image=st["photo"])

        def go(i: int, animate: bool = True):
            prev = slides[st["i"]] or blank()
            st["i"] = i % n
            cur = slides[st["i"]] or blank()
            step_lbl.configure(text=f"Step {st['i'] + 1} of {n}")
            title.configure(text=GUIDE_STEPS[st["i"]][0])
            text.configure(text=GUIDE_STEPS[st["i"]][1])
            if st["fade"]:
                win.after_cancel(st["fade"])
            if animate and prev is not cur:
                def frame(k=1):
                    put(Image.blend(prev.resize(cur.size), cur, k / 6))
                    st["fade"] = win.after(40, lambda: frame(k + 1)) if k < 6 else None
                frame()
            else:
                put(cur)
            speak()
            schedule()

        def schedule():
            if st["job"]:
                win.after_cancel(st["job"])
                st["job"] = None
            if st["play"] and win.winfo_exists():
                wait = int(voice_secs(st["i"]) * 1000 + 1500) if voice.get() else 7000
                st["job"] = win.after(max(wait, 4000), lambda: go(st["i"] + 1))

        def toggle():
            st["play"] = not st["play"]
            playbtn.configure(text="Pause" if st["play"] else "Play")
            if not st["play"]:
                silence()
            else:
                speak()
            schedule()

        def voice_toggled():
            speak()
            schedule()

        def manual(d):
            go(st["i"] + d)
        bar = tk.Frame(win, bg="white")
        bar.pack(pady=(0, 10))
        ttk.Button(bar, text="< Back", command=lambda: manual(-1)).pack(side="left", padx=4)
        playbtn = ttk.Button(bar, text="Pause", command=toggle)
        playbtn.pack(side="left", padx=4)
        ttk.Button(bar, text="Next >", command=lambda: manual(1)).pack(side="left", padx=4)
        if winsound is not None:
            ttk.Checkbutton(bar, text="Voice", variable=voice, command=voice_toggled).pack(side="left", padx=(14, 0))
        ttk.Button(bar, text="Close", command=win.destroy).pack(side="left", padx=14)
        win.bind("<Destroy>", lambda e: silence() if e.widget is win else None)
        win.bind("<Left>", lambda e: manual(-1))
        win.bind("<Right>", lambda e: manual(1))
        win.bind("<space>", lambda e: toggle())
        win.bind("<Escape>", lambda e: win.destroy())
        win.focus_force()
        go(0, animate=False)

    def _close(self):
        if self.busy and not messagebox.askyesno(APP_NAME, "A job is running. Stop and close?"):
            return
        self.cancel = True
        self._save_settings()
        self.autosave()
        if not self.flat() and self.tmp == WORK:
            shutil.rmtree(self.tmp, ignore_errors=True)     # nothing to restore, so clear the extracted pages
        elif self.tmp != WORK:
            shutil.rmtree(self.tmp, ignore_errors=True)
        self.root.destroy()


def main(argv: list[str]) -> int:
    auto = "--auto" in argv
    paths = [a for a in argv if not a.startswith("--")]
    inbox: queue.Queue = queue.Queue()
    srv = start_server(inbox)
    if srv is None:                    # a window is already open (or opening): hand over
        for _ in range(15):            # Explorer starts one process per selected file
            if send_to_running(paths, auto):
                return 0
            time.sleep(0.3)
        return 1
    try:
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:  # noqa: BLE001
        pass
    root = TkinterDnD.Tk()
    app = App(root, inbox)
    if paths:
        inbox.put((paths, auto))
    root.mainloop()
    return 0 if app else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
