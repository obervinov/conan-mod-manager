"""Tkinter window. Network/steamcmd work runs in a worker thread, the UI polls a queue."""
import json
import queue
import re
import sys
import threading
import time
import tkinter as tk
import webbrowser
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk

from . import __version__, analyze, deps, i18n, launch, shortcut, steam, theme
from .core import Game
from .i18n import t
from .theme import PALETTE

ASSETS = Path(__file__).resolve().parent / "assets"  # bundled next to the package by ConanModManager.spec

def detect_game_dir():
    """Steam install of Conan Exiles via registry + libraryfolders.vdf (Windows only)."""
    if sys.platform != "win32":
        return None
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as k:
            steam_path = Path(winreg.QueryValueEx(k, "SteamPath")[0])
    except OSError:
        return None
    libs = [steam_path]
    vdf = steam_path / "steamapps" / "libraryfolders.vdf"
    if vdf.exists():
        libs += [Path(p.replace("\\\\", "\\")) for p in re.findall(r'"path"\s+"([^"]+)"', vdf.read_text(errors="replace"))]
    for lib in libs:
        cand = lib / "steamapps" / "common" / "Conan Exiles"
        if (cand / "ConanSandbox").is_dir():
            return cand
    return None


def fmt_time(ts):
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(ts)) if ts else ""


def game_running():
    """True if a Conan Exiles client or server process is up (Windows only)."""
    if sys.platform != "win32":
        return False
    import subprocess
    try:
        out = subprocess.run(["tasklist", "/FO", "CSV", "/NH"], capture_output=True, text=True, errors="replace",
                             creationflags=subprocess.CREATE_NO_WINDOW, timeout=10).stdout
    except (OSError, subprocess.SubprocessError):
        return False
    return any(line.lower().startswith('"conansandbox') for line in out.splitlines())


def work_area(win):
    """(x, y, w, h) of the screen minus the taskbar; Tk only knows the full screen size."""
    if sys.platform == "win32":
        try:
            import ctypes
            from ctypes import wintypes
            r = wintypes.RECT()
            if ctypes.windll.user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(r), 0):  # SPI_GETWORKAREA
                return r.left, r.top, r.right - r.left, r.bottom - r.top
        except (OSError, AttributeError):
            pass
    return 0, 0, win.winfo_screenwidth(), win.winfo_screenheight() - 60


def set_icon(win):
    """Window + taskbar icon; iconphoto(True) also covers every dialog opened later."""
    try:
        if sys.platform == "win32":
            # the .ico carries 16-256 px, so Windows picks the right size for title bar, taskbar, Alt+Tab
            win.iconbitmap(default=str(ASSETS / "icon.ico"))
            return
        win._icon = tk.PhotoImage(file=str(ASSETS / "icon.png"))
        win.iconphoto(True, win._icon)
    except tk.TclError:
        pass


