"""The app's own ttk theme on top of the stock 'clam': dark stone + bronze, and a light parchment variant.

Pure stdlib, works on any Tk 8.6/9. PALETTE is the single place colors live; gui.py reads the status
colors (off/warn/bad/good) and the log box colors from it too.
"""
import sys
import tkinter as tk
from tkinter import font as tkfont, ttk

PALETTE = {
    "dark": {
        "bg": "#1b1714", "field": "#24201c", "raised": "#2e2822", "line": "#3d342c", "heading": "#2a241f",
        "fg": "#e9dfcd", "dim": "#a39581", "off": "#6f665a",
        "accent": "#c8873a", "accent_hi": "#dc9c50", "accent_lo": "#9a6328", "on_accent": "#1b1714",
        "sel": "#5c3d1e", "sel_fg": "#f6ead6", "hover": "#3a3029",
        "warn": "#e3a84c", "bad": "#e8604e", "good": "#93c46e",
        "text_bg": "#15120f", "text_fg": "#d9ccb6",
    },
    "light": {
        "bg": "#efe6d6", "field": "#faf5ec", "raised": "#e4d8c3", "line": "#cdbb9d", "heading": "#e6dac5",
        "fg": "#2b2219", "dim": "#6b5c49", "off": "#a09380",
        "accent": "#9a5b1e", "accent_hi": "#b06c2a", "accent_lo": "#7a4614", "on_accent": "#fbf4e8",
        "sel": "#e6c993", "sel_fg": "#2b2219", "hover": "#dccdb3",
        "warn": "#995800", "bad": "#b3261a", "good": "#3d7a28",
        "text_bg": "#fbf7f0", "text_fg": "#2b2219",
    },
}

_fonts_done = False


def _fonts(root):
    """Segoe UI on Windows; elsewhere the platform default, just a point larger than Tk's tiny default."""
    global _fonts_done
    if _fonts_done:
        return
    _fonts_done = True
    for name in ("TkDefaultFont", "TkTextFont", "TkMenuFont", "TkHeadingFont"):
        try:
            f = tkfont.nametofont(name, root=root)
        except tk.TclError:
            continue
        if sys.platform == "win32":
            f.configure(family="Segoe UI", size=10)
        elif abs(f.cget("size")) < 10:
            f.configure(size=10 if f.cget("size") > 0 else -13)
        if name == "TkHeadingFont":
            f.configure(weight="bold")


