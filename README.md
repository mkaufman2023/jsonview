# jsonview

A fast, searchable JSON viewer for Windows 11, built on tkinter with the
Windows 11 (Sun Valley) theme. A rewrite of the idea behind `PyJSONViewer`.

## Setup

1. Check that your Python has tkinter. A small test window should open:

    ```bash
    python -c "import tkinter; tkinter._test()"
    ```

    If you get `ModuleNotFoundError: No module named 'tkinter'`, rerun the
    Python installer, choose **Modify**, and check **tcl/tk and IDLE**.

2. Install it in editable mode from this folder, so your code changes apply immediately without reinstalling:

    ```bash
    python -m pip install -e .
    ```

    This installs `sv-ttk` (theme) and `tkinterdnd2` (drag and drop), and
    creates `jsonview.exe` in your Python `Scripts` folder.

3. Run it:

    ```bash
    jsonview                       # empty window
    jsonview points.json           # open a file
    jsonview points.json --theme dark         # this time only; your saved theme is unchanged
    curl.exe -s URL | python -m jsonview -    # read from standard input
    ```

    `jsonview.exe` starts without a console window. Use `python -m jsonview`
    when you want to see error output in the terminal.

    Piping works best from Command Prompt or PowerShell 7.4+. Windows
    PowerShell 5.1 re-encodes text passed between programs and turns
    characters like `°` into `?`; there, save to a file first.

To open `.json` files by double-clicking: right-click a `.json` file, choose
**Open with > Choose another app**, and browse to `jsonview.exe`
(`where jsonview` in a terminal prints its location).

## From Python

```python
import jsonview

jsonview.view(data)                 # any dict or list
jsonview.view("export.json")        # a file path
jsonview.view(requests.get(url))    # anything with a .json() method
jsonview.view('{"a": [1, 2]}')      # JSON text
```

`view()` blocks until the window closes. It works well at the end of a
script or from the REPL while you're exploring an API.

## What it does

- Opens files, clipboard text, standard input, and dropped files (drop
    several to get one window each). Handles UTF-8, UTF-8 with BOM, UTF-16
    (what Windows PowerShell 5.1 writes) and Windows-1252, plus JSON Lines.
- Shows `true`, `false` and `null` as JSON, colors values by type, and puts
    each value beside its key.
- Loads lazily: rows exist only once their parent is expanded, and
    containers with more than 1,000 children are split into ranges, so a
    200,000-item array opens instantly. Nothing is ever cut off.
- Searches keys and values across the whole document, including parts you
    haven't expanded. Supports match case and regular expressions, highlights
    matches, shows "3 of 17", and steps through them with F3 / Shift+F3.
- The details pane shows the selected value in full with its JSONPath:
    long strings wrapped, containers pretty-printed and syntax colored. Very
    long single lines (base64 blobs, for example) are shortened there to keep
    scrolling smooth; Copy value always copies everything. Links
    get an "Open link" button; strings that contain JSON (common in API
    payloads) get "Open as JSON", which opens them in a new window.
- Copy the value, key, or path as JSONPath, Python (`data["a"][0]`) or JSON
    Pointer. Right-click any row for everything available.
- F5 reloads and keeps what you had expanded and selected. **File > Reload
    when the file changes** watches the file, which is handy while you edit it
    or while a script rewrites it. If a save leaves the file broken, the last
    good version stays on screen with a banner saying what's wrong, and it
    reloads as soon as the file is fixed.
- Pasting text that isn't JSON while a document is open shows a banner
    instead of replacing the document.
- Parse errors show the exact line and column with the offending text.
- Follows Windows' light or dark mode (or pick one in **View > Theme**),
    including the title bar and menus. It's DPI-aware, so text stays sharp
    at 125% or 150% display scaling instead of being blurrily stretched.
- Remembers window size and position, the details pane width, recent files,
    and preferences in `%APPDATA%\jsonview\settings.json`. Several open
    copies of the app share recent files rather than overwriting each other's.
- Windows opened with Ctrl+N, drag and drop, or "Open as JSON" stay open if
    you close the first window; the app exits when the last window closes.

Press F1 in the app for all keyboard shortcuts.

## Project layout

```bash
src/jsonview/
    core/            No tkinter here; everything is unit-tested
        loader.py      Reading files and text, encodings, JSON Lines, error context
        model.py       Value kinds, rows, and splitting big containers into ranges
        formatting.py  Previews, descriptions, pretty-printing, clipboard text
        paths.py       JSONPath, Python and JSON Pointer paths
        search.py      Search over the data in document order
    ui/
        app.py         The window: menus, toolbar, search, open/reload, copy
        tree.py        The lazy tree widget
        detail.py      The details pane
        menus.py       Menu bar, dropdowns and right-click menus, drawn in the theme's colors
        theme.py       sv-ttk setup, colors, fonts, styles
        winapi.py      DPI awareness, dark title bar, taskbar icon
        widgets.py     Tooltip and placeholder entry
        dialogs.py     Shortcuts and About
    settings.py      Saved preferences
    api.py, cli.py   jsonview.view() and the command line
```

New features usually start in `core/` (with a test) and then get a menu item
or button in `ui/app.py`.

## Tests

```bash
python -m pip install -e ".[dev]"
python -m pytest                 # core logic, under a second
python tests\gui_smoke.py        # drives the real window for about 30 s
python tests\perf.py [FILE]      # times startup, scrolling and the details pane
```

The smoke test opens windows on screen, exercises every feature, and uses a
temporary settings folder so it never touches yours. The timing script does the
same, with the sample file and a generated 50,000 item file unless you pass your own.

## Known limitations

- The menus are drawn by the app rather than Windows, so they follow the
    theme. (Windows draws native menu bars light, and draws submenu arrows
    black even on a dark menu.) The trade-off: screen readers don't announce
    them the way they do native menus.
- sv-ttk draws checkboxes and button corners from fixed-size images, so at
    high display scaling those details are a little small. Text scales correctly.
- Parsing happens on the UI thread. An 11 MB file opened in about 0.2 s in
    testing, but a several-hundred-MB file will freeze the window while it parses.
- Like Python's `json` module, duplicate keys keep only the last value.
- `JSONVIEW_NO_DND=1` turns drag and drop off, in case tkinterdnd2 ever
    misbehaves.
