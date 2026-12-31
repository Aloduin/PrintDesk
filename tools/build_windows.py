"""Build a standalone ZIP from a clean Windows CPython 3.11 environment."""
from pathlib import Path
import sys
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]
BASE = Path(sys.base_prefix)
SITE = Path(sys.prefix) / "Lib/site-packages"
APP = ("app.py", "core.py", "registry.py", "people.py", "export.py",
       "Start.cmd", "Export.cmd", "layouts.json", "使用说明.txt")
LIBS = ("PIL", "cv2", "numpy", "numpy.libs", "pypdfium2", "pypdfium2_cfg", "pypdfium2_raw")


def add(zipfile, source, target):
    if not source.exists():
        raise FileNotFoundError(source)
    if source.is_file():
        zipfile.write(source, Path("PrintDesk") / target)
        return
    for child in source.iterdir():
        if child.name in ("__pycache__", "site-packages", "tests", "test"):
            continue
        if child.suffix.lower() in (".pyc", ".pdf", ".printdesk", ".sqlite3", ".db"):
            continue
        if not child.is_symlink():
            add(zipfile, child, target / child.name)


def main():
    if sys.platform != "win32" or sys.version_info[:2] != (3, 11) or sys.maxsize < 2**32:
        raise SystemExit("Use Windows x64 with CPython 3.11")
    dest = ROOT / "dist/PrintDesk-2.0-Windows-x64.zip"
    dest.parent.mkdir(exist_ok=True)
    tmp = dest.with_suffix(".partial")
    with ZipFile(tmp, "w", ZIP_DEFLATED, compresslevel=3) as out:
        for name in APP:
            add(out, ROOT / name, Path(name))
        for name in ("Lib", "DLLs", "tcl", "LICENSE.txt", "python.exe", "pythonw.exe"):
            add(out, BASE / name, Path("runtime") / name)
        for dll in BASE.glob("*.dll"):
            add(out, dll, Path("runtime") / dll.name)
        for name in LIBS:
            add(out, SITE / name, Path("runtime/Lib/site-packages") / name)
        for meta in SITE.glob("*.dist-info"):
            if meta.name.lower().startswith(("numpy-", "pillow-", "opencv_python_headless-", "pypdfium2-")):
                add(out, meta, Path("runtime/Lib/site-packages") / meta.name)
    tmp.replace(dest)
    print(dest)


if __name__ == "__main__":
    main()
