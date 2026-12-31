"""Integration checks using only generated geometric shapes in a temporary folder."""
import csv
import json
import subprocess
import sys
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch

from PIL import Image, ImageDraw

from core import Project, check_boxes, digest, template


class Workflow(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.pdf = self.folder / "示例.pdf"
        im = Image.new("RGB", (600, 900), "white")
        ImageDraw.Draw(im).rectangle((80, 80, 200, 200), fill="blue")
        im.save(self.pdf, "PDF", resolution=200, save_all=True, append_images=[im, im])
        self.project = Project(self.folder / "批次.printdesk")
        self.assertEqual(self.project.add(self.pdf), 3)

    def export(self, project):
        folder, count = project.export(self.folder)
        with (folder / "manifest.csv").open(encoding="utf-8-sig") as stream:
            rows = list(csv.DictReader(stream))
        self.assertEqual(len(rows), count)
        snapshot = json.loads((folder / "annotations.json").read_text(encoding="utf8"))
        owners = {p["scan_id"]: p["subject_id"] for p in snapshot["pages"]}
        for row in rows:
            self.assertEqual(row["subject_id"], owners[row["scan_id"]] or "")
            for key in ("batch_id", "card_id", "scan_id", "sample_id"):
                self.assertEqual(uuid.UUID(row[key]).version, 4)
            self.assertEqual(row["file"], "images/" + row["sample_id"] + ".png")
            self.assertEqual(digest(folder / row["file"]), row["sha256"])
        return rows

    def test_export_rescan_and_cross_batch(self):
        pr = self.project
        self.assertEqual(pr.add(self.pdf), 0)
        a, b, c = pr.pages
        c["card"] = a["card"]
        for p in pr.pages:
            p.update(status="done", boxes=[dict(rect=[80, 80, 180, 180],
                                                label="R1", quality="待评估")])
        before = self.export(pr)
        self.assertFalse(any(r["subject_id"] for r in before))
        self.assertEqual(before[0]["impression_id"], before[2]["impression_id"])
        self.assertEqual(len({r["sample_id"] for r in before}), 3)
        db = pr.db
        one, two = db.create(), db.create()
        db.assign(a["card_id"], one)
        db.assign(b["card_id"], one)
        self.assertEqual(db.people()[0][2], 2)
        other = self.folder / "second"
        other.mkdir()
        second = Project(other / "two.printdesk", db.path)
        second.add(self.pdf)
        page = second.pages[0]
        self.assertNotEqual(page["card_id"], a["card_id"])
        page.update(status="done", boxes=template(0, (600, 900)))
        db.assign(page["card_id"], one)
        db.assign(b["card_id"], None)
        db.assign(b["card_id"], two)
        db.merge(one, two)
        with self.assertRaises(ValueError):
            db.assign(page["card_id"], one)
        self.assertEqual(db.people(), [("P000002", two, 3)])
        self.assertTrue(all(r["subject_id"] == two for r in self.export(second)))
        a["boxes"][0]["rect"][0] += 1
        pr.save()
        after = self.export(Project(pr.path))
        self.assertEqual([r["file"] for r in before], [r["file"] for r in after])
        self.assertEqual({r["subject_id"] for r in after}, {two})
        self.assertEqual(sum(h[1] == "合并转移" for h in db.history()), 2)
        db.reactivate(one)
        self.assertEqual(db.people()[0], ("P000001", one, 0))

    def test_legacy_migration_and_missing_registry(self):
        legacy = self.folder / "old.printdesk"
        legacy.write_text(json.dumps(dict(format="PrintDesk1", batch="old",
            files=self.project.data["files"], current=0, pages=[
                dict(fid=0, page=1, card="A", status="todo", boxes=[], color=False)
            ])), encoding="utf8")
        checksum = digest(legacy)
        pr = Project(legacy)
        self.assertNotEqual(pr.path, legacy)
        self.assertEqual(digest(legacy), checksum)
        self.assertEqual(pr.data, Project(legacy).data)
        pr.db.path.rename(self.folder / "moved.sqlite3")
        with self.assertRaises(ValueError):
            Project(pr.path)
        self.assertFalse(pr.db.path.exists())

    def test_validation_and_cli(self):
        pr = self.project
        page = pr.pages[0]
        image, dpi, _ = pr.read(page)
        self.assertEqual(dpi, 200)
        boxes = template(0, image.size)
        check_boxes(boxes, image.size)
        with self.assertRaises(ValueError):
            check_boxes(boxes + boxes, image.size)
        with self.assertRaises(ValueError):
            pr.export(self.folder)
        page.update(status="done", boxes=boxes)
        pr.save()
        cli = Path(__file__).resolve().parents[1] / "export.py"
        result = subprocess.run([sys.executable, "-I", str(cli), str(pr.path), str(self.folder)],
                       check=True, stdout=subprocess.PIPE)
        self.assertIn("导出中", result.stdout.decode("utf8"))
        self.assertEqual(len(list(self.folder.glob("dataset_*/images/*.png"))), 14)
        self.pdf.write_bytes(b"changed")
        with self.assertRaises(ValueError):
            pr.read(page)

    @unittest.skipUnless(sys.platform == "win32", "Windows desktop")
    def test_editor(self):
        from app import App, tk
        root = tk.Tk()
        self.addCleanup(root.destroy)
        root.withdraw()
        ui = App(root)
        ui.load(self.project.path)
        ui.preset()
        ui.pick(0)
        ui.delete()
        ui.undo()
        self.assertEqual(len(ui.p["boxes"]), 14)
        dialog = ui.people()
        with patch("people.mb.askyesno", return_value=True):
            dialog.create()
            self.assertIsNotNone(dialog.sid)
            dialog.unlink()
            self.assertIsNone(dialog.sid)
