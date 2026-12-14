"""Colors, fonts and ttk styles, built on the sv-ttk (Windows 11 "Sun Valley") theme."""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from dataclasses import dataclass
from tkinter import font as tkfont
from tkinter import ttk

from . import winapi

try:
    import sv_ttk
except ImportError:  # still works, just with the stock look
    sv_ttk = None

MONO_FAMILIES = ("Cascadia Mono", "Cascadia Code", "Consolas", "DejaVu Sans Mono", "Courier New")
ICON_FAMILIES = ("Segoe Fluent Icons", "Segoe MDL2 Assets")

# Images for the tree's expand arrows. JsonTree gives every row one of them as its -image.
ARROW_CLOSED = "jsonview_arrow_closed"
ARROW_OPEN = "jsonview_arrow_open"
ARROW_NONE = "jsonview_arrow_none"  # leaves: keeps the text lined up with its siblings
_ARROW_SIZE = (26, 10)  # sv-ttk's indicator is 26 px wide; its arrows are 5x10 and 10x5
# Each arrow comes painted onto the row color it sits on (plain, selected, search match), so Tk
# can copy it straight to the screen. Drawing a see-through image makes Tk read the screen back
# and blend every pixel itself, which is slow on Windows, and every visible row has an arrow.
ARROW_VARIANTS = ("", "_selected", "_match")


def arrow_image(shape: str, variant: str = "") -> str:
    """Name of the arrow image ``shape`` (ARROW_CLOSED, ...) for a row in ``variant`` (ARROW_VARIANTS)."""
    return shape + variant


# sv-ttk draws widgets from small images that Tk stretches by tiling: the tree's 50 px background
# card becomes about 400 separate image draws on every repaint, the scrollbar track one draw per
# 8 px, and a 1 px separator one per pixel. Each draw is a separate trip to Windows, so repaints
# (every scroll step, every selection change) were slow. These elements get copies of sv-ttk's own
# images that are pre-tiled to a larger size, so each part is drawn in a few pieces instead.
# element: (layouts that use it, at least this much middle (width, height) in the new images)
_PRETILED: dict[str, tuple[tuple[str, ...], tuple[int, int]]] = {
    "Treeview.field": (("Treeview",), (520, 520)),
    "Treeheading.cell": (("Heading",), (256, 64)),
    "Vertical.Scrollbar.trough": (("Vertical.TScrollbar",), (0, 1024)),
    "Vertical.Scrollbar.thumb": (("Vertical.TScrollbar",), (0, 512)),
    "Horizontal.Scrollbar.trough": (("Horizontal.TScrollbar",), (1024, 0)),
    "Horizontal.Scrollbar.thumb": (("Horizontal.TScrollbar",), (512, 0)),
    "Separator.separator": (("TSeparator",), (1024, 64)),
    "Button.button": (("TButton",), (128, 64)),
    "AccentButton.button": (("Accent.TButton",), (128, 64)),
    "Toolbutton.button": (("Toolbutton",), (128, 64)),
    "ToggleButton.button": (("Toggle.TButton",), (128, 64)),
    "Entry.field": (("TEntry",), (512, 64)),
    "Card.field": (("Card.TFrame",), (512, 128)),
}

# Remembers how sv-ttk creates each image element (its images, states and options), since ttk
# can't report that afterwards. Installed before sv-ttk loads; otherwise a pass-through.
_RECORD_ELEMENTS = r"""
namespace eval ::jsonview { variable elements; array set elements {} }
if {[info commands ::jsonview::ttk_style] eq ""} {
    rename ::ttk::style ::jsonview::ttk_style
    proc ::ttk::style {args} {
        if {[lindex $args 0] eq "element" && [lindex $args 1] eq "create" && [lindex $args 3] eq "image"} {
            set ::jsonview::elements([::jsonview::ttk_style theme use],[lindex $args 2]) [lrange $args 4 end]
        }
        tailcall ::jsonview::ttk_style {*}$args
    }
}
"""


def _border(spec: str, tk_: tk.Misc) -> tuple[int, int, int, int]:
    """A ttk -border value as (left, top, right, bottom)."""
    v = [int(x) for x in tk_.tk.splitlist(spec)]
    if len(v) == 1:
        return v[0], v[0], v[0], v[0]
    if len(v) == 2:
        return v[0], v[1], v[0], v[1]
    if len(v) == 3:
        return v[0], v[1], v[2], v[1]
    return v[0], v[1], v[2], v[3]


