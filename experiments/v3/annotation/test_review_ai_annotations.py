"""Human review workflow tests with synthetic development records only."""

import csv
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from experiments.v3.annotation import review_ai_annotations


class AIAnnotationReviewTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.folder = Path(self.temp_dir.name)
        self.source = self.folder / "sheet_annotator_1_dev_ai_completed.csv"
        self.key = self.folder / "sheet_key.csv"
        self.state = self.folder / "sheet_annotator_1_dev_ai_human_review.csv"
        labels = ["fear", "surprise", "neutral", "joy", "love", "sadness", "anger", "unclear"]
        with self.source.open("w", encoding="utf-8", newline="") as csv_file:
            writer = csv.DictWriter(csv_file, fieldnames=["id", "text", "label", "note"])
            writer.writeheader()
            for index in range(200):
                writer.writerow({"id": f"dev{index:03}", "text": f"Synthetic message {index}", "label": labels[index % len(labels)], "note": "synthetic note"})
        with self.key.open("w", encoding="utf-8", newline="") as csv_file:
            writer = csv.DictWriter(csv_file, fieldnames=["id", "split"])
            writer.writeheader()
            for index in range(200):
                writer.writerow({"id": f"dev{index:03}", "split": "dev"})
            writer.writerow({"id": "locked001", "split": "test"})
        self.settings_patch = patch.multiple(
            review_ai_annotations,
            SMS_DIR=self.folder,
            KEY_FILE=self.key,
            REVIEW_STATE_FILE=self.state,
        )
        self.settings_patch.start()
        self.addCleanup(self.settings_patch.stop)

    def _state_rows(self) -> list[dict[str, str]]:
        with self.state.open("r", encoding="utf-8", newline="") as csv_file:
            return list(csv.DictReader(csv_file))

    def test_first_load_creates_all_pending_without_confirming_ai_labels(self) -> None:
        rows = review_ai_annotations.review_rows()

        self.assertEqual(len(rows), 200)
        self.assertTrue(all(row["review_status"] == "pending_review" for row in rows))
        self.assertTrue(all(row["human_confirmed_label"] == "" for row in rows))
        self.assertEqual(rows[0]["ai_suggested_label"], "fear")
        state = self._state_rows()
        self.assertEqual(len(state), 200)

    def test_human_decision_is_separate_and_source_remains_unchanged(self) -> None:
        source_before = self.source.read_bytes()

        review_ai_annotations.save_human_review("dev000", "anger", "Clear frustration.")

        row = review_ai_annotations.review_rows()[0]
        self.assertEqual(row["ai_suggested_label"], "fear")
        self.assertEqual(row["human_confirmed_label"], "anger")
        self.assertEqual(row["review_status"], "human_reviewed")
        self.assertEqual(row["human_rationale"], "Clear frustration.")
        self.assertEqual(self.source.read_bytes(), source_before)

    def test_explicit_accept_records_same_label_as_human_review(self) -> None:
        review_ai_annotations.save_human_review("dev001", "surprise")

        row = review_ai_annotations.review_rows()[1]
        self.assertEqual(row["ai_suggested_label"], "surprise")
        self.assertEqual(row["human_confirmed_label"], "surprise")
        self.assertEqual(row["review_status"], "human_reviewed")

    def test_invalid_label_and_locked_id_are_rejected(self) -> None:
        review_ai_annotations.review_rows()
        original = self.state.read_bytes()

        with self.assertRaises(ValueError):
            review_ai_annotations.save_human_review("dev000", "HAPPY")
        with self.assertRaises(ValueError):
            review_ai_annotations.save_human_review("locked001", "joy")

        self.assertEqual(self.state.read_bytes(), original)

    def test_existing_state_must_preserve_suggestions_and_record_status(self) -> None:
        review_ai_annotations.review_rows()
        rows = self._state_rows()
        rows[0]["ai_suggested_label"] = "anger"
        with self.state.open("w", encoding="utf-8", newline="") as csv_file:
            writer = csv.DictWriter(csv_file, fieldnames=review_ai_annotations.STATE_COLUMNS)
            writer.writeheader()
            writer.writerows(rows)

        with self.assertRaises(ValueError):
            review_ai_annotations.review_rows()

    def test_legacy_four_column_state_loads_and_preserves_decisions(self) -> None:
        legacy_cols = review_ai_annotations.STATE_COLUMNS[:4]
        review_ai_annotations.review_rows()
        rows = self._state_rows()
        rows[0]["human_confirmed_label"] = "joy"
        rows[0]["review_status"] = "human_reviewed"
        with self.state.open("w", encoding="utf-8", newline="") as csv_file:
            writer = csv.DictWriter(csv_file, fieldnames=legacy_cols, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(rows)

        loaded = review_ai_annotations.review_rows()
        self.assertEqual(loaded[0]["human_confirmed_label"], "joy")
        self.assertEqual(loaded[0]["human_rationale"], "")

    def test_page_includes_keyboard_shortcuts_and_duplicate_submit_guard(self) -> None:
        page = review_ai_annotations.PAGE
        self.assertIn("isSaving", page)
        self.assertIn("findNextPending", page)
        self.assertIn("ArrowLeft", page)
        self.assertIn("ArrowRight", page)
        self.assertIn('key==="Enter"', page)
        self.assertIn('key==="u"||key==="U"', page)
        self.assertIn('key==="a"||key==="A"', page)
        self.assertIn("Selected:", page)


if __name__ == "__main__":
    unittest.main()
