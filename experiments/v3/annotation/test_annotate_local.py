"""Tests for the local annotation CSV operations using synthetic records."""

import csv
import http.client
import json
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

from experiments.v3.annotation import annotate_local


class LocalAnnotationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.annotator_1 = Path(self.temp_dir.name) / "annotator_1.csv"
        self.annotator_2 = Path(self.temp_dir.name) / "annotator_2.csv"
        self.columns = ["id", "text", "label", "note"]
        self._write(self.annotator_1, [{"id": "dev1", "text": "Synthetic message one", "label": "", "note": "keep this note"}])
        self._write(self.annotator_2, [{"id": "dev1", "text": "Synthetic message one", "label": "fear", "note": "other annotator note"}])
        self.paths_patch = patch.dict(
            annotate_local.ANNOTATOR_FILES,
            {"1": self.annotator_1, "2": self.annotator_2},
        )
        self.paths_patch.start()
        self.addCleanup(self.paths_patch.stop)

    def _write(self, path: Path, rows: list[dict[str, str]]) -> None:
        with path.open("w", encoding="utf-8", newline="") as csv_file:
            writer = csv.DictWriter(csv_file, fieldnames=self.columns)
            writer.writeheader()
            writer.writerows(rows)

    def _read(self, path: Path) -> list[dict[str, str]]:
        with path.open("r", encoding="utf-8", newline="") as csv_file:
            return list(csv.DictReader(csv_file))

    def test_public_rows_only_returns_selected_sheet_fields(self) -> None:
        self.assertEqual(
            annotate_local.public_rows("1"),
            [{"id": "dev1", "text": "Synthetic message one", "label": ""}],
        )

    def test_save_updates_selected_label_and_preserves_other_fields(self) -> None:
        annotate_local.save_label("1", "dev1", "joy")

        rows = self._read(self.annotator_1)
        self.assertEqual(rows[0], {"id": "dev1", "text": "Synthetic message one", "label": "joy", "note": "keep this note"})
        self.assertEqual(self._read(self.annotator_2)[0]["label"], "fear")

    def test_correction_replaces_existing_label(self) -> None:
        annotate_local.save_label("2", "dev1", "unclear")

        self.assertEqual(self._read(self.annotator_2)[0]["label"], "unclear")

    def test_invalid_label_and_unknown_id_do_not_change_csv(self) -> None:
        original = self.annotator_1.read_bytes()

        with self.assertRaises(ValueError):
            annotate_local.save_label("1", "dev1", "happiness")
        with self.assertRaises(ValueError):
            annotate_local.save_label("1", "missing", "joy")

        self.assertEqual(self.annotator_1.read_bytes(), original)

    def test_local_api_reads_and_writes_only_selected_annotator(self) -> None:
        server = ThreadingHTTPServer(("127.0.0.1", 0), annotate_local.AnnotationHandler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        self.addCleanup(thread.join, 2)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        thread.start()

        connection = http.client.HTTPConnection("127.0.0.1", server.server_port)
        self.addCleanup(connection.close)
        connection.request("GET", "/api/annotator/1")
        response = connection.getresponse()
        rows = json.loads(response.read())

        self.assertEqual(response.status, 200)
        self.assertEqual(rows, [{"id": "dev1", "text": "Synthetic message one", "label": ""}])
        connection.request(
            "POST",
            "/api/annotator/1/save",
            body=json.dumps({"id": "dev1", "label": "joy"}),
            headers={"Content-Type": "application/json"},
        )
        save_response = connection.getresponse()
        self.assertEqual(save_response.status, 200)
        self.assertEqual(self._read(self.annotator_1)[0]["label"], "joy")
        self.assertEqual(self._read(self.annotator_2)[0]["label"], "fear")


if __name__ == "__main__":
    unittest.main()
