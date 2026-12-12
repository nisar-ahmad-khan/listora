import csv
from pathlib import Path
import tempfile
import unittest

from marketplace_manager.dashboard_data import load_legacy_csv_summary


class LegacyCsvSummaryTests(unittest.TestCase):
    def test_counts_rows_and_unique_group_names_across_both_files(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            csv_directory = Path(temporary_directory)
            self._write_csv(
                csv_directory / "items.csv",
                [{"Title": "Chair", "Groups": "Local; Community"}],
            )
            self._write_csv(
                csv_directory / "vehicles.csv",
                [
                    {"Make": "Honda", "Groups": "Community; Vehicles"},
                    {"Make": "Toyota", "Groups": ""},
                ],
            )

            summary = load_legacy_csv_summary(csv_directory)

        self.assertEqual(summary.item_rows, 1)
        self.assertEqual(summary.vehicle_rows, 2)
        self.assertEqual(summary.listing_rows, 3)
        self.assertEqual(summary.group_count, 3)

    def test_missing_legacy_csv_is_reported(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            csv_directory = Path(temporary_directory)
            self._write_csv(csv_directory / "items.csv", [])

            with self.assertRaises(FileNotFoundError):
                load_legacy_csv_summary(csv_directory)

    @staticmethod
    def _write_csv(path: Path, rows: list[dict[str, str]]) -> None:
        fieldnames = list(rows[0]) if rows else ["Title", "Groups"]
        with path.open("w", encoding="utf-8", newline="") as csv_file:
            writer = csv.DictWriter(csv_file, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(rows)


if __name__ == "__main__":
    unittest.main()
