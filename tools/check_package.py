"""Verify the payload before retaining or publishing a hosted build."""
import hashlib
import zipfile
from pathlib import Path

from build_windows import APP, ROOT

package = ROOT / "dist/PrintDesk-2.0-Windows-x64.zip"
blocked = {".sqlite3", ".printdesk", ".csv", ".pdf", ".db", ".pyc", ".jpg", ".jpeg", ".tiff"}
with zipfile.ZipFile(package) as archive:
    expected = set(APP)
    for name in archive.namelist():
        path = Path(name)
        if not name.startswith("PrintDesk/") or ".." in path.parts or path.suffix.lower() in blocked:
            raise ValueError(f"Unexpected payload: {name}")
        data = archive.read(name)
        if not name.startswith("PrintDesk/runtime/"):
            expected.remove(path.name)
            if data != (ROOT / path.name).read_bytes():
                raise ValueError(f"Source mismatch: {name}")
        lower = data.lower()
        for marker in ("\\users\\admin", "d:\\docs\\", "d:\\projects\\"):
            if any(marker.encode(enc) in lower for enc in ("utf-8", "utf-16le")):
                raise ValueError(f"Local build path in {name}")
    if expected:
        raise ValueError(f"Missing files: {expected}")
print("Verified ZIP SHA256", hashlib.sha256(package.read_bytes()).hexdigest())
