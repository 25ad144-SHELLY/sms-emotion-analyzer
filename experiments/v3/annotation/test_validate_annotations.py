"""Tests for V3 annotation validation using synthetic records only."""

import csv
import json
import tempfile
import unittest
from pathlib import Path

from experiments.v3.annotation.validate_annotations import (
    ADJUDICATION_COLUMNS,
    validate_annotations,
)


class ValidateAnnotationsTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.root = Path(self.temp_dir.name)

    def _write_sheet(self, name: str, rows: list[dict[str, str]]) -> Path:
        path = self.root / name
        with path.open("w", encoding="utf-8", newline="") as csv_file:
            writer = csv.DictWriter(csv_file, fieldnames=["id", "text", "label", "note"])
            writer.writeheader()
            writer.writerows(rows)
        return path

    def _write_adjudication(self, rows: list[dict[str, str]]) -> Path:
        path = self.root / "adjudication.csv"
        with path.open("w", encoding="utf-8", newline="") as csv_file:
            writer = csv.DictWriter(csv_file, fieldnames=ADJUDICATION_COLUMNS)
            writer.writeheader()
            writer.writerows(rows)
        return path

    def test_incomplete_sheets_are_not_ready_and_never_leak_text(self) -> None:
        secret_text = "PRIVATE_SYNTHETIC_SMS_BODY"
        a1 = self._write_sheet("a1.csv", [
            {"id": "m1", "text": secret_text, "label": "neutral", "note": ""},
            {"id": "m2", "text": "another body", "label": "", "note": ""},
        ])
        a2 = self._write_sheet("a2.csv", [
            {"id": "m1", "text": secret_text, "label": "", "note": ""},
            {"id": "m2", "text": "another body", "label": "", "note": ""},
        ])
        report = validate_annotations(a1, a2, self.root / "missing_adj.csv")
        self.assertFalse(report["ready_for_adjudication"])
        self.assertFalse(report["ready_for_splitting"])
        self.assertEqual(report["annotator_1"]["labeled_count"], 1)
        self.assertEqual(report["annotator_1"]["missing_label_count"], 1)
        self.assertEqual(report["annotator_2"]["labeled_count"], 0)
        self.assertNotIn(secret_text, json.dumps(report))

    def test_detects_invalid_labels_duplicates_missing_text_and_id_mismatch(self) -> None:
        a1 = self._write_sheet("a1.csv", [
            {"id": "m1", "text": "one", "label": "happy", "note": ""},
            {"id": "m1", "text": "", "label": "joy", "note": ""},
            {"id": "m2", "text": "two", "label": "neutral", "note": ""},
        ])
        a2 = self._write_sheet("a2.csv", [
            {"id": "m1", "text": "one", "label": "joy", "note": ""},
            {"id": "m3", "text": "three", "label": "sadness", "note": ""},
        ])
        report = validate_annotations(a1, a2, None)
        self.assertEqual(report["annotator_1"]["invalid_label_count"], 1)
        self.assertEqual(report["annotator_1"]["duplicate_id_count"], 1)
        self.assertEqual(report["annotator_1"]["missing_text_count"], 1)
        self.assertEqual(report["id_alignment"]["only_in_annotator_1"], ["m2"])
        self.assertEqual(report["id_alignment"]["only_in_annotator_2"], ["m3"])
        self.assertFalse(report["ready_for_adjudication"])

    def test_disagreements_and_unclear_require_adjudication_with_rationale(self) -> None:
        a1 = self._write_sheet("a1.csv", [
            {"id": "m1", "text": "one", "label": "joy", "note": ""},
            {"id": "m2", "text": "two", "label": "anger", "note": ""},
            {"id": "m3", "text": "three", "label": "unclear", "note": ""},
        ])
        a2 = self._write_sheet("a2.csv", [
            {"id": "m1", "text": "one", "label": "joy", "note": ""},
            {"id": "m2", "text": "two", "label": "neutral", "note": ""},
            {"id": "m3", "text": "three", "label": "sadness", "note": ""},
        ])
        incomplete = validate_annotations(a1, a2, self.root / "missing.csv")
        self.assertTrue(incomplete["ready_for_adjudication"])
        self.assertFalse(incomplete["ready_for_splitting"])
        self.assertEqual(incomplete["agreement"]["disagreement_count"], 1)
        self.assertEqual(incomplete["agreement"]["unclear_count"], 1)
        self.assertEqual(incomplete["adjudication"]["required_count"], 2)

        adj = self._write_adjudication([
            {"id": "m2", "annotator_1": "anger", "annotator_2": "neutral", "final_label": "anger", "rationale": "Explicit frustration."},
            {"id": "m3", "annotator_1": "unclear", "annotator_2": "sadness", "final_label": "unclear", "rationale": "Insufficient context."},
        ])
        complete = validate_annotations(a1, a2, adj)
        self.assertTrue(complete["ready_for_splitting"])
        self.assertEqual(complete["adjudication"]["present_count"], 2)


if __name__ == "__main__":
    unittest.main()
