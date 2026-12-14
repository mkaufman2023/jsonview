"""Timing check for startup and scrolling. Run it with:  python tests/perf.py [FILE]

It opens a window for a few seconds, then prints how long each step took:
building the window, opening a file, the first full paint, and how long the
tree takes to redraw for each scroll step and each Down-arrow press. With no
FILE it uses samples/ahu_points.json and a generated file with 50,000 items.
Settings go to a temporary folder, never your real ones.
"""
import json
import os
import pathlib
import shutil
import statistics
import sys
import tempfile
import time

T_START = time.perf_counter()
TMP = pathlib.Path(tempfile.mkdtemp(prefix="jsonview-perf-"))
os.environ["JSONVIEW_NO_DND"] = "1"
os.environ["APPDATA"] = str(TMP / "appdata")
os.environ["XDG_CONFIG_HOME"] = str(TMP / "appdata")
ROOT = pathlib.Path(__file__).resolve().parent.parent

from jsonview.settings import Settings
from jsonview.ui import app as A

T_IMPORTED = time.perf_counter()


def ms(seconds: float) -> str:
    return f"{seconds * 1000:7.1f} ms"


def summary(samples: list[float]) -> str:
    samples = sorted(samples)
    p90 = samples[max(0, -(-len(samples) * 9 // 10) - 1)]
    return f"median {ms(statistics.median(samples))}, 90% under {ms(p90)}, worst {ms(samples[-1])}"


def settle(root, seconds: float = 0.0) -> None:
    end = time.perf_counter() + seconds
    root.update()
    while time.perf_counter() < end:
        root.update()
        time.sleep(0.005)


def main() -> None:
    big = TMP / "big.json"
    big.write_text(json.dumps([
        {"id": i, "name": f"point-{i}", "value": i * 0.5, "units": "°F", "ok": i % 3 == 0,
         "tags": ["ahu", "sat"], "meta": {"site": "UNMC", "floor": i % 9}}
        for i in range(50_000)
    ]))
    files = [pathlib.Path(a) for a in sys.argv[1:]] or [ROOT / "samples" / "ahu_points.json", big]

    print(f"Python {sys.version.split()[0]}, Tk {A.tk.Tcl().eval('info patchlevel')}")
    print(f"imports                    {ms(T_IMPORTED - T_START)}")

    # --- startup, in the same order as app.run() --------------------------------
    t0 = time.perf_counter()
    root, dnd = A.create_root()
    root.withdraw()
    t1 = time.perf_counter()
    session = A.Session(root, Settings.load(), dnd, theme="light")
    t2 = time.perf_counter()
    w = A.ViewerWindow(root, session, is_main=True)
    w.restore_layout()
    t3 = time.perf_counter()
    if hasattr(w, "show_first_time"):
        w.open_path(files[0])
        w.show_first_time()
    else:
        _old_show(root, session, w, files[0])
    t4 = time.perf_counter()
    root.update()
    t5 = time.perf_counter()
    print(f"create Tk                  {ms(t1 - t0)}")
    print(f"theme setup                {ms(t2 - t1)}")
    print(f"build window               {ms(t3 - t2)}")
    print(f"open file and show window  {ms(t4 - t3)}")
    print(f"first full paint           {ms(t5 - t4)}")
    print(f"startup total              {ms(t5 - T_START)}")
    settle(root, 0.5)

    tv = w.tree.tv
    for path in files:
        t0 = time.perf_counter()
        w.open_path(path)
        root.update()
        print(f"\n{path.name}: opened and drawn in {ms(time.perf_counter() - t0)}")
        # Fill the view: expand rows until there are a few screens' worth
        stack = list(tv.get_children(""))
        while stack and len(w.tree._rows) < 600:
            iid = stack.pop(0)
            if w.tree.has_children(iid):
                w.tree.toggle(iid)
                stack.extend(tv.get_children(iid))
        tv.yview_moveto(0)
        settle(root, 0.3)

        steps = []
        for i in range(120):
            t0 = time.perf_counter()
            tv.yview_scroll(1 if i < 60 else -1, "units")
            root.update_idletasks()
            steps.append(time.perf_counter() - t0)
        print(f"  scroll one row         {summary(steps)}")

        steps = []
        for i in range(40):
            t0 = time.perf_counter()
            tv.yview_scroll(3 if i < 20 else -3, "units")
            root.update_idletasks()
            steps.append(time.perf_counter() - t0)
        print(f"  scroll three rows      {summary(steps)}")

        first = tv.get_children("")[0]
        w.tree.select(first)
        tv.focus_set()
        settle(root, 0.3)
        steps = []
        for _ in range(40):
            t0 = time.perf_counter()
            tv.event_generate("<Down>")
            root.update_idletasks()
            steps.append(time.perf_counter() - t0)
        print(f"  Down arrow             {summary(steps)}")
        settle(root, 0.2)

        # The details pane on the biggest top-level values: how long until it shows something,
        # and until all of it is in (the rest is added in the background, between other events)
        shown, complete = [], []
        for iid in list(tv.get_children(""))[:30]:
            if not w.tree.has_children(iid):
                continue
            w.tree.select(iid)
            settle(root, 0.05)
            t0 = time.perf_counter()
            w._render_detail()
            root.update_idletasks()
            shown.append(time.perf_counter() - t0)
            while getattr(w.detail, "_fill_job", None):
                root.update()
            complete.append(time.perf_counter() - t0)
        if shown:
            print(f"  details, first screen  {summary(shown)}")
            print(f"  details, all of it     {summary(complete)}")


    session.quit()


def _old_show(root, session, w, source) -> None:
    """Startup order of jsonview 0.2.0's app.run(), for comparing against older code."""
    root.deiconify()
    root.update_idletasks()
    session.theme.style_window(root)
    w.open_path(source)


if __name__ == "__main__":
    try:
        main()
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