def swap_elements(layout: list, swaps: dict[str, str | None]) -> list:
    """A ttk layout with elements renamed (or dropped, for None), at any depth."""
    return [
        (swaps.get(name, name), {k: swap_elements(v, swaps) if k == "children" else v for k, v in opts.items()})
        for name, opts in layout
        if swaps.get(name, name) is not None
    ]


@dataclass(frozen=True, slots=True)
class Palette:
    dark: bool
    window: str
    field: str
    text: str
    muted: str
    accent: str
    error: str
    match: str
    disabled: str
    # popup menus: raised a step from the window, as on Windows 11
    menu: str
    menu_hover: str
    menu_border: str
    # one color per JSON value type, shared by the tree and the detail pane
    string: str
    number: str
    boolean: str
    null: str


_LIGHT = dict(
    muted="#616161", accent="#005fb8", error="#c42b1c", match="#fbe7a1", disabled="#a0a0a0",
    menu="#f9f9f9", menu_hover="#ebebeb", menu_border="#d1d1d1",
    string="#17794a", number="#1c5fb0", boolean="#8a3fb0", null="#7c7c7c",
)
_DARK = dict(
    muted="#a8a8a8", accent="#60cdff", error="#ff99a4", match="#5a4a1a", disabled="#7a7a7a",
    menu="#2b2b2b", menu_hover="#3d3d3d", menu_border="#484848",
    string="#7fd1a0", number="#8cb8ff", boolean="#d4a6f2", null="#8f8f8f",
)


class Fonts:
    def __init__(self, root: tk.Misc) -> None:
        families = set(tkfont.families(root))
        named = set(tkfont.names(root))

        def pick(name: str, fallback: str) -> tkfont.Font:
            return tkfont.nametofont(name if name in named else fallback, root=root)

        self.ui = pick("SunValleyBodyFont", "TkDefaultFont")
        self.strong = pick("SunValleyBodyStrongFont", "TkDefaultFont")
        self.caption = pick("SunValleyCaptionFont", "TkSmallCaptionFont")
        self.subtitle = pick("SunValleySubtitleFont", "TkHeadingFont")
        mono = next((f for f in MONO_FAMILIES if f in families), None)
        mono = mono or tkfont.nametofont("TkFixedFont", root=root).actual("family")
        self.mono = tkfont.Font(root=root, family=mono, size=10)
        self.display = tkfont.Font(root=root, family=mono, size=34)
        icon_family = next((f for f in ICON_FAMILIES if f in families), None)
        self.icon = tkfont.Font(root=root, family=icon_family, size=11) if icon_family else None
        self.glyph = tkfont.Font(root=root, family=icon_family, size=8) if icon_family else None  # menu marks


def _scale_pixel_fonts(root: tk.Misc) -> None:
    """sv-ttk defines its fonts in pixels, which don't grow with Windows display scaling.

    Convert them so text is the intended size at 125%, 150%, etc.
    """
    scale = root.winfo_fpixels("1i") / 96.0
    if abs(scale - 1.0) < 0.05 or getattr(root, "_jsonview_fonts_scaled", False):
        return
    for name in tkfont.names(root):
        if name.startswith("SunValley"):
            f = tkfont.nametofont(name, root=root)
            size = int(f.cget("size"))
            if size < 0:
                f.configure(size=round(size * scale))
    root._jsonview_fonts_scaled = True  # type: ignore[attr-defined]


