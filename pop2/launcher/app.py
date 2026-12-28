"""Native launcher controller. Only the Tk thread owns windows and images."""

import gc
import json
from math import ceil
from pathlib import Path
from queue import Empty, Queue
import sys
from threading import Thread
from time import perf_counter
import tkinter as tk
from tkinter import filedialog, messagebox
import webbrowser

from PIL import ImageTk

from pop2 import tk_pointer
from pop2.app_window import create_root
from pop2.asset_import import AssetImport, overall
from pop2.import_advice import REPOSITORY_URL, preflight, problem
from pop2.preferences import load_preferences, remember
from pop2.setup_game import IMAGE_TYPES, import_files, open_file

from . import panels, transfer
from .bed import Bed
from .desktop import MENU_BAR, Desktop
from .display import work_area
from .harbour import NEAREST, TIDE
from .sounds import Sounds


def allow_maximize(root, enabled):
    """Change just the maximize button, without replacing the Windows frame."""
    import ctypes
    from ctypes import wintypes

    user = ctypes.WinDLL("user32")
    user.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
    user.SetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.LONG]
    hwnd = int(root.wm_frame(), 16)
    style = user.GetWindowLongW(hwnd, -16)  # GWL_STYLE
    maximize = 0x10000  # WS_MAXIMIZEBOX
    user.SetWindowLongW(hwnd, -16, style | maximize if enabled else style & ~maximize)


def system_theme():
    if sys.platform == "win32":
        import winreg

        try:
            path = r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path) as key:
                return (
                    "day"
                    if winreg.QueryValueEx(key, "AppsUseLightTheme")[0]
                    else "night"
                )
        except OSError:
            pass
    return "night"


def build_label(project):
    try:
        version = json.loads((project / "BUILD-INFO.json").read_text(encoding="utf-8"))[
            "version"
        ]
    except (OSError, ValueError, TypeError, KeyError):
        return "Development build"
    return "Launcher preview" if version == "launcher-preview" else f"Version {version}"


def check_and_import(image, project, task, messages):
    """Keep disk reads off the Tk thread, including the image and space checks."""
    issue = preflight(image, project)
    if issue:
        messages.put(("rejected", issue))
    elif task.cancelled.is_set():
        messages.put(("cancelled", ""))
    else:
        import_files(str(image), project, task, messages)


def run_sessions(project, missing, play):
    """The persistent entry point alone returns to the harbour on a normal exit."""
    root = None
    preferred = None
    while True:
        launcher = Launcher(
            project, missing, root=root, returning=root is not None, preferred=preferred
        )
        root = launcher.run()
        if root is None:
            return
        preferred = launcher.desk.preferred
        del launcher
        # Both views own the same root in turn. Only quitting from the
        # harbour closes the native window.
        play(root)
        gc.collect()  # Release the old scene's Tk images on the UI thread.
        missing = ()


