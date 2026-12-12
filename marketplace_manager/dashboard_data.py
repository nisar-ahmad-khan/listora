import csv
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class LegacyCsvSummary:
    item_rows: int
    vehicle_rows: int
    group_count: int

    @property
    def listing_rows(self) -> int:
        return self.item_rows + self.vehicle_rows


def load_legacy_csv_summary(csv_directory: Path) -> LegacyCsvSummary:
    row_counts = {"items.csv": 0, "vehicles.csv": 0}
    groups: set[str] = set()

    for filename in row_counts:
        file_path = csv_directory / filename
        with file_path.open("r", encoding="utf-8-sig", newline="") as csv_file:
            for row in csv.DictReader(csv_file):
                row_counts[filename] += 1
                group_names = row.get("Groups", "") or ""
                groups.update(
                    group_name.strip()
                    for group_name in group_names.split(";")
                    if group_name.strip()
                )

    return LegacyCsvSummary(
        item_rows=row_counts["items.csv"],
        vehicle_rows=row_counts["vehicles.csv"],
        group_count=len(groups),
    )
