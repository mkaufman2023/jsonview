"""The right-hand pane: the selected value in full, with its path."""

from __future__ import annotations

import re
import time
import tkinter as tk
from bisect import bisect_left
from collections.abc import Callable, Mapping
from itertools import islice
from tkinter import ttk
from typing import Any

from ..core import formatting as fmt
from ..core.model import Bucket, Entry, Kind, Row, resolve
from ..core.paths import to_jsonpath
from .menus import Menu
from .theme import Palette, ThemeManager
from .tree import autohide

TEXT_LIMIT = 200_000  # characters rendered; Copy value always gets the full text
# A big value's first screens show at once; the rest is added in short steps, so arrowing
# through big objects never waits for 200,000 characters to be formatted and colored.
FIRST_CHARS = 10_000
STEP_CHARS = 5_000
STEP_SECONDS = 0.012
# Tk's text widget slows to a crawl on extremely long lines, so lines are shortened for display.
LINE_LIMITS = {"json": 2_000, "string": 10_000, "note": 10_000}
# Tk 8.6 stores characters outside the Basic Multilingual Plane (emoji) as two positions.
_ASTRAL = re.compile("[\U00010000-\U0010FFFF]") if tk.TkVersion < 9 else None

_TOKEN = re.compile(
    r'(?P<str>"(?:[^"\\]|\\.)*")(?P<colon>\s*:)?'
    r"|(?P<number>-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?|NaN|-?Infinity)"
    r"|(?P<boolean>\btrue\b|\bfalse\b)"
    r"|(?P<null>\bnull\b)"
    r"|(?P<punct>[{}\[\],:])"
)