class Launcher:
    def __init__(
        self, project, missing=(), *, root=None, returning=False, preferred=None
    ):
        self.project = Path(project)
        self.installed = not missing
        self.update = bool(missing and (self.project / "assets/Prince.rsrc").is_file())
        preferences = load_preferences()
        theme = preferences.launcher_theme
        if theme not in ("day", "night"):
            theme = system_theme()
            remember(launcher_theme=theme)
        offered = Path(preferences.game_image)
        self.last_used = offered if offered.is_file() else None
        self.offered = self.last_used
        self.sound = Sounds(self.project, preferences)
        self.bed = Bed(self.sound, preferences, returning)
        self.volume_offset = 0
        self.resume_volume = self.bed.level or preferences.launcher_music_resume_percent
        self.volume_timer = None
        self.desk = Desktop(theme == "night", build_label(self.project))
        self.desk.icon_positions = preferences.launcher_icon_positions
        self.page = "home" if self.installed else "setup"
        self.history = []
        self.task = None
        self.import_choices = {}
        self.closing = False
        self.completed = False
        self.play = False
        self.timer = None
        self.stopped = False
        self.press = self.drag = None
        self.pointer = self.sky_press = None
        self.left_scene = False
        self.keys = set()
        self.status = ""
        self.root = root if root is not None else create_root()
        self.root.title("Prince of Persia 2")
        self.root.configure(bg="black")
        self.canvas = tk.Canvas(self.root, bg="black", highlightthickness=0)
        self.canvas.pack()
        self.item = self.canvas.create_image(0, 0, anchor="nw")
        self.bitmap = None
        self.canvas.bind("<Expose>", self.expose)
        self.area = None
        self.next_display_check = 0.5
        self.fit_display()
        self.canvas.bind("<Button-1>", self.down)
        self.canvas.bind("<Double-Button-1>", self.double)
        self.canvas.bind("<ButtonRelease-1>", self.up)
        self.canvas.bind("<Motion>", self.move)
        self.canvas.bind("<B1-Motion>", self.move)
        self.canvas.bind("<Leave>", self.leave)
        self.bindings = {
            "<KeyPress>": self.root.bind("<KeyPress>", self.key),
            "<KeyRelease>": self.root.bind(
                "<KeyRelease>", lambda e: self.keys.discard(e.keysym)
            ),
            "<FocusOut>": self.root.bind("<FocusOut>", self.focus_out),
        }
        if sys.platform == "win32":
            if self.root.winfo_ismapped():
                allow_maximize(self.root, False)
            else:
                self.bindings["<Map>"] = self.root.bind("<Map>", self.mapped, add="+")
        self.root.protocol("WM_DELETE_WINDOW", self.quit)
        self.close_command = self.root.protocol("WM_DELETE_WINDOW")
        if returning:
            self.sound.play("return")
        # On Windows with Python 3.12 monotonic() can advance in 15.6 ms
        # steps. Measure the actual drawing time against our 20 ms clock.
        self.origin = perf_counter()
        if returning:
            self.desk.preferred = preferred
            self.desk.animate("return", 0)
        self.repaint()

    def mapped(self, event):
        if event.widget is self.root:
            allow_maximize(self.root, False)

    def fit_display(self):
        area = work_area(self.root)
        if area == self.area:
            return
        origin = None if self.area is None else (self.root.winfo_x(), self.root.winfo_y())
        size, geometry = area.fit(origin=origin)
        if self.area is None or size != self.size:
            from pop2.window_controls import nearest_axes

            self.close_bitmap()
            # Changing wm resizable recreates the Windows frame. Keep the
            # same HWND and constrain just its size while the launcher owns it.
            self.size = size
            self.root.minsize(*size)
            self.root.maxsize(*size)
            self.canvas.configure(width=size[0], height=size[1])
            self.photo = ImageTk.PhotoImage("RGBA", size, master=self.root)
            self.canvas.itemconfigure(self.item, image=self.photo)
            self.columns, self.rows = nearest_axes((960, 600), size)
        self.root.geometry(geometry)
        self.area = area

    def expose(self, _event):
        if self.bitmap is not None:
            self.bitmap.redraw()

    def close_bitmap(self):
        if self.bitmap is not None:
            self.bitmap.close()
            self.bitmap = None

    def present(self, frame):
        # Even at native size, updating a displayed Tk photo costs more
        # than drawing the idle scene. Use the same opaque Windows bitmap
        # as at high DPI. Keep Tk for the initial unmapped frame.
        if (self.bitmap is None and sys.platform == "win32" and self.size[0] >= 960
                and self.canvas.winfo_ismapped()):
            from pop2.bitmap_presenter import CanvasBitmap

            self.bitmap = CanvasBitmap(self.canvas)
            self.canvas.itemconfigure(self.item, image="")
            self.photo = None
        if frame.size != self.size:
            if self.bitmap is not None:
                # The opaque RGB bitmap drops alpha. Do that once at
                # native resolution before nearest-neighbour scaling.
                frame = frame.convert("RGB")
            frame = frame.resize(self.size, NEAREST)
        if self.bitmap is not None:
            self.bitmap.present(frame, (0, 0))
        else:
            self.photo.paste(frame)

    def now(self):
        return perf_counter() - self.origin

    def switch(self, theme=None):
        orbit = self.desk.orbit
        if theme and (theme == "night") == orbit.night:
            return
        if orbit.switch(self.now()):
            target = "night" if orbit.night else "day"
            if self.task:
                # Don't wait on the disk for each click during an import.
                # Save the last accepted theme even when the import stops.
                self.import_choices["launcher_theme"] = target
            else:
                remember(launcher_theme=target)
            # The theme accent comes from the imported files. Don't try to
            # open it on every click during a first import, or read a file
            # midway through replacement. Already loaded clips remain safe.
            if (not self.task or target in self.sound.clips
                    or (self.installed and self.stage < transfer.DONE - 1)):
                self.sound.play(target)

    def show(self, page, *, back=False):
        if back:
            self.history.clear()
        elif self.page != page:
            self.history.append(self.page)
        self.page = page
        self.desk.reset()
        self.press = self.drag = None

    def back(self):
        if self.history:
            self.page = self.history.pop()
            self.desk.reset()
            if self.page == "progress" and self.completed:
                self.ready_at = self.now() + 1.3
        elif self.page == "progress" and self.completed:
            self.ready()
        else:
            self.action("shade")

    def choose(self):
        options = {"initialdir": str(self.offered.parent)} if self.offered else {}
        image = filedialog.askopenfilename(
            parent=self.root,
            title="Select your Macintosh Prince of Persia 2 game image",
            filetypes=(IMAGE_TYPES, ("All files", "*.*")),
            **options,
        )
        if image:
            self.start(Path(image))

    def fail(self, kind, ran=False):
        self.error = problem(kind)
        if self.image == self.offered and (kind == "unreadable" or not self.error.retry):
            self.offered = self.last_used if self.last_used != self.image else None
        self.log = ran and (self.project / "rendered/setup.log").is_file()
        self.show("error", back=True)
        self.history.append("files" if self.installed else "setup")
        if self.installed:
            self.history.insert(0, "home")

    def start(self, path):
        if self.task or not path:
            return
        self.image = Path(path)
        self.show("progress", back=True)
        self.stages = {"image": (0, 1)}
        self.stage = self.percent = 0
        self.expanded = True
        self.stopping = self.completed = False
        self.started = self.now()
        self.status = ""
        self.messages = Queue()
        self.task = AssetImport(self.project, background_checks=True)
        # Do not let the worker hold Tk images or the root.
        Thread(
            target=check_and_import,
            args=(self.image, self.project, self.task, self.messages),
            daemon=True,
        ).start()

    def stop(self):
        # Installation replaces the staged files as one final operation.
        # Once it starts, wait for the real outcome before closing the root.
        if self.task and not self.stopping and self.stage < transfer.DONE - 1:
            self.stopping = True
            self.task.cancel()

    def poll(self):
        while self.task:
            try:
                kind, value = self.messages.get_nowait()
            except Empty:
                break
            if kind == "progress":
                self.status = value
            elif kind == "step":
                key, done, total = value
                self.stages[key] = (done, total)
                rows = transfer.states(self.stages)
                if "active" in rows:
                    self.stage = rows.index("active")
                self.percent = max(self.percent, min(99, int(overall(self.stages))))
            else:
                self.task = None
                if kind == "cancelled" or (kind == "rejected" and self.stopping):
                    # A checked image can be reused this session. Only a
                    # completed import may change the saved preference.
                    if kind == "cancelled" and not self.installed:
                        self.offered = self.image
                    self.show("home" if self.installed else "setup", back=True)
                elif kind == "rejected":
                    self.fail(value)
                elif kind == "error":
                    self.status = value[1]
                    if value[0] == "restore":
                        self.installed = False
                    self.fail(value[0], ran=value[0] != "busy")
                elif kind == "complete":
                    # The worker validates the files before releasing the backup.
                    self.completed = self.installed = True
                    self.update = False
                    self.stage, self.percent = transfer.DONE, 100
                    self.last_used = self.offered = self.image.resolve()
                    self.import_choices["game_image"] = str(self.offered)
                    for key in self.sound.MUSIC:
                        self.sound.clips.pop(key, None)
                    self.sound.play("ready")
                    self.ready_at = self.now() + 1.3
                    self.desk.reset()
                    self.drag = self.press = None
                if self.import_choices:
                    remember(**self.import_choices)
                    self.import_choices.clear()
                self.stopping = False
                if self.closing:
                    self.quit()

    def ready(self):
        self.desk.animate("ready", self.now())

    def open_path(self, action):
        if action == "log":
            path = self.project / "rendered/setup.log"
        elif action == "shots":
            from pop2.screenshots import ScreenshotSettings

            path = ScreenshotSettings.load().folder
        else:
            from pop2.save_game import SAVE_DIRECTORY

            path = SAVE_DIRECTORY
        try:
            if action != "log":
                path.mkdir(exist_ok=True, parents=True)
            open_file(path)
        except OSError as error:
            messagebox.showerror(
                "Could not open the location", str(error), parent=self.root
            )

    def action(self, action):
        d = self.desk
        if not action or d.motion or self.stopped or d.scene.active:
            return
        d.focus = d.lit = None
        if action in panels.MENUS:
            d.menu = None if action == d.menu else action
            self.sound.play("tap")
            return
        d.menu = None
        if action == "scenery":
            self.toggle_scene()
            return
        if action in ("dismiss", "title"):
            return
        if self.task and action in ("play", "choose", "files", "use", "retry"):
            return
        if action in ("theme", "day", "night", "system"):
            self.switch(
                system_theme()
                if action == "system"
                else None
                if action == "theme"
                else action
            )
            return
        if action == "volume":
            return
        if action == "mute":
            if not self.bed.available:
                return
            # Include any keyboard changes still waiting for the save timer.
            if self.bed.level:
                self.resume_volume = self.bed.level
            self.change_volume(0 if self.bed.level else self.resume_volume)
            self.save_volume()
            return
        if action == "sounds":
            self.sound.enabled = not self.sound.enabled
            remember(launcher_sounds=self.sound.enabled)
            if self.sound.enabled:
                self.sound.play("open")
            elif self.sound.voice:
                self.sound.voice.stop()
            return
        if action == "minimize" and d.folded:
            action = "shade"
        if action in ("shade", "minimize", "restore"):
            self.sound.play("open" if action == "restore" or d.folded else "close")
            d.animate(action, self.now())
            return
        if action == "play" and self.installed and not self.task:
            if self.sound.voice:
                self.sound.voice.stop()
            self.sound.play("tap")
            self.bed.fade()
            self.entry_started = False
            d.animate("play", self.now())
            return
        self.sound.play("close" if action == "close" else "tap")
        if action == "close":
            self.back()
        elif action == "quit":
            self.quit()
        elif action in ("settings", "files", "about", "keys", "help"):
            self.show(action)
        elif action in ("shots", "saves", "log"):
            self.open_path(action)
        elif action == "github":
            try:
                opened = webbrowser.open(REPOSITORY_URL, new=2)
            except (OSError, webbrowser.Error):
                opened = False
            if not opened:
                messagebox.showinfo(
                    "GitHub", f"Visit {REPOSITORY_URL}", parent=self.root
                )
        elif action == "choose":
            self.choose()
        elif action == "retry":
            self.start(self.image)
        elif action == "use":
            self.start(self.offered)
        elif action == "disclose":
            self.expanded = not self.expanded
        elif action == "stop":
            self.stop()
        elif action == "ready":
            self.ready()

    def coords(self, event):
        # Match the exact columns and rows sampled by Pillow at fractional
        # scales. A captured drag can also continue outside the canvas.
        if 0 <= event.x < self.size[0] and 0 <= event.y < self.size[1]:
            return int(self.columns[event.x]) // 2, int(self.rows[event.y]) // 2
        return event.x * 480 // self.size[0], event.y * 300 // self.size[1]

    def save_volume(self):
        if self.volume_timer is None:
            return
        self.root.after_cancel(self.volume_timer)
        self.volume_timer = None
        # A drag to zero should remember the last settled slider position.
        if self.bed.level:
            self.resume_volume = self.bed.level
        remember(
            launcher_music_percent=self.bed.level,
            launcher_music_resume_percent=self.resume_volume,
        )

    def change_volume(self, value):
        value = max(0, min(100, value))
        if self.bed.level == value:
            return False
        if not value or not self.bed.level:
            self.desk.animate_mute(self.now())
        self.bed.level = value
        if self.volume_timer is not None:
            self.root.after_cancel(self.volume_timer)
        self.volume_timer = self.root.after(330, self.save_volume)
        return True

    def slide(self, x):
        box = self.desk.hits.get("volume")
        return box and self.change_volume(panels.music_level(box, x - self.volume_offset))

    def toggle_scene(self):
        self.press = self.drag = self.sky_press = None
        self.left_scene = self.desk.scene.active
        self.desk.toggle_scene(self.now())
        self.set_cursor("")
        self.sound.play("close" if self.desk.scene.active else "open")

    def sky_cursor(self):
        hit = self.pointer is not None and self.desk.sky_hit(*self.pointer)
        self.set_cursor("hand2" if hit else "")

    def release_sky(self, x, y):
        start, self.sky_press = self.sky_press, None
        if start is None:
            return
        target, (a, b) = start
        finish = self.desk.sky_hit(x, y)
        if target:
            # A disc can move out from under a stationary pointer. A
            # cancelled drag or a late theme click must never exit the scene.
            if finish or (x - a) ** 2 + (y - b) ** 2 <= 6**2:
                self.switch()
        elif not finish:
            self.toggle_scene()
        self.repaint()

    def down(self, event):
        d = self.desk
        self.left_scene = False
        x, y = self.pointer = self.coords(event)
        if d.scene.active:
            self.sky_press = d.sky_hit(x, y), self.pointer
            self.sky_cursor()
            return
        if d.scene.moving(self.now()):
            return
        self.press = d.hit(x, y)
        d.selected = self.press == "restore"
        d.focus = None
        if self.press == "volume":
            center = panels.music_x(d.hits["volume"], self.bed.level)
            delta = x - center
            self.volume_offset = delta if abs(delta) <= panels.KNOB else 0
            d.lit = "volume"
            self.slide(x)
        elif self.press in ("title", "restore"):
            box = d.box if self.press == "title" else d.hits["restore"]
            self.drag = (x, y, *box[:2])
        elif self.press in panels.MENUS:
            self.action(self.press)
        elif self.press != "dismiss":
            d.lit = self.press
        self.repaint()

    def double(self, event):
        if self.desk.scene.active:
            return self.down(event)
        # A double click to leave the scenery must not also press Play.
        if self.left_scene or self.desk.scene.moving(self.now()):
            return
        hit = self.desk.hit(*self.coords(event))
        if hit == "title":
            self.press = self.drag = None
            self.action("shade")
            self.repaint()
        else:
            self.down(event)

    def drag_to(self, x, y):
        a, b, left, top = self.drag
        if self.desk.target or max(abs(x - a), abs(y - b)) >= 2:
            self.desk.target = (left + x - a, top + y - b)

    def cancel_drag(self):
        self.press = self.drag = self.desk.target = None
        self.desk.selected = False
        self.set_cursor("")
        self.repaint()

    def focus_out(self, event):
        self.sky_press = None
        self.keys.clear()
        if self.drag and not self.stopped:
            self.cancel_drag()

    def leave(self, event):
        self.pointer = None
        if self.desk.scene.active:
            self.set_cursor("")
        if self.desk.scene.hover(False, self.now()):
            self.repaint()

    def move(self, event):
        d = self.desk
        x, y = self.pointer = self.coords(event)
        if d.scene.active:
            self.sky_cursor()
            return
        if d.scene.moving(self.now()):
            return
        if self.press == "volume":
            self.set_cursor("hand2")
            if self.slide(x):
                self.repaint()
            return
        hit = d.hit(x, y)
        hover_changed = d.scene.hover(not self.drag and hit == "scenery", self.now())
        before = (d.menu, d.lit, d.target, d.focus)
        if self.drag:
            self.drag_to(x, y)
        elif d.menu:
            d.focus = None
            if hit in panels.MENUS:
                d.menu = hit
            d.lit = hit
        elif self.press:
            d.lit = hit if hit == self.press else None
        cursor = (
            "fleur"
            if hit == "title" or d.target
            else "hand2"
            if hit and hit != "dismiss"
            else ""
        )
        self.set_cursor(cursor)
        if hover_changed or before != (d.menu, d.lit, d.target, d.focus):
            self.repaint()

    def set_cursor(self, cursor):
        # Inherit the window's cursor as in the game. Configuring the canvas
        # clears the Windows bitmap to black until the next animation tick.
        if str(self.root["cursor"]) != cursor:
            self.root.configure(cursor=cursor)
            tk_pointer.refresh_pointer(self.root)

    def up(self, event):
        d = self.desk
        x, y = self.pointer = self.coords(event)
        if d.scene.active:
            return self.release_sky(x, y)
        if d.scene.moving(self.now()):
            return
        hit = d.hit(x, y)
        press, self.press = self.press, None
        d.lit = None
        d.selected = False
        if press == "volume":
            self.slide(self.coords(event)[0])
            self.save_volume()
            d.focus = "volume"
        elif self.drag:
            # A quick drop can arrive without a final motion event.
            self.drag_to(x, y)
            if press == "restore" and d.target:
                point = d.icon_target()
                if point != d.hits["restore"][:2]:
                    d.icon_positions = {**d.icon_positions, d.icon_name: list(point)}
                    remember(launcher_icon_positions=d.icon_positions)
            elif d.target:
                d.preferred = d.target
            elif press == "restore" and hit == press:
                self.action("restore")
            d.target = self.drag = None
        elif press in panels.MENUS:
            if d.menu and hit not in panels.MENUS:
                self.action(hit)
        elif press and press == hit:
            self.action(hit)
        self.repaint()
        if press == "restore":
            self.move(event)

    def keyboard_menu(self, name, last=False):
        self.action(name)
        self.repaint()  # The enabled rows depend on installation and import state.
        rows = self.desk.controls()
        if self.desk.menu and rows:
            self.desk.focus = rows[-1 if last else 0]

    def navigate(self, key, shift):
        d = self.desk
        d.lit = None
        if d.menu and key in ("Left", "Right"):
            index = MENU_BAR.index(d.menu) + (1 if key == "Right" else -1)
            self.keyboard_menu(MENU_BAR[index % len(MENU_BAR)])
        elif d.focus in MENU_BAR and key in ("Down", "Up"):
            self.keyboard_menu(d.focus, last=key == "Up")
        else:
            items = d.controls()
            if not items:
                return
            backwards = key in ("Up", "Left", "ISO_Left_Tab") or (key == "Tab" and shift)
            index = items.index(d.focus) if d.focus in items else (0 if backwards else -1)
            d.focus = items[(index + (-1 if backwards else 1)) % len(items)]

    def key(self, event):
        from pop2.window_controls import alt_pressed

        key = event.keysym
        if event.state & 0x4 or alt_pressed(event):
            return
        if self.press == "volume":
            return "break"
        d = self.desk
        if key == "F11" or d.scene.active or d.scene.moving(self.now()):
            if key in self.keys or d.motion or self.drag:
                return "break"
            self.keys.add(key)
            if key == "F11" or (key == "Escape" and d.scene.active):
                self.toggle_scene()
                self.repaint()
            elif key in ("t", "T"):
                self.switch()
                self.repaint()
            return "break"
        if (
            self.desk.focus == "volume"
            and "volume" in self.desk.hits
            and not self.desk.menu
            and not self.desk.motion
        ):
            step = 5 if event.state & 1 else 1
            level = self.bed.level
            targets = {
                "Home": 0,
                "End": 100,
                "Prior": level + 10,
                "Next": level - 10,
                "Left": level - step,
                "Right": level + step,
                "Down": level - step,
                "Up": level + step,
            }
            if key in targets:
                if self.change_volume(targets[key]):
                    self.repaint()
                return "break"
        navigation = key in ("Tab", "ISO_Left_Tab", "Down", "Up", "Left", "Right")
        if not navigation and key not in (
            "Return",
            "KP_Enter",
            "space",
            "Escape",
            "t",
            "T",
        ):
            return
        held = key in self.keys
        self.keys.add(key)
        if self.drag:
            if key == "Escape":
                self.cancel_drag()
            return "break"
        if d.motion or (held and not navigation):
            return "break"
        previous = self.page
        if navigation:
            self.navigate(key, event.state & 1)
        elif key in ("Return", "KP_Enter", "space"):
            target = d.focus if d.focus in d.controls() else d.default
            if target in MENU_BAR:
                self.keyboard_menu(target)
            else:
                self.action(target)
                if target in (
                    "day", "night", "system", "sounds", "disclose",
                    "theme", "github", "volume", "mute",
                ):
                    d.focus = target
        elif key == "Escape":
            if d.menu:
                d.focus = d.menu
                d.menu = d.lit = None
            elif d.minimized:
                self.action("restore")
            elif d.folded:
                self.action("shade")
            elif self.page == "progress" and self.task:
                self.stop()
            else:
                self.action("close")
        else:
            self.switch()
        if self.page == "home" and previous in ("files", "settings"):
            d.focus = previous
        self.repaint()
        return "break"  # Keep Tk's own Tab traversal out of the canvas.

    def frame(self, now):
        options = dict(
            installed=self.installed,
            sounds=self.sound.enabled,
            music=self.bed.level if self.bed.available else None,
            busy=self.task is not None or "progress" in self.history,
        )
        if self.page == "setup":
            options.update(
                image=self.offered, update=self.update, selected=self.offered != self.last_used
            )
        elif self.page == "error":
            options.update(error=self.error, log=self.log)
        elif self.page == "progress":
            options.update(
                expanded=self.expanded,
                stage=self.stage,
                rows=transfer.states(self.stages),
                pct=self.percent,
                stopping=self.stopping,
                tick=int((now - self.started) / TIDE) % transfer.CYCLE,
            )
        frame = self.desk.render(now, self.page, **options)
        if self.desk.scene.active:
            # The disc also travels under a stationary pointer.
            self.sky_cursor()
        return frame

    def repaint(self):
        if self.stopped:
            return
        if self.timer:
            self.root.after_cancel(self.timer)
            self.timer = None
        if self.task:
            self.poll()
            if self.stopped:
                return
        now = self.now()
        d = self.desk
        if d.motion == "play":
            elapsed = now - d.started
            if elapsed >= 0.23 and not self.entry_started:
                self.sound.play("enter")
                self.entry_started = True
        finished = d.finish(now)
        if finished == "play":
            self.close_bitmap()
            self.canvas.delete(self.item)
            self.root.update_idletasks()
            self.play = True
            self.quit()
            return
        if finished == "ready":
            self.show("home", back=True)
        if (
            self.page == "progress"
            and self.completed
            and now >= self.ready_at
            and not d.motion
            and not self.drag
            and not d.minimized
            and not d.folded
            and not d.menu
            and not d.scene.active
            and not d.scene.moving(now)
        ):
            d.reset()
            self.ready()
        minimized = self.root.state() == "iconic"
        self.bed.follow(d.orbit, now)
        self.bed.paint(minimized)
        if not minimized:
            if now >= self.next_display_check:
                self.next_display_check = now + 0.5
                self.fit_display()
            self.present(self.frame(now))
        deadline = d.next_frame(now)
        delay = max(1, ceil((deadline - self.now()) * 1000))
        if self.bed.fading(minimized):
            delay = min(delay, 16)
        self.timer = self.root.after(delay, self.repaint)

    def quit(self):
        if self.stopped:
            return
        if self.task:
            self.closing = True
            self.stop()
            return
        self.save_volume()
        self.stopped = True
        if self.timer:
            self.root.after_cancel(self.timer)
            self.timer = None
        self.root.quit()

    def run(self):
        try:
            if not self.stopped:
                self.root.mainloop()
        finally:
            # AudioEngine uses this same mixer format. Keep the final notes
            # of the desert cue alive while the intro constructs its first frame.
            self.bed.stop()
            if not self.play:
                self.sound.close()
            self.desk.close()
            self.root.protocol("WM_DELETE_WINDOW", "")
            self.root.deletecommand(self.close_command)
            for event, command in self.bindings.items():
                self.root.unbind(event, command)
            self.close_bitmap()
            self.canvas.destroy()
            self.photo = None
            if not self.play:
                self.root.destroy()
            else:
                self.set_cursor("")
                self.root.maxsize(0, 0)
                self.root.minsize(1, 1)
                if sys.platform == "win32" and self.root.winfo_ismapped():
                    allow_maximize(self.root, True)
        # Hand the same black window to the intro, without a desktop flash.
        return self.root if self.play else None