def apply(root, name):
    """Configure every ttk style the app uses for palette `name`, plus the tk widgets ttk does not cover."""
    c = PALETTE[name]
    _fonts(root)
    s = ttk.Style(root)
    s.theme_use("clam")
    s.configure(".", background=c["bg"], foreground=c["fg"], fieldbackground=c["field"],
                bordercolor=c["line"], lightcolor=c["bg"], darkcolor=c["bg"], troughcolor=c["field"],
                focuscolor=c["accent"], selectbackground=c["sel"], selectforeground=c["sel_fg"],
                insertcolor=c["fg"], arrowcolor=c["dim"])
    s.map(".", foreground=[("disabled", c["off"])])

    s.configure("Dim.TLabel", foreground=c["dim"])

    s.configure("TButton", background=c["raised"], foreground=c["fg"], bordercolor=c["line"],
                lightcolor=c["raised"], darkcolor=c["raised"], padding=(10, 4), focusthickness=0)
    s.map("TButton",
          background=[("disabled", c["bg"]), ("pressed", c["sel"]), ("active", c["hover"])],
          bordercolor=[("disabled", c["line"]), ("focus", c["accent"]), ("active", c["accent_lo"])],
          lightcolor=[("pressed", c["sel"]), ("active", c["hover"])],
          darkcolor=[("pressed", c["sel"]), ("active", c["hover"])],
          foreground=[("disabled", c["off"])])

    s.configure("Accent.TButton", background=c["accent"], foreground=c["on_accent"], bordercolor=c["accent_lo"],
                lightcolor=c["accent"], darkcolor=c["accent"], font=("TkDefaultFont", 0, "bold"))
    s.map("Accent.TButton",
          background=[("disabled", c["raised"]), ("pressed", c["accent_lo"]), ("active", c["accent_hi"])],
          lightcolor=[("pressed", c["accent_lo"]), ("active", c["accent_hi"])],
          darkcolor=[("pressed", c["accent_lo"]), ("active", c["accent_hi"])],
          foreground=[("disabled", c["off"])])

    for w in ("TCheckbutton", "TRadiobutton"):
        s.configure(w, background=c["bg"], foreground=c["fg"], indicatorbackground=c["field"],
                    indicatorforeground=c["on_accent"], upperbordercolor=c["line"], lowerbordercolor=c["line"],
                    indicatormargin=(0, 0, 6, 0), focusthickness=0)
        s.map(w, background=[("active", c["bg"])],
              indicatorbackground=[("disabled", c["bg"]), ("selected", c["accent"]), ("active", c["hover"])],
              foreground=[("disabled", c["off"])])

    s.configure("TEntry", fieldbackground=c["field"], foreground=c["fg"], bordercolor=c["line"],
                lightcolor=c["field"], darkcolor=c["field"], padding=(6, 3))
    s.map("TEntry", fieldbackground=[("disabled", c["bg"])], foreground=[("disabled", c["off"])],
          bordercolor=[("focus", c["accent"])], lightcolor=[("focus", c["accent"])])

    s.configure("Treeview", background=c["field"], fieldbackground=c["field"], foreground=c["fg"],
                bordercolor=c["line"], lightcolor=c["field"], darkcolor=c["field"], rowheight=24)
    s.map("Treeview", background=[("selected", c["sel"])], foreground=[("selected", c["sel_fg"])])
    s.configure("Treeview.Heading", background=c["heading"], foreground=c["dim"], bordercolor=c["line"],
                lightcolor=c["heading"], darkcolor=c["heading"], relief="flat", padding=(6, 4),
                font="TkHeadingFont")
    s.map("Treeview.Heading", background=[("active", c["hover"])], foreground=[("active", c["fg"])])

    s.configure("Vertical.TScrollbar", background=c["raised"], troughcolor=c["bg"], bordercolor=c["bg"],
                lightcolor=c["raised"], darkcolor=c["raised"], arrowcolor=c["dim"], gripcount=0)
    s.map("Vertical.TScrollbar", background=[("pressed", c["accent_lo"]), ("active", c["hover"])],
          arrowcolor=[("active", c["fg"])])
    s.configure("Horizontal.TScrollbar", background=c["raised"], troughcolor=c["bg"], bordercolor=c["bg"],
                lightcolor=c["raised"], darkcolor=c["raised"], arrowcolor=c["dim"], gripcount=0)

    s.configure("TSeparator", background=c["line"])
    s.configure("TLabelframe", background=c["bg"], bordercolor=c["line"], lightcolor=c["bg"], darkcolor=c["bg"])
    s.configure("TLabelframe.Label", background=c["bg"], foreground=c["accent_hi"])

    # plain tk widgets: menus and toplevels created later pick these up from the option database
    root.configure(background=c["bg"])
    for opt, val in (("*Toplevel.background", c["bg"]), ("*Menu.background", c["field"]),
                     ("*Menu.foreground", c["fg"]), ("*Menu.activeBackground", c["sel"]),
                     ("*Menu.activeForeground", c["sel_fg"]), ("*Menu.relief", "flat"),
                     ("*TCombobox*Listbox.background", c["field"]), ("*TCombobox*Listbox.foreground", c["fg"])):
        root.option_add(opt, val)
    for w in root.winfo_children():
        if isinstance(w, tk.Toplevel):
            w.configure(background=c["bg"])
    return c