class DetailPane(ttk.Frame):
    def __init__(
        self,
        master: tk.Misc,
        theme: ThemeManager,
        *,
        on_open_url: Callable[[str], None],
        on_open_embedded: Callable[[Any, Entry], None],
    ) -> None:
        super().__init__(master)
        self.theme = theme
        self.on_open_url = on_open_url
        self.on_open_embedded = on_open_embedded
        self._row: Row | None = None
        self._embedded: Any = None
        self._mode = "note"
        self._colors = {"json": "", "string": "", "note": ""}  # text color per mode, set by apply_palette
        self._shortened = False
        self._fill_job: str | None = None
        self._fill_token = 0

        header = ttk.Frame(self, padding=(12, 10, 12, 6))
        header.grid(row=0, column=0, columnspan=2, sticky="ew")
        header.columnconfigure(0, weight=1)
        self.path_var = tk.StringVar()
        self.path_entry = ttk.Entry(header, textvariable=self.path_var, state="readonly", font=theme.fonts.mono)
        self.path_entry.grid(row=0, column=0, columnspan=3, sticky="ew")
        self.meta = ttk.Label(header, style="Muted.TLabel")
        self.meta.grid(row=1, column=0, sticky="w", pady=(8, 0))
        self.link_button = ttk.Button(header, text="Open link", command=self._open_link)
        self.embedded_button = ttk.Button(header, text="Open as JSON", command=self._open_embedded)

        self.text = tk.Text(
            self, wrap="none", state="disabled", relief="flat", borderwidth=0,
            highlightthickness=0, padx=14, pady=10, undo=False, font=theme.fonts.mono,
            cursor="xterm", spacing1=1, spacing3=1,
        )
        ysb = ttk.Scrollbar(self, orient="vertical", command=self.text.yview)
        xsb = ttk.Scrollbar(self, orient="horizontal", command=self.text.xview)
        self.text.configure(yscrollcommand=autohide(ysb), xscrollcommand=autohide(xsb))
        self.text.grid(row=1, column=0, sticky="nsew")
        ysb.grid(row=1, column=1, sticky="ns")
        xsb.grid(row=2, column=0, sticky="ew")
        self.rowconfigure(1, weight=1)
        self.columnconfigure(0, weight=1)

        self.text.bind("<Control-a>", self._select_all)
        self.text.bind("<Control-A>", self._select_all)
        self.text.bind("<Button-3>", self._context_menu)
        self._menu: Menu | None = None
        self.show(None)

    # --- content ---------------------------------------------------------------

    def show(self, row: Row | None, data: Any = None) -> None:
        self._stop_filling()
        self._row = row
        self._embedded = None
        self.link_button.grid_remove()
        self.embedded_button.grid_remove()
        if row is None:
            self.path_var.set("")
            self.meta.configure(text="")
            self._set_text("Select a row to see its full value and path.", mode="note")
            return
        if isinstance(row, Bucket):
            self._show_bucket(row, data)
            return
        self.path_var.set(to_jsonpath(row.path))
        self.meta.configure(text=fmt.describe(row.value, row.kind))
        if row.kind is Kind.STRING:
            self._set_text(row.value[:TEXT_LIMIT], mode="string", truncated=len(row.value) > TEXT_LIMIT)
            if fmt.is_url(row.value):
                self.link_button.grid(row=1, column=1, sticky="e", pady=(8, 0), padx=(8, 0))
            self._embedded = fmt.parse_embedded_json(row.value)
            if self._embedded is not None:
                self.embedded_button.grid(row=1, column=2, sticky="e", pady=(8, 0), padx=(8, 0))
        else:
            self._show_json(row.value)

    def _show_bucket(self, bucket: Bucket, data: Any) -> None:
        container = resolve(data, bucket.path)
        self.path_var.set(to_jsonpath(bucket.path))
        noun = "keys" if isinstance(container, Mapping) else "items"
        self.meta.configure(
            text=f"{noun.capitalize()} {bucket.start:,} to {bucket.stop - 1:,} of {len(container):,}"
        )
        if isinstance(container, Mapping):
            subset: Any = dict(islice(container.items(), bucket.start, bucket.stop))
        else:
            subset = container[bucket.start : bucket.stop]
        self._show_json(subset)

    def _show_json(self, value: Any) -> None:
        stream = fmt.JsonStream(value, TEXT_LIMIT)
        try:
            first = stream.read(FIRST_CHARS)
        except RecursionError:
            self._too_deep()
            return
        except (TypeError, ValueError):  # keys JSON can't represent: to_json_limited falls back to pprint
            self._show_fallback(value)
            return
        self._begin_text("json")
        self._append_text(first)
        if stream.done:
            self._finish_text(stream.truncated)
        else:
            self._fill_job = self.after_idle(self._fill, self._fill_token, stream, value)

    def _fill(self, token: int, stream: fmt.JsonStream, value: Any) -> None:
        """Add the next part of a big value, for a few milliseconds at a time."""
        self._fill_job = None
        if token != self._fill_token or not self.winfo_exists():
            return
        deadline = time.perf_counter() + STEP_SECONDS
        try:
            while not stream.done and time.perf_counter() < deadline:
                self._append_text(stream.read(STEP_CHARS))
        except RecursionError:
            self._too_deep()
            return
        except (TypeError, ValueError):
            self._show_fallback(value)
            return
        if stream.done:
            self._finish_text(stream.truncated)
        else:
            self._fill_job = self.after(1, self._fill, token, stream, value)

    def stop(self) -> None:
        """Stop adding to a big value in the background (the window is closing)."""
        self._stop_filling()

    def _stop_filling(self) -> None:
        self._fill_token += 1
        if self._fill_job is not None:
            self.after_cancel(self._fill_job)
            self._fill_job = None

    def _too_deep(self) -> None:
        self._set_text("This value is nested too deeply to show here. Expand it in the tree instead.", mode="note")

    def _show_fallback(self, value: Any) -> None:
        try:
            text, truncated = fmt.to_json_limited(value, TEXT_LIMIT)
        except RecursionError:
            self._too_deep()
            return
        self._set_text(text, mode="json", truncated=truncated)

    @staticmethod
    def _shorten_lines(content: str, limit: int) -> tuple[str, bool]:
        if len(content) <= limit:
            return content, False
        lines = content.split("\n")
        shortened = False
        for i, line in enumerate(lines):
            if len(line) > limit:
                lines[i] = line[:limit] + " …"
                shortened = True
        return ("\n".join(lines), True) if shortened else (content, False)

    def _set_text(self, content: str, *, mode: str, truncated: bool = False) -> None:
        self._stop_filling()
        self._begin_text(mode)
        self._append_text(content)
        self._finish_text(truncated)

    def _begin_text(self, mode: str) -> None:
        t = self.text
        self._mode = mode
        self._shortened = False
        t.configure(state="normal", wrap="none" if mode == "json" else "word")
        if self._colors[mode]:
            t.configure(foreground=self._colors[mode])
        t.delete("1.0", "end")
        t.configure(state="disabled")
        t.yview_moveto(0)
        t.xview_moveto(0)

    def _append_text(self, content: str) -> None:
        """Add text at the end; pieces of JSON start on a new line (see JsonStream)."""
        if not content:
            return
        t = self.text
        content, shortened = self._shorten_lines(content, LINE_LIMITS[self._mode])
        self._shortened = self._shortened or shortened
        first_line = int(t.index("end-1c").split(".")[0])
        t.configure(state="normal")
        t.insert("end-1c", content, ("note",) if self._mode == "note" else ())
        if self._mode == "json":
            self._highlight(content, first_line)
        t.configure(state="disabled")

    def _finish_text(self, truncated: bool) -> None:
        notes = []
        if self._shortened:
            notes.append("Very long lines are shortened here.")
        if truncated:
            notes.append(f"Showing the first {TEXT_LIMIT:,} characters.")
        if notes:
            t = self.text
            t.configure(state="normal")
            t.insert("end", "\n\n" + " ".join(notes) + " Copy value copies all of it.", ("note",))
            t.configure(state="disabled")

    def _highlight(self, content: str, first_line: int = 1) -> None:
        # Every tagged range makes the text slower to replace later, so punctuation (the most
        # common token) isn't tagged: in JSON mode the pane's own text color is the punctuation color.
        ranges: dict[str, list[str]] = {k: [] for k in ("key", "string", "number", "boolean", "null")}
        for lineno, line in enumerate(content.split("\n"), start=first_line):
            astral = [m.start() for m in _ASTRAL.finditer(line)] if _ASTRAL else []

            def col(i: int) -> str:  # a Python string index as a Tk text index
                return f"{lineno}.{i + bisect_left(astral, i) if astral else i}"

            for m in _TOKEN.finditer(line):
                if m.group("str") is not None:
                    tag = "key" if m.group("colon") else "string"
                    ranges[tag] += (col(m.start("str")), col(m.end("str")))
                elif m.lastgroup != "punct":  # punctuation is the pane's own text color in JSON mode
                    ranges[m.lastgroup] += (col(m.start()), col(m.end()))
        for tag, idx in ranges.items():
            for i in range(0, len(idx), 2000):  # Tcl copes with long arg lists, but keep calls modest
                self.text.tag_add(tag, *idx[i : i + 2000])

    # --- actions ---------------------------------------------------------------

    def _open_link(self) -> None:
        if isinstance(self._row, Entry):
            self.on_open_url(self._row.value)

    def _open_embedded(self) -> None:
        if self._embedded is not None and isinstance(self._row, Entry):
            self.on_open_embedded(self._embedded, self._row)

    def _select_all(self, _event=None) -> str:
        self.text.tag_add("sel", "1.0", "end-1c")
        return "break"

    def _context_menu(self, event) -> None:
        if self._menu is not None:
            self._menu.destroy()
        self._menu = menu = Menu(self, self.theme)
        has_sel = bool(self.text.tag_ranges("sel"))
        menu.add_command(label="Copy", accelerator="Ctrl+C", state="normal" if has_sel else "disabled",
                         command=lambda: self.text.event_generate("<<Copy>>"))
        menu.add_command(label="Select all", accelerator="Ctrl+A", command=self._select_all)
        menu.popup(event.x_root, event.y_root)

    # --- theme -------------------------------------------------------------------

    def apply_palette(self, p: Palette) -> None:
        f = self.theme.fonts
        self._colors = {"json": p.muted, "string": p.text, "note": p.text}
        self.text.configure(
            background=p.field, foreground=self._colors[self._mode], insertbackground=p.text,
            selectbackground=p.accent, selectforeground=p.field, inactiveselectbackground=p.muted,
        )
        self.text.tag_configure("key", foreground=p.text)
        self.text.tag_configure("string", foreground=p.string)
        self.text.tag_configure("number", foreground=p.number)
        self.text.tag_configure("boolean", foreground=p.boolean)
        self.text.tag_configure("null", foreground=p.null)
        self.text.tag_configure("note", foreground=p.muted, font=f.ui)
        self.text.tag_raise("sel")