def dark_titlebar(win, dark):
    """Windows 10 1809+/11: paint the native title bar to match the theme."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        win.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(win.winfo_id())
        value = ctypes.c_int(1 if dark else 0)
        for attr in (20, 19):  # DWMWA_USE_IMMERSIVE_DARK_MODE, pre-20H1 value
            if ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(value), ctypes.sizeof(value)) == 0:
                break
    except (OSError, AttributeError):
        pass


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(f"Conan Exiles Mod Manager {__version__}")
        self.minsize(760, 420)
        set_icon(self)
        self.data_dir = steam.default_data_dir()
        self.cfg_path = self.data_dir / "config.json"
        self.events = queue.Queue()
        self.busy = False
        self.game = None
        self.details = {}
        self.scanner = analyze.Scanner()
        self.infos, self.conflicts, self.engine = {}, [], None
        self.dep_issues = []
        self.sort_by = None  # None = load order, or "added" / "updated": newest first
        self.steamcmd = steam.SteamCmd(self.data_dir / "steamcmd", log=self.log_threadsafe)
        self.cfg = self._load_cfg()
        i18n.set_lang(self.cfg.get("lang") or i18n.system_lang())
        self.theme = self.cfg.get("theme", "dark")
        self._build()
        self.after(100, self._pump)
        self.apply_theme(self.theme)
        self._fit_to_screen()
        start = self.cfg.get("game_dir") or detect_game_dir()
        if start:
            self.open_game(start)

    # ---------- layout ----------

    def _build(self):
        top = ttk.Frame(self, padding=6)
        top.pack(fill="x")
        ttk.Label(top, text=t("app.game_folder")).pack(side="left")
        self.path_var = tk.StringVar(value=t("app.not_selected"))
        ttk.Label(top, textvariable=self.path_var, style="Dim.TLabel").pack(side="left", padx=6, fill="x", expand=True)
        ttk.Button(top, text=t("app.other_lang"), command=self.toggle_lang).pack(side="right", padx=(6, 0))
        if shortcut.target():
            ttk.Button(top, text=t("app.shortcut"), command=self.make_shortcut).pack(side="right", padx=(6, 0))
        self.theme_btn = ttk.Button(top, text=t("app.to_light"), command=self.toggle_theme)
        self.theme_btn.pack(side="right", padx=(6, 0))
        ttk.Button(top, text=t("app.pick"), command=self.pick_game).pack(side="right")

        mid = self._mid = ttk.Frame(self, padding=(6, 0))
        mid.pack(fill="both", expand=True)
        cols = ("n", "on", "title", "wid", "src", "eng", "cnf", "added", "updated", "status")
        self.tree = ttk.Treeview(mid, columns=cols, show="headings", selectmode="extended")
        for c, text, w, anchor in (
            ("n", "#", 40, "e"), ("on", t("col.on"), 45, "center"), ("title", t("col.title"), 420, "w"),
            ("wid", "Workshop ID", 110, "w"), ("src", t("col.src"), 80, "w"),
            ("eng", t("col.eng"), 60, "center"), ("cnf", t("col.cnf"), 55, "center"),
            ("added", t("col.added"), 120, "w"), ("updated", t("col.updated"), 120, "w"),
            ("status", t("col.status"), 230, "w"),
        ):
            self.tree.heading(c, text=text)
            self.tree.column(c, width=w, anchor=anchor, stretch=(c == "title"))
        for c in ("added", "updated", "n"):
            self.tree.heading(c, command=lambda c=c: self.sort(c))
        sb = ttk.Scrollbar(mid, command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="left", fill="y")
        self.tree.bind("<Double-1>", lambda e: self.toggle())
        self.tree.bind("<space>", lambda e: self.toggle())
        for seq in ("<Control-c>", "<Command-c>"):
            self.tree.bind(seq, lambda e: self.copy("title"))
        self.menu = tk.Menu(self, tearoff=0)
        self.menu.add_command(label=t("menu.copy_title"), command=lambda: self.copy("title"))
        self.menu.add_command(label=t("menu.copy_wid"), command=lambda: self.copy("wid"))
        self.menu.add_command(label=t("menu.copy_url"), command=lambda: self.copy("url"))
        self.menu.add_command(label=t("menu.copy_path"), command=lambda: self.copy("path"))
        self.menu.add_separator()
        self.menu.add_command(label=t("menu.install_deps"), command=lambda: self.install_requirements())
        self.menu.add_command(label=t("btn.open"), command=lambda: self.open_page())
        for seq in ("<Button-3>", "<Button-2>"):
            self.tree.bind(seq, self._popup)

        side = self._side = ttk.Frame(mid, padding=(8, 0))
        side.pack(side="left", fill="y")
        self.buttons = []
        play = ttk.Frame(side)
        play.pack(fill="x", pady=(0, 2))
        b = ttk.Button(play, text=t("btn.play"), command=self.play, style="Accent.TButton")
        b.pack(side="left", fill="x", expand=True)
        self.buttons.append(b)
        b = ttk.Button(play, text="⚙", width=3, command=self.launch_settings)
        b.pack(side="left", padx=(4, 0))
        self.buttons.append(b)
        ttk.Separator(side).pack(fill="x", pady=6)
        for text, cmd in (
            (t("btn.add"), self.add),
            (t("btn.toggle"), self.toggle),
            (t("btn.up"), lambda: self.move(-1)),
            (t("btn.down"), lambda: self.move(1)),
            (None, None),
            (t("btn.conflicts"), self.show_conflicts),
            (None, None),
            (t("btn.check"), self.check),
            (t("btn.update_sel"), self.update_selected),
            (t("btn.update_all"), self.update_all),
            (None, None),
            (t("btn.link"), self.link),
            (t("btn.open"), self.open_page),
            (t("btn.remove"), self.remove),
            (None, None),
            (t("btn.backup"), self.export),
            (t("btn.clear_cache"), self.clear_cache),
            (t("btn.reload"), self.refresh),
        ):
            if text is None:
                ttk.Separator(side).pack(fill="x", pady=6)
                continue
            b = ttk.Button(side, text=text, command=cmd)
            b.pack(fill="x", pady=2)
            self.buttons.append(b)
        self.auto_cache = tk.BooleanVar(value=self.cfg.get("auto_clear_cache", True))
        ttk.Checkbutton(side, text=t("cache.auto"), variable=self.auto_cache,
                        command=self._save_auto_cache).pack(anchor="w", pady=(8, 0))
        row = ttk.Frame(side)
        row.pack(fill="x", pady=(4, 0))
        self.deps_on = tk.BooleanVar(value=self.cfg.get("deps_enabled", False))
        ttk.Checkbutton(row, text=t("depcfg.check"), variable=self.deps_on,
                        command=self._toggle_deps).pack(side="left")
        b = ttk.Button(row, text="🔑", width=3, command=self.api_key_settings)
        b.pack(side="right")
        self.buttons.append(b)

        self.logbox = tk.Text(self, height=8, state="disabled", wrap="word", font=("Consolas", 9))
        # packed before the mod list, so a short window shrinks the list, not the log and the side buttons
        self.logbox.pack(side="bottom", fill="x", padx=6, pady=6, before=mid)

    def _fit_to_screen(self):
        """Open big enough for every side button: the window's requested size, capped by the work area.

        A fixed 1200x620 cut off the bottom of the side panel (it needs ~790 px), so the buttons were
        hidden until the window was maximized by hand. If even the work area is too short, the log
        gives up lines first and the window opens maximized.
        """
        self.update_idletasks()
        wx, wy, ww, wh = work_area(self)
        frame = 40  # title bar + borders, not part of winfo_reqheight
        need_h = self.winfo_reqheight()
        if need_h + frame > wh:
            line = max(1, self.logbox.winfo_reqheight() // max(1, int(self.logbox.cget("height"))))
            self.logbox.configure(height=max(3, 8 - (need_h + frame - wh + line - 1) // line))
            self.update_idletasks()
            need_h = self.winfo_reqheight()
        if need_h + frame > wh:  # still short (e.g. 1080p at 150% scaling): tighten the side panel
            for wdg in self._side.winfo_children():
                info = wdg.pack_info()
                if isinstance(wdg, ttk.Separator):
                    wdg.pack_configure(pady=2)
                elif info.get("pady") not in (0, "0"):
                    wdg.pack_configure(pady=0)
            self.update_idletasks()
            need_h = self.winfo_reqheight()
        w = min(max(1200, self.winfo_reqwidth()), ww - 16)
        h = min(need_h, wh - frame)
        self.geometry(f"{w}x{h}+{wx + (ww - w) // 2}+{wy + max(0, (wh - h - frame) // 2)}")
        if need_h + frame > wh and sys.platform == "win32":
            self.state("zoomed")

    # ---------- plumbing ----------

    def _load_cfg(self):
        try:
            return json.loads(self.cfg_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def _save_cfg(self):
        if self.game:
            self.cfg["game_dir"] = str(self.game.root)
        try:
            self.data_dir.mkdir(parents=True, exist_ok=True)
            self.cfg_path.write_text(json.dumps(self.cfg), encoding="utf-8")
        except OSError as e:
            self.log(t("log.cfg_fail", e=e))

    # ---------- theme ----------

    def apply_theme(self, name):
        self.theme = name if name in PALETTE else "dark"
        c = theme.apply(self, self.theme)
        for w in self._themed_windows():
            dark_titlebar(w, self.theme == "dark")
        for box in self._themed_texts():
            box.configure(background=c["text_bg"], foreground=c["text_fg"], insertbackground=c["text_fg"],
                          selectbackground=c["sel"], selectforeground=c["sel_fg"],
                          relief="flat", highlightthickness=1, highlightbackground=c["line"],
                          highlightcolor=c["line"], padx=6, pady=4)
        for tree in self._themed_trees():
            tree.tag_configure("off", foreground=c["off"])
            tree.tag_configure("warn", foreground=c["warn"])
            tree.tag_configure("bad", foreground=c["bad"])
            tree.tag_configure("moved", foreground=c["good"])
        if hasattr(self, "menu"):
            self.menu.configure(background=c["field"], foreground=c["fg"], activebackground=c["sel"],
                                activeforeground=c["sel_fg"])
        if hasattr(self, "theme_btn"):
            self.theme_btn.configure(text=t("app.to_light") if self.theme == "dark" else t("app.to_dark"))

    def toggle_theme(self):
        self.apply_theme("light" if self.theme == "dark" else "dark")
        self.cfg["theme"] = self.theme
        self._save_cfg()

    # ---------- shortcut ----------

    def make_shortcut(self):
        exe = shortcut.target()
        if not exe:
            return
        made, failed = shortcut.create(exe)
        if made:
            self.log(t("shortcut.done", paths=", ".join(made)))
        if failed:
            text = "\n\n".join(t("shortcut.fail", e=f"{path}\n{msg}" if path else msg) for path, msg in failed)
            self.log(text)
            messagebox.showerror(t("shortcut.title"), text, parent=self)

    def toggle_lang(self):
        """Rebuilds the whole window in the other language; the log text is kept."""
        i18n.set_lang("ru" if i18n.get_lang() == "en" else "en")
        self.cfg["lang"] = i18n.get_lang()
        self._save_cfg()
        log = self.logbox.get("1.0", "end-1c")
        for w in list(self.winfo_children()):
            w.destroy()
        self._build()
        self.apply_theme(self.theme)
        self.logbox.configure(state="normal")
        self.logbox.insert("end", log)
        self.logbox.see("end")
        self.logbox.configure(state="disabled")
        if self.game:
            self._show_path()
            self.redraw()

    def _themed_windows(self):
        return [self] + [w for w in self.winfo_children() if isinstance(w, tk.Toplevel)]

    def _themed_texts(self):
        out = [getattr(self, "logbox", None)]
        out += [w.assets for w in self.winfo_children() if isinstance(w, ConflictsDialog)]
        return [w for w in out if w is not None]

    def _themed_trees(self):
        out = [getattr(self, "tree", None)]
        for w in self.winfo_children():
            if isinstance(w, ConflictsDialog):
                out += [w.ctree, w.otree]
        return [w for w in out if w is not None]

    def log(self, msg):
        self.logbox.configure(state="normal")
        self.logbox.insert("end", msg + "\n")
        self.logbox.see("end")
        self.logbox.configure(state="disabled")

    def log_threadsafe(self, msg):
        self.events.put(("log", msg))

    def _pump(self):
        try:
            while True:
                kind, payload = self.events.get_nowait()
                if kind == "log":
                    self.log(payload)
                elif kind == "done":
                    self._set_busy(False)
                    try:
                        payload()
                    except Exception as e:  # noqa: BLE001 — keep the pump alive
                        self.log(t("log.error", e=e))
                        self.redraw()
        except queue.Empty:
            pass
        self.after(100, self._pump)

    def _set_busy(self, busy):
        self.busy = busy
        for b in self.buttons:
            b.state(["disabled"] if busy else ["!disabled"])
        self.configure(cursor="watch" if busy else "")

    def background(self, work, then=None):
        """Runs work() off the UI thread; then(result) runs back on it."""
        if self.busy:
            return
        self._set_busy(True)

        def run():
            try:
                res = work()
                cb = (lambda: then(res)) if then else (lambda: None)
            except Exception as e:  # noqa: BLE001 — every failure goes to the log, not a crash
                err = e
                cb = lambda: self.log(t("log.error", e=err))
            self.events.put(("done", lambda: (cb(), self.redraw())))

        threading.Thread(target=run, daemon=True).start()

    def ensure_closed(self):
        if game_running():
            messagebox.showwarning("Conan Exiles", t("game.running"))
            return False
        return True

    def guarded(fn):
        def wrap(self, *a):
            if self.game is None:
                messagebox.showinfo(t("dlg.no_game_title"), t("dlg.no_game"))
                return
            try:
                return fn(self, *a)
            except Exception as e:  # noqa: BLE001
                self.log(t("log.error", e=e))
                self.redraw()
        return wrap

    # ---------- view ----------

    def analyze(self):
        """Pak indexes are cached, so this is cheap enough to run on every redraw."""
        self.infos = {m.key: self.scanner.mod(m) for m in self.game.mods if m.files}
        enabled = [m for m in self.game.mods if m.enabled and m.key in self.infos]
        self.conflicts = analyze.find_conflicts(enabled, self.infos)
        self.dep_issues = deps.check(self.game.mods, self.game.requires)

    def dep_name(self, wid):
        m = next((m for m in self.game.mods if m.wid == wid and m.source != "missing"), None)
        if m:
            return m.title
        return self.game.manifest.get("dep_titles", {}).get(wid) or self.details.get(wid, {}).get("title") or f"#{wid}"

    def dep_status(self, issues):
        first = issues[0]
        text = t(f"dep.status_{first.kind}", name=self.dep_name(first.need))
        return text + (f" (+{len(issues) - 1})" if len(issues) > 1 else "")

    def redraw(self):
        if not self.game:
            return
        self.analyze()
        per_mod = {}
        for c in self.conflicts:
            for k in (c.winner, c.loser):
                per_mod[k] = per_mod.get(k, 0) + 1
        by_mod = {}
        for i in self.dep_issues:
            by_mod.setdefault(i.mod, []).append(i)
        sel = set(self.tree.selection())
        self.tree.delete(*self.tree.get_children())
        pos, n = {}, 0
        for m in self.game.mods:
            n += m.enabled
            pos[m.key] = n
        rows = self.game.mods
        if self.sort_by:
            rows = sorted(rows, key=lambda m: getattr(m, f"{self.sort_by}_at"), reverse=True)
        for m in rows:
            n = pos[m.key]
            info = self.infos.get(m.key)
            compat = analyze.compat_issue(info.engine, self.engine) if info else None
            if by_mod.get(m.key):
                status = self.dep_status(by_mod[m.key])
            elif compat:
                status = t(f"compat.{compat}")
            elif info and info.error:
                status = t("status.unreadable", e=info.error)
            else:
                status = t(f"status.{m.status}") if m.status else ""
            tags = ("off",) if not m.enabled else ()
            if by_mod.get(m.key):
                tags += ("bad",)
            elif compat or (info and info.error) or m.status not in ("", "ok") or per_mod.get(m.key):
                tags += ("warn",)
            self.tree.insert("", "end", iid=m.key, tags=tags, values=(
                n if m.enabled else "", "✔" if m.enabled else "", m.title, m.wid or "",
                t(f"src.{m.source}"), info.engine if info else "", per_mod.get(m.key, ""),
                fmt_time(m.added_at), fmt_time(m.updated_at), status))
        keep = [k for k in sel if self.tree.exists(k)]
        if keep:
            self.tree.selection_set(keep)

    def sort(self, col):
        """Click on Added / Updated: newest first; click again (or on #) back to load order."""
        self.sort_by = None if col == "n" or self.sort_by == col else col
        for c in ("added", "updated"):
            self.tree.heading(c, text=t(f"col.{c}") + (" ▼" if self.sort_by == c else ""))
        if self.sort_by:
            self.log(t("log.sorted", col=t(f"col.{self.sort_by}")))
        self.redraw()

    def _popup(self, event):
        row = self.tree.identify_row(event.y)
        if row and row not in self.tree.selection():
            self.tree.selection_set(row)
        if self.tree.selection():
            self.menu.tk_popup(event.x_root, event.y_root)

    def copy(self, what):
        """Ctrl+C / context menu: one line per selected mod into the clipboard."""
        if not self.game:
            return
        out = []
        for k in self.selected():
            m = self.game.get(k)
            if what == "title":
                out.append(m.title)
            elif what == "wid" and m.wid:
                out.append(m.wid)
            elif what == "url" and m.wid:
                out.append(steam.workshop_url(m.wid))
            elif what == "path":
                out += [str(f) for f in m.files] or [m.raw_line or ""]
        if out:
            self.clipboard_clear()
            self.clipboard_append("\n".join(out))
            self.log(t("log.copied", first=out[0]) + (f" (+{len(out) - 1})" if len(out) > 1 else ""))

    def selected(self):
        return list(self.tree.selection())

    # ---------- actions ----------

    def pick_game(self):
        d = filedialog.askdirectory(title=t("pick.title"))
        if d:
            self.open_game(d)

    def open_game(self, path):
        try:
            self.game = Game(path, log=self.log)
        except Exception as e:  # noqa: BLE001
            self.log(t("log.error", e=e))
            return
        self._save_cfg()
        self._show_path()
        self.engine = analyze.game_engine(self.game)
        self.log(t("log.opened", n=len(self.game.mods), ver=t(f"engine.{self.engine or 'unknown'}")))
        self.redraw()
        self.refresh_requirements(only_unknown=True)

    def _toggle_deps(self):
        on = self.deps_on.get()
        if on and not self.cfg.get("steam_api_key") and not messagebox.askokcancel(
                t("dep.title"), t("depcfg.warn"), icon="warning"):
            self.deps_on.set(False)
            return
        self.cfg["deps_enabled"] = on
        self._save_cfg()
        if on and self.game:
            self.refresh_requirements(only_unknown=True)

    def api_key_settings(self):
        ApiKeyDialog(self)

    def dep_resolver(self):
        """None when dependency checks are off; else resolve(roots, **kw) over the Web API (key) or pages."""
        if not self.cfg.get("deps_enabled"):
            return None
        key = self.cfg.get("steam_api_key")
        if key:
            return lambda roots, **kw: deps.resolve(
                roots, None, batch=lambda ids: steam.fetch_required_api(ids, key), **kw)
        return lambda roots, **kw: deps.resolve(roots, steam.fetch_required, **kw)

    def refresh_requirements(self, only_unknown=False, then=None):
        """Reads "Required items" of the installed Workshop mods in the background."""
        resolve = self.dep_resolver()
        if resolve is None:
            return
        game = self.game
        ids = [m.wid for m in game.mods if m.wid and m.source != "missing"]
        if only_unknown:
            ids = [w for w in ids if w not in game.requires]
        if not ids:
            return

        self.log(t("dep.reading_api" if self.cfg.get("steam_api_key") else "dep.reading", n=len(ids)))

        def work():
            graph, failed, blocked = resolve(ids, known=game.requires, refresh=[] if only_unknown else ids)
            titles = self._titles_for_unknown(graph, game)
            return graph, failed, blocked, titles

        def done(res):
            graph, failed, blocked, titles = res
            game.manifest.setdefault("dep_titles", {}).update(titles)
            game.set_requires(graph)
            self._log_dep_failures(failed, blocked)
            self.analyze()
            if self.dep_issues:
                self.log(t("dep.found", n=len(self.dep_issues)))
            if then:
                then()

        self.background(work, done)

    def _log_dep_failures(self, failed, blocked):
        if isinstance(blocked, deps.KeyRejected):
            self.log(t("dep.key_rejected", e=blocked))
        elif blocked:
            self.log(t("dep.blocked", e=blocked, n=len(failed)))
        elif failed:
            self.log(t("dep.unknown", ids=", ".join(failed)))

    @staticmethod
    def _titles_for_unknown(graph, game):
        """Titles of required ids that are not installed, for the status column and dialogs."""
        have = {m.wid for m in game.mods if m.wid}
        unknown = sorted({r for reqs in graph.values() for r in reqs} - have)
        if not unknown:
            return {}
        try:
            return {w: d["title"] for w, d in steam.fetch_details(unknown).items() if d["ok"]}
        except Exception:  # noqa: BLE001 — titles are cosmetic
            return {}

    def _show_path(self):
        ws = f" | Workshop: {self.game.workshop_dir}" if self.game.workshop_dir else t("app.no_workshop")
        self.path_var.set(f"{self.game.root}{ws}")

    @guarded
    def refresh(self):
        self.game.reload()
        self.game.apply_details(self.details) if self.details else None
        self.redraw()

    def _save_auto_cache(self):
        self.cfg["auto_clear_cache"] = self.auto_cache.get()
        self._save_cfg()

    def mods_changed(self):
        """The set of loaded mods changed: drop the whole game cache so nothing stale survives.

        The game unpacks every enabled mod again on its next start anyway.
        """
        if not self.auto_cache.get() or not self.game.cache_entries():
            return
        if game_running():
            self.log(t("cache.skipped_running"))
            return
        try:
            removed, freed = self.game.clear_cache()
        except OSError as e:
            self.log(t("log.error", e=e))
            return
        self.log(t("cache.auto_done", names=", ".join(removed), mb=freed // 1024 // 1024))

    @guarded
    def toggle(self):
        keys = self.selected()
        mods = [self.game.get(k) for k in keys]
        off = [m for m in mods if m.enabled]
        on = [m for m in mods if not m.enabled]
        if off and not self._confirm_dependents(off, "dep.ask_disable"):
            return
        for m in mods:
            m.enabled = not m.enabled
        if on:
            by_wid = {m.wid: m for m in self.game.mods if m.wid and m.source != "missing"}
            need = {by_wid[w].key: by_wid[w] for m in on if m.wid
                    for w in deps.closure(m.wid, self.game.requires) if w in by_wid and not by_wid[w].enabled}
            if need and messagebox.askyesno(t("dep.title"), t(
                    "dep.ask_enable", names="\n".join(m.title for m in need.values()))):
                for m in need.values():
                    m.enabled = True
        if keys:
            self.game.save()
            self.mods_changed()
            self.redraw()

    def _confirm_dependents(self, mods, ask_key):
        """Asks before disabling/removing mods that other enabled mods need. True = go ahead."""
        wids = [m.wid for m in mods if m.wid]
        users = [m for m in deps.dependents(wids, self.game.mods, self.game.requires) if m not in mods]
        if not users:
            return True
        return messagebox.askyesno(t("dep.title"), t(
            ask_key, mods="\n".join(m.title for m in mods if m.wid in wids),
            users="\n".join(m.title for m in users)), icon="warning")

    @guarded
    def move(self, delta):
        keys = self.selected()
        if self.sort_by:  # moving rows only makes sense when the view is the load order
            self.sort("n")
        order = sorted(keys, key=lambda k: self.game.mods.index(self.game.get(k)), reverse=delta > 0)
        for k in order:
            self.game.move(k, delta)
        self.redraw()
        self.tree.selection_set(keys)

    @guarded
    def remove(self):
        keys = self.selected()
        if not keys or not self.ensure_closed():
            return
        if not self._confirm_dependents([self.game.get(k) for k in keys], "dep.ask_remove"):
            return
        names = "\n".join(self.game.get(k).title for k in keys)
        if not messagebox.askyesno(t("remove.title"), t("remove.ask", names=names)):
            return
        for k in keys:
            if self.game.remove(k) == "steam_hint":
                self.log(t("remove.steam_hint"))
        self.mods_changed()
        self.redraw()

    @guarded
    def play(self):
        if game_running():
            messagebox.showinfo("Conan Exiles", t("play.running"))
            return
        try:
            p = launch.plan(self.cfg.get("launch"), self.game.root)
        except ValueError as e:
            if messagebox.askyesno(t("play.title"), t("play.bad", e=e)):
                self.launch_settings()
            return
        launch.run(p)
        self.log(t("play.started", what=p.get("cmdline") or p["target"]))

    @guarded
    def launch_settings(self):
        LaunchDialog(self)

    @guarded
    def open_page(self):
        for k in self.selected():
            m = self.game.get(k)
            if m.wid:
                webbrowser.open(steam.workshop_url(m.wid))

    @guarded
    def link(self):
        keys = self.selected()
        if len(keys) != 1 or self.game.get(keys[0]).source != "local":
            messagebox.showinfo(t("link.title"), t("link.pick_one"))
            return
        text = simpledialog.askstring(t("link.title"), t("link.ask"), parent=self)
        if not text:
            return
        wid = steam.parse_workshop_id(text)
        self.game.link(keys[0], wid)
        self.log(t("link.done", wid=wid))
        self.redraw()

    @guarded
    def add(self):
        text = simpledialog.askstring(t("add.title"), t("add.ask"), parent=self)
        if not text:
            return
        ids = list(dict.fromkeys(steam.parse_workshop_id(x) for x in re.split(r"[\s,;]+", text) if x))
        self.install(ids)

    def install(self, ids, ask=True):
        """Reads the Required items of `ids` (and of their requirements), offers the missing
        ones, then downloads everything with requirements first so they land above in the order."""
        if not self.ensure_closed():
            return
        game = self.game
        ids = [str(i) for i in ids]
        resolve = self.dep_resolver()
        if resolve is None:
            self.log(t("dep.off"))
            self._download(ids)
            return

        def work():
            graph, failed, blocked = resolve(ids, known=game.requires, refresh=ids)
            have = {m.wid for m in game.mods if m.wid and m.source != "missing"}
            need = list(dict.fromkeys(w for i in ids for w in deps.closure(i, graph) if w not in have and w not in ids))
            details = steam.fetch_details(need) if need else {}
            return graph, failed, blocked, need, details

        def then(res):
            graph, failed, blocked, need, details = res
            game.set_requires(graph)
            self._log_dep_failures(failed, blocked)
            bad = [w for w in need if not details.get(w, {}).get("ok")]
            if bad:
                self.log(t("dep.not_conan", ids=", ".join(bad)))
            need = [w for w in need if w not in bad]
            game.manifest.setdefault("dep_titles", {}).update({w: details[w]["title"] for w in need})
            todo = list(ids)
            if need and ask:
                names = "\n".join(f"{details[w]['title']} ({w})" for w in need)
                answer = messagebox.askyesnocancel(t("dep.title"), t("dep.ask_install", names=names))
                if answer is None:
                    return
                if answer:
                    todo += need
                else:
                    self.log(t("dep.skipped", n=len(need)))
            self._download(deps.install_order(todo, graph))

        self.background(work, then)

    def _download(self, ids):
        game = self.game

        def work():
            details = steam.fetch_details(ids)
            bad = [i for i in ids if not details.get(i, {}).get("ok")]
            if bad:
                raise RuntimeError(t("add.not_conan", ids=", ".join(bad)))
            for i in ids:
                self.log_threadsafe(t("log.downloading", title=details[i]["title"],
                                      mb=details[i]["file_size"] // 1024 // 1024))
            folders = self.steamcmd.download(ids)
            return details, folders

        def then(res):
            details, folders = res
            self.details.update(details)
            for wid, folder in folders.items():
                try:
                    m = game.install(wid, folder, details[wid])
                    self.log(t("log.installed", title=m.title, files=", ".join(f.name for f in m.files)))
                except Exception as e:  # noqa: BLE001 — one broken mod must not stop the rest
                    self.log(t("log.error", e=e))
                finally:
                    steam.SteamCmd.discard(folder)
            game.apply_details(self.details)
            if folders:
                self.mods_changed()

        self.background(work, then)

    @guarded
    def export(self):
        name = time.strftime("ConanMods-%Y%m%d-%H%M.zip")
        dest = filedialog.asksaveasfilename(
            title=t("backup.title"), initialfile=name, defaultextension=".zip",
            filetypes=[("Zip", "*.zip")])
        if not dest:
            return
        game = self.game
        self.log(t("backup.start", dest=dest))
        self.background(
            lambda: game.export_zip(dest, log=self.log_threadsafe),
            lambda total: self.log(t("backup.done", n=len(game.mods), mb=total // 1024 // 1024, dest=dest)))

    @guarded
    def clear_cache(self):
        entries = self.game.cache_entries()
        if not entries:
            self.log(t("cache.empty"))
            return
        if not self.ensure_closed():
            return
        names = "\n".join(e.name for e in entries)
        if not messagebox.askyesno(t("cache.title"), t("cache.ask", names=names)):
            return
        game = self.game
        self.background(
            game.clear_cache,
            lambda res: self.log(t("cache.done", names=", ".join(res[0]), mb=res[1] // 1024 // 1024)))

    @guarded
    def show_conflicts(self):
        ConflictsDialog(self)

    @guarded
    def check(self):
        ids = [m.wid for m in self.game.mods if m.wid]
        if not ids:
            self.log(t("check.none"))
            return

        def then(details):
            self.details = details
            self.game.apply_details(details)
            n = sum(m.status == "update" for m in self.game.mods)
            self.log(t("check.done", n=len(ids), u=n))
            self.refresh_requirements()

        self.background(lambda: steam.fetch_details(ids), then)

    @guarded
    def install_requirements(self):
        """Context menu: install the missing requirements of the selected mods (all mods if none selected)."""
        keys = set(self.selected())
        need = list(dict.fromkeys(i.need for i in self.dep_issues
                                  if i.kind == "missing" and (not keys or i.mod in keys)))
        if not need:
            self.log(t("dep.none_missing"))
            return
        self.install(need, ask=False)

    @guarded
    def update_selected(self):
        ids = [self.game.get(k).wid for k in self.selected() if self.game.get(k).source == "managed"]
        if not ids:
            self.log(t("update.only_managed"))
            return
        self.install(ids)

    @guarded
    def update_all(self):
        ids = [m.wid for m in self.game.mods if m.source == "managed" and m.status in ("update", "size_mismatch", "missing_files")]
        if not ids:
            self.log(t("update.nothing"))
            return
        self.install(ids)


class ConflictsDialog(tk.Toplevel):
    def __init__(self, app):
        super().__init__(app)
        self.app = app
        self.title(t("conf.title"))
        self.geometry("900x620")
        self.transient(app)

        self.summary = ttk.Label(self, padding=6)
        self.summary.pack(fill="x")
        ttk.Label(self, text=t("conf.hint"), style="Dim.TLabel", wraplength=870, padding=(6, 0)).pack(fill="x")

        top = ttk.Frame(self, padding=6)
        top.pack(fill="both", expand=True)
        self.ctree = ttk.Treeview(top, columns=("kind", "win", "lose", "n"), show="headings", height=8)
        for c, text, w in (("kind", t("conf.col_kind"), 220), ("win", t("conf.col_win"), 260),
                           ("lose", t("conf.col_lose"), 260), ("n", t("conf.col_n"), 70)):
            self.ctree.heading(c, text=text)
            self.ctree.column(c, width=w, stretch=c in ("win", "lose"))
        self.ctree.pack(fill="both", expand=True)
        self.ctree.bind("<<TreeviewSelect>>", self._show_assets)
        self.assets = tk.Text(top, height=6, wrap="none", font=("Consolas", 9), state="disabled")
        self.assets.pack(fill="x", pady=(6, 0))

        bottom = ttk.LabelFrame(self, text=t("conf.order_frame"), padding=6)
        bottom.pack(fill="both", expand=True, padx=6)
        self.otree = ttk.Treeview(bottom, columns=("n", "now", "new"), show="headings", height=8)
        for c, text, w in (("n", "#", 40), ("now", t("conf.col_now"), 380), ("new", t("conf.col_new"), 380)):
            self.otree.heading(c, text=text)
            self.otree.column(c, width=w, stretch=c != "n")
        self.otree.pack(fill="both", expand=True)
        btns = ttk.Frame(self, padding=6)
        btns.pack(fill="x")
        self.apply_btn = ttk.Button(btns, text=t("conf.apply"), command=self.apply)
        self.apply_btn.pack(side="right")
        ttk.Button(btns, text=t("conf.close"), command=self.destroy).pack(side="right", padx=6)
        app.apply_theme(app.theme)
        self.refresh()

    def _title(self, key):
        return self.app.game.get(key).title

    def refresh(self):
        app = self.app
        app.analyze()
        enabled = [m for m in app.game.mods if m.enabled]
        pos = {m.key: i for i, m in enumerate(enabled)}
        self.ctree.delete(*self.ctree.get_children())
        self.by_iid = {}
        bad = 0
        for i, c in enumerate(app.conflicts):
            wrong = c.kind == "patch" and pos[c.winner] < pos[c.loser]
            bad += wrong
            label = t(f"kind.{c.kind}") + (t("conf.patch_above") if wrong else "")
            iid = str(i)
            self.by_iid[iid] = c
            self.ctree.insert("", "end", iid=iid, tags=("bad",) if wrong or c.kind == "duplicate" else (),
                              values=(label, self._title(c.winner), self._title(c.loser), len(c.assets)))
        for j, issue in enumerate(app.dep_issues):
            self.ctree.insert("", "end", iid=f"dep{j}", tags=("bad",), values=(
                t(f"dep.kind_{issue.kind}"), self._title(issue.mod), app.dep_name(issue.need), ""))
        unread = sum(1 for m in enabled if app.infos.get(m.key) and app.infos[m.key].error)
        ue5 = sum(1 for m in enabled if app.infos.get(m.key) and app.infos[m.key].engine == "UE5")
        self.summary.configure(text=(
            t("conf.summary", n=len(enabled), c=len(app.conflicts))
            + (t("conf.bad", n=bad) if bad else "")
            + (t("conf.deps", n=len(app.dep_issues)) if app.dep_issues else "")
            + (t("conf.ue5", n=ue5) if ue5 else "")
            + (t("conf.unread", n=unread) if unread else "")))

        self.suggested = analyze.suggest_order(enabled, app.infos, app.conflicts,
                                               deps.must_load_before(enabled, app.game.requires))
        self.otree.delete(*self.otree.get_children())
        for i, (m, key) in enumerate(zip(enabled, self.suggested), 1):
            self.otree.insert("", "end", tags=("moved",) if m.key != key else (),
                              values=(i, m.title, self._title(key)))
        changed = [m.key for m in enabled] != self.suggested
        self.apply_btn.state(["!disabled"] if changed else ["disabled"])
        self.apply_btn.configure(text=t("conf.apply") if changed else t("conf.optimal"))

    def _show_assets(self, _):
        sel = self.ctree.selection()
        c = self.by_iid.get(sel[0]) if sel else None
        self.assets.configure(state="normal")
        self.assets.delete("1.0", "end")
        if c:
            self.assets.insert("end", "\n".join(sorted(c.assets)[:300]))
        self.assets.configure(state="disabled")

    def apply(self):
        game = self.app.game
        slots = [i for i, m in enumerate(game.mods) if m.enabled]
        by_key = {m.key: m for m in game.mods}
        for i, key in zip(slots, self.suggested):
            game.mods[i] = by_key[key]
        game.save()
        self.app.log(t("log.order_applied"))
        self.app.redraw()
        self.refresh()


APP_ID = shortcut.APP_ID  # the same id is written into the shortcuts, so they group with the window


def set_app_id():
    """Own taskbar identity, set before the first window: the taskbar then shows the window's icon
    instead of looking the exe up in Explorer's icon cache (which showed a blank page)."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
    except (OSError, AttributeError):
        pass


def main():
    set_app_id()
    App().mainloop()


class LaunchDialog(tk.Toplevel):
    """How the Play button starts the game: Steam, the game exe, or the user's own file + arguments."""

    def __init__(self, app):
        super().__init__(app)
        self.app = app
        self.title(t("launch.title"))
        self.transient(app)
        self.resizable(True, False)
        cur = launch.normalize(app.cfg.get("launch"))
        self.mode = tk.StringVar(value=cur["mode"])
        self.path = tk.StringVar(value=cur["path"])
        self.args = tk.StringVar(value=cur["args"])

        body = ttk.Frame(self, padding=10)
        body.pack(fill="both", expand=True)
        for mode in launch.MODES:
            ttk.Radiobutton(body, text=t(f"launch.mode_{mode}"), value=mode, variable=self.mode,
                            command=self._sync).pack(anchor="w", pady=1)

        row = ttk.Frame(body)
        row.pack(fill="x", pady=(8, 0))
        ttk.Label(row, text=t("launch.file")).pack(side="left")
        self.path_entry = ttk.Entry(row, textvariable=self.path, width=60)
        self.path_entry.pack(side="left", fill="x", expand=True, padx=6)
        self.browse_btn = ttk.Button(row, text=t("app.pick"), command=self._browse)
        self.browse_btn.pack(side="left")

        row = ttk.Frame(body)
        row.pack(fill="x", pady=(8, 0))
        ttk.Label(row, text=t("launch.args")).pack(side="left")
        self.args_entry = ttk.Entry(row, textvariable=self.args, width=60)
        self.args_entry.pack(side="left", fill="x", expand=True, padx=6)

        self.hint = ttk.Label(body, style="Dim.TLabel", wraplength=560, justify="left")
        self.hint.pack(fill="x", pady=(8, 0))

        btns = ttk.Frame(body)
        btns.pack(fill="x", pady=(10, 0))
        ttk.Button(btns, text=t("launch.save"), command=self._save).pack(side="right")
        ttk.Button(btns, text=t("conf.close"), command=self.destroy).pack(side="right", padx=6)
        self._sync()
        dark_titlebar(self, app.theme == "dark")
        self.grab_set()

    def _sync(self):
        mode = self.mode.get()
        custom = mode == "custom"
        for w in (self.path_entry, self.browse_btn):
            w.state(["!disabled"] if custom else ["disabled"])
        self.args_entry.state(["disabled"] if mode == "steam" else ["!disabled"])
        self.hint.configure(text=t(f"launch.hint_{mode}"))

    def _browse(self):
        f = filedialog.askopenfilename(parent=self, title=t("launch.file"), filetypes=[
            (t("launch.types"), "*.bat *.cmd *.exe *.lnk"), ("*", "*")])
        if f:
            self.path.set(str(Path(f)))

    def _save(self):
        self.app.cfg["launch"] = launch.normalize(
            {"mode": self.mode.get(), "path": self.path.get(), "args": self.args.get()})
        self.app._save_cfg()
        self.app.log(t("launch.saved", mode=t(f"launch.mode_{self.mode.get()}")))
        self.destroy()


class ApiKeyDialog(tk.Toplevel):
    """Optional Steam Web API key: dependencies through the API instead of Workshop pages."""

    def __init__(self, app):
        super().__init__(app)
        self.app = app
        self.title(t("depcfg.key_title"))
        self.transient(app)
        self.resizable(True, False)
        body = ttk.Frame(self, padding=10)
        body.pack(fill="both", expand=True)
        ttk.Label(body, text=t("depcfg.key_hint"), wraplength=520, justify="left").pack(fill="x")
        ttk.Button(body, text=steam.API_KEY_PAGE, command=lambda: webbrowser.open(steam.API_KEY_PAGE)).pack(
            anchor="w", pady=(8, 0))
        row = ttk.Frame(body)
        row.pack(fill="x", pady=(8, 0))
        ttk.Label(row, text=t("depcfg.key")).pack(side="left")
        self.key = tk.StringVar(value=app.cfg.get("steam_api_key", ""))
        ttk.Entry(row, textvariable=self.key, show="•", width=40).pack(side="left", fill="x", expand=True, padx=6)
        btns = ttk.Frame(body)
        btns.pack(fill="x", pady=(10, 0))
        ttk.Button(btns, text=t("launch.save"), command=self._save).pack(side="right")
        ttk.Button(btns, text=t("conf.close"), command=self.destroy).pack(side="right", padx=6)
        dark_titlebar(self, app.theme == "dark")
        self.grab_set()

    def _save(self):
        key = self.key.get().strip()
        if key:
            self.app.cfg["steam_api_key"] = key
        else:
            self.app.cfg.pop("steam_api_key", None)
        self.app._save_cfg()
        self.app.log(t("depcfg.key_saved") if key else t("depcfg.key_cleared"))
        self.destroy()
        if key and self.app.deps_on.get() and self.app.game:
            self.app.refresh_requirements()