class ThemeManager:
    """Owns the light/dark state for the whole process and tells every window when it changes."""

    def __init__(self, root: tk.Tk, mode: str = "system") -> None:
        self.root = root
        self.mode = mode if mode in ("system", "light", "dark") else "system"
        self.listeners: list[Callable[[Palette], None]] = []
        self._stopped = False
        self.arrows = sv_ttk is not None  # rows get an arrow image (see _install_tree_arrows)
        self._arrow_images: dict[str, tk.PhotoImage] = {}
        self._pretiled: dict[tuple[str, str, tuple[int, int]], tk.PhotoImage] = {}
        self._dark = self._resolve_dark()
        self._set_ttk_theme()
        _scale_pixel_fonts(root)
        self.fonts = Fonts(root)
        self.palette = self._build_palette()
        self._configure_styles()
        self._poll_system()

    def _resolve_dark(self) -> bool:
        if sv_ttk is None:
            return False
        return self.mode == "dark" or (self.mode == "system" and winapi.system_prefers_dark())

    def _set_ttk_theme(self) -> None:
        if sv_ttk is not None:
            if not hasattr(self.root, "_sv_ttk_loaded"):  # sv-ttk not loaded into this Tk yet
                self.root.tk.eval(_RECORD_ELEMENTS)
            sv_ttk.set_theme("dark" if self._dark else "light", self.root)
        else:
            style = ttk.Style(self.root)
            style.theme_use("vista" if "vista" in style.theme_names() else "clam")

    def _build_palette(self) -> Palette:
        style = ttk.Style(self.root)
        window = style.lookup(".", "background") or ("#1c1c1c" if self._dark else "#fafafa")
        field = style.lookup("Treeview", "fieldbackground") or window
        text = style.lookup(".", "foreground") or ("#fafafa" if self._dark else "#1c1c1c")
        return Palette(dark=self._dark, window=window, field=field, text=text, **(_DARK if self._dark else _LIGHT))

    def _configure_styles(self) -> None:
        """Custom styles live on the active ttk theme, so they're rebuilt after every switch."""
        p, f = self.palette, self.fonts
        style = ttk.Style(self.root)
        scale = self.root.winfo_fpixels("1i") / 96.0
        style.configure("Treeview", rowheight=f.ui.metrics("linespace") + round(10 * scale), font=f.ui,
                        indent=round(20 * scale))
        self._install_pretiled(style)
        self._install_tree_arrows(style)
        style.configure("Treeview.Heading", font=f.strong)
        style.configure("Muted.TLabel", foreground=p.muted)
        style.configure("Caption.TLabel", foreground=p.muted, font=f.caption)
        style.configure("Strong.TLabel", font=f.strong)
        style.configure("Subtitle.TLabel", font=f.subtitle)
        style.configure("Display.TLabel", foreground=p.number, font=f.display)
        style.configure("Link.TLabel", foreground=p.accent, font=f.ui)
        style.configure("Error.TLabel", foreground=p.error)
        style.configure("Code.TLabel", font=f.mono, foreground=p.text)
        style.configure("CodeCaret.TLabel", font=f.mono, foreground=p.error)
        style.configure("Placeholder.TEntry", foreground=p.muted)
        style.configure("Banner.TButton", background=p.match)  # so rounded corners blend in
        if f.icon is not None:
            style.configure("Icon.Toolbutton", font=f.icon)

    def _install_pretiled(self, style: ttk.Style) -> None:
        """Swap sv-ttk's tiled image elements for copies that need far fewer draws (see _PRETILED)."""
        if sv_ttk is None:
            return
        theme = style.theme_use()
        tkapp = self.root.tk
        existing = set(style.element_names())
        for element, (layouts, grow) in _PRETILED.items():
            new = f"JsonView.{element}"  # keeps the ".thumb" / ".trough" ending that ttk looks for
            if new not in existing:  # elements live per theme and can't be redefined
                try:
                    spec = tkapp.splitlist(tkapp.eval(f"set {{::jsonview::elements({theme},{element})}}"))
                except tk.TclError:
                    continue  # sv-ttk was loaded before we could watch it, or it has no such element
                images, options = tkapp.splitlist(spec[0]), [str(o) for o in spec[1:]]
                opts = dict(zip(options[::2], options[1::2]))
                border = _border(opts.get("-border", "0"), self.root)
                # An image element asks for its image's size, so keep asking for the original size
                base = str(images[0])
                for option, axis in (("-width", "width"), ("-height", "height")):
                    if option not in opts:
                        options += [option, str(tkapp.call("image", axis, base))]
                # Images sit at even positions; odd positions are the states they apply to
                images = [self._pretile(str(v), border, grow) if i % 2 == 0 else str(v)
                          for i, v in enumerate(images)]
                tkapp.call("ttk::style", "element", "create", new, "image", tuple(images), *options)
            for name in layouts:
                try:
                    layout = style.layout(name)
                except tk.TclError:
                    continue
                if layout:
                    style.layout(name, swap_elements(layout, {element: new}))

    def _pretile(self, src: str, border: tuple[int, int, int, int], grow: tuple[int, int]) -> str:
        """A copy of ``src`` whose middle is tiled out to at least ``grow``; the borders stay as they are.

        The middle grows in whole tiles, so the pattern is exactly what ttk would have drawn.
        """
        key = (src, f"{border}", grow)
        cached = self._pretiled.get(key)
        if cached is not None:
            return str(cached)
        call = self.root.tk.call
        w, h = int(call("image", "width", src)), int(call("image", "height", src))
        left, top, right, bottom = border
        mw, mh = w - left - right, h - top - bottom
        if mw <= 0 or mh <= 0:
            return src
        new_mw = max(mw, -(-grow[0] // mw) * mw)
        new_mh = max(mh, -(-grow[1] // mh) * mh)
        if (new_mw, new_mh) == (mw, mh):
            return src
        width, height = left + new_mw + right, top + new_mh + bottom
        image = self._pretiled[key] = tk.PhotoImage(master=self.root, width=width, height=height)
        cols = ((0, left, 0, left), (left, w - right, left, width - right), (w - right, w, width - right, width))
        rows = ((0, top, 0, top), (top, h - bottom, top, height - bottom), (h - bottom, h, height - bottom, height))
        for sx0, sx1, dx0, dx1 in cols:
            for sy0, sy1, dy0, dy1 in rows:
                if sx1 > sx0 and sy1 > sy0:  # -to with a bigger box than -from repeats the source to fill it
                    call(image, "copy", src, "-from", sx0, sy0, sx1, sy1, "-to", dx0, dy0, dx1, dy1,
                         "-compositingrule", "set")
        return str(image)

    def _install_tree_arrows(self, style: ttk.Style) -> None:
        """Draw the tree's expand arrows from item images that the tree sets itself.

        sv-ttk's arrow is an image element keyed on the ``user1`` (open) and ``user2`` (leaf) states,
        and Tk doesn't reliably report those per item: Tk 9 dropped them (TIP 714), and on some Windows
        Tk 8.6 builds (Python 3.13's 8.6.15) ``user1`` never shows up on open rows. Either way every
        arrow points right. So the item layout swaps sv-ttk's indicator for a plain image element
        that shows the row's own ``-image``, which JsonTree keeps in step with the open state.
        """
        if not self.arrows:
            return
        sprites = f"ttk::theme::sv_{'dark' if self._dark else 'light'}::I"
        call = self.root.tk.call
        plain = style.lookup("Treeview", "background") or self.palette.field
        selected = style.lookup("Treeview", "background", ("selected",)) or plain
        backgrounds = dict(zip(ARROW_VARIANTS, (plain, selected, self.palette.match)))
        for shape, sprite in ((ARROW_CLOSED, "right"), (ARROW_OPEN, "down"), (ARROW_NONE, None)):
            for variant, background in backgrounds.items():
                name = arrow_image(shape, variant)
                image = self._arrow_images.get(name)
                if image is None:
                    image = self._arrow_images[name] = tk.PhotoImage(
                        master=self.root, name=name, width=_ARROW_SIZE[0], height=_ARROW_SIZE[1])
                image.blank()
                image.put(background, to=(0, 0, *_ARROW_SIZE))  # opaque, so Tk can copy it as is
                if sprite:  # same images sv-ttk uses, centered like its 26 px wide indicator
                    src = self.root.tk.globalgetvar(f"{sprites}({sprite})")
                    w, h = int(call("image", "width", src)), int(call("image", "height", src))
                    # the default rule, "overlay", blends the arrow's soft edges onto the background
                    call(name, "copy", src, "-to", (_ARROW_SIZE[0] - w) // 2, (_ARROW_SIZE[1] - h) // 2)

        element = "JsonView.indicator"  # ends in "indicator", so Tk's click-to-toggle binding still works
        if element not in style.element_names():  # elements live per theme and can't be redefined
            self.root.tk.eval(f"ttk::style element create {element} from default image")
        # the row image is the arrow now, so don't draw it twice
        style.layout("Item", swap_elements(style.layout("Item"), {"Treeitem.indicator": element,
                                                                   "Treeitem.image": None}))

    def set_mode(self, mode: str) -> None:
        self.mode = mode
        self.refresh(force=True)

    def toggle(self) -> None:
        self.set_mode("light" if self._dark else "dark")

    def refresh(self, force: bool = False) -> None:
        dark = self._resolve_dark()
        if dark == self._dark and not force:
            return
        self._dark = dark
        self._set_ttk_theme()
        self.palette = self._build_palette()
        self._configure_styles()
        for listener in list(self.listeners):
            listener(self.palette)

    def _poll_system(self) -> None:
        """Follow Windows' app mode live while the theme is set to "system"."""
        if self._stopped:
            return
        if self.mode == "system":
            self.refresh()
        self.root.after(2000, self._poll_system)

    def stop(self) -> None:
        self._stopped = True
        self.listeners.clear()

    def style_window(self, window: tk.Misc) -> None:
        p = self.palette
        winapi.style_title_bar(window, dark=p.dark, caption=p.window)
