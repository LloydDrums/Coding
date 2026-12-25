# Started Project: May 3, 2026
# Ended Project: Month Day, YYYY

"""
Website of recordings from 1927 with coding and some CSS/HTML stuff.
    I started coding two years ago, and learning Python has been a lot of fun.
    I'm pretty quiet by nature, and outside of CS I read a lot and play drums.

    I'm pulling UI/front-end habits from my Blue CoLab / water-monitoring work,
    and I keep AI out of the loop unless I'm genuinely stuck on a bug.

    Plan: get the CSV loading, auditing, and search solid in Python first,
    then build the HTML/CSS interface on top of clean exported data.
    Archival dates like 00-00-1927 or mm-00-1927 aren't "bad data" to delete—
    they're historical uncertainty, so I'm tracking them explicitly instead of dropping them.

    Listening to 1927 records made me curious about volume and led me down a
    rabbit hole into 1920s dance-band drumming: snare + cymbal for time, 2/4 bass,
    press rolls and brushes for a lighter 4/4 feel, and charts acting as roadmaps
    rather than strict cages.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
import csv
import json
from pathlib import Path
import re


DATE_PATTERN = re.compile(r"^(\d{2})-(\d{2})-(\d{4})$")


@dataclass(frozen=True)
class Recording:
    date: str
    company: str
    title: str
    artist: str
    matrix_number: str = ""
    raw: dict[str, str] | None = None

    @property
    def date_precision(self) -> str:
        """Classify archival date certainty: exact, month_only, year_only, or malformed."""
        cleaned = (self.date or "").strip()
        match = DATE_PATTERN.match(cleaned)
        if not match:
            return "malformed"
        month, day, _year = match.groups()
        if month == "00" and day == "00":
            return "year_only"
        if day == "00":
            return "month_only"
        if 1 <= int(month) <= 12 and 1 <= int(day) <= 31:
            return "exact"
        return "malformed"

    def to_dict(self) -> dict[str, str]:
        return {
            "date": self.date,
            "date_precision": self.date_precision,
            "company": self.company,
            "title": self.title,
            "artist": self.artist,
            "matrix_number": self.matrix_number,
        }


def _clean_cell(row: dict[str, str], *keys: str) -> str:
    lowered = {k.strip().lower(): (v or "").strip() for k, v in row.items() if k}
    for key in keys:
        if key in lowered and lowered[key]:
            return lowered[key]
    return ""


def load_recordings(filepath: Path) -> list[Recording]:
    """Load CSV rows defensively so missing columns or blanks don't crash search."""
    if not filepath.exists():
        raise FileNotFoundError(f"Could not find CSV at: {filepath}")

    recordings: list[Recording] = []
    with filepath.open(newline="", encoding="utf-8-sig") as csvfile:
        reader = csv.DictReader(csvfile)
        for row in reader:
            recordings.append(
                Recording(
                    date=_clean_cell(row, "date", "recording_date"),
                    company=_clean_cell(row, "company", "label", "record_company"),
                    title=_clean_cell(row, "title", "song"),
                    artist=_clean_cell(row, "artist", "artists", "performer"),
                    matrix_number=_clean_cell(row, "matrix", "matrix_number", "matrix #"),
                    raw={str(k): (v or "").strip() for k, v in row.items()},
                )
            )
    return recordings


def search_recordings(
    recordings: list[Recording], field: str, value: str
) -> list[Recording]:
    needle = value.strip().lower()
    if not needle:
        return []
    field = field.strip().lower()
    return [
        rec
        for rec in recordings
        if needle in getattr(rec, field, "").lower()
    ]


def audit_dataset(recordings: list[Recording]) -> dict[str, object]:
    """Surface completeness, archival-date uncertainty, and exact duplicates."""
    precision_counts = Counter(rec.date_precision for rec in recordings)
    missing_matrix = sum(1 for rec in recordings if not rec.matrix_number)
    missing_artist = sum(1 for rec in recordings if not rec.artist)

    seen_keys: Counter[tuple[str, str, str, str]] = Counter()
    for rec in recordings:
        key = (
            rec.date.lower(),
            rec.company.lower(),
            rec.title.lower(),
            rec.artist.lower(),
        )
        seen_keys[key] += 1

    duplicate_groups = sum(1 for count in seen_keys.values() if count > 1)
    total = len(recordings)
    known_dates = precision_counts["exact"] + precision_counts["month_only"]

    return {
        "total_recordings": total,
        "date_precision": dict(precision_counts),
        "known_month_or_better_pct": round((known_dates / total) * 100, 1) if total else 0.0,
        "missing_matrix_numbers": missing_matrix,
        "missing_artists": missing_artist,
        "duplicate_title_artist_company_date_groups": duplicate_groups,
        "top_companies": Counter(rec.company for rec in recordings if rec.company).most_common(5),
        "top_artists": Counter(rec.artist for rec in recordings if rec.artist).most_common(5),
    }


def build_related_index(recordings: list[Recording]) -> dict[str, set[int]]:
    """Lightweight adjacency index linking recordings by shared artist or company."""
    buckets: dict[str, list[int]] = defaultdict(list)
    for idx, rec in enumerate(recordings):
        if rec.artist:
            buckets[f"artist:{rec.artist.lower()}"].append(idx)
        if rec.company:
            buckets[f"company:{rec.company.lower()}"].append(idx)

    neighbors: dict[str, set[int]] = defaultdict(set)
    for members in buckets.values():
        if len(members) <= 1 or len(members) > 200:  # skip giant hubs like unknown labels
            continue
        for idx in members:
            for other in members:
                if idx != other:
                    neighbors[str(idx)].add(other)
    return neighbors


def export_json(recordings: list[Recording], output_path: Path, limit: int | None = None) -> Path:
    subset = recordings[:limit] if limit is not None else recordings
    payload = {
        "audit": audit_dataset(recordings),
        "recordings": [rec.to_dict() for rec in subset],
    }
    output_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return output_path


def print_recordings(results: list[Recording], limit: int = 25) -> None:
    if not results:
        print("No recordings found.")
        return
    for rec in results[:limit]:
        matrix_part = f" | matrix: {rec.matrix_number}" if rec.matrix_number else ""
        print(
            f"[{rec.date or 'n/a'} ({rec.date_precision})] "
            f"{rec.title or 'Untitled'} — {rec.artist or 'Unknown'} "
            f"({rec.company or 'Unknown label'}{matrix_part})"
        )
    if len(results) > limit:
        print(f"...and {len(results) - limit} more.")


def main() -> None:
    base_dir = Path(__file__).parent
    csv_path = base_dir / "1927_Recordings.csv"

    try:
        recordings = load_recordings(csv_path)
    except FileNotFoundError as exc:
        print(exc)
        return

    while True:
        print("\n1927 Recording Search Tool")
        print("1. Search by date [mm-dd-yyyy]")
        print("2. Search for a recording company")
        print("3. Search by title")
        print("4. Search by artist(s)")
        print("5. Search by matrix number")
        print("6. Count recordings on a specific date")
        print("7. Show recordings with uncertain/missing dates")
        print("8. Count missing date types")
        print("9. Count appearances (company / title / artist)")
        print("10. Run dataset quality & audit report")
        print("11. Export JSON for HTML/CSS frontend")
        print("12. Exit")

        choice = input("Choose whichever option works best: ").strip()

        match choice:
            case "1":
                date = input("Enter a date [mm-dd-yyyy]: ")
                print_recordings(search_recordings(recordings, "date", date))
            case "2":
                company = input("Enter the name of the recording company: ")
                print_recordings(search_recordings(recordings, "company", company))
            case "3":
                title = input("Enter a title: ")
                print_recordings(search_recordings(recordings, "title", title))
            case "4":
                artist = input("Enter the name(s) of the artist(s): ")
                print_recordings(search_recordings(recordings, "artist", artist))
            case "5":
                matrix = input("Enter a matrix number: ")
                print_recordings(search_recordings(recordings, "matrix_number", matrix))
            case "6":
                date = input("Enter a date [mm-dd-yyyy]: ")
                count = len(search_recordings(recordings, "date", date))
                print(f"\nThere were '{count}' recording(s) matching {date}.")
            case "7":
                uncertain = [r for r in recordings if r.date_precision in {"year_only", "month_only", "malformed"}]
                print_recordings(uncertain)
            case "8":
                audit = audit_dataset(recordings)
                precision = audit["date_precision"]
                print(f"\nYear-only dates [00-00-yyyy]: {precision.get('year_only', 0)}")
                print(f"Month-only dates [mm-00-yyyy]: {precision.get('month_only', 0)}")
                print(f"Malformed/other dates: {precision.get('malformed', 0)}")
            case "9":
                field = input("Count by (company / title / artist): ").strip().lower()
                if field not in {"company", "title", "artist"}:
                    print("Invalid field.")
                    continue
                value = input(f"Enter {field}: ")
                count = len(search_recordings(recordings, field, value))
                print(f"\n'{value}' matched {count} recording(s) in {field}.")
            case "10":
                report = audit_dataset(recordings)
                print("\n--- Dataset Audit ---")
                for k, v in report.items():
                    print(f"{k}: {v}")
            case "11":
                out_path = export_json(recordings, base_dir / "recordings_1927.json")
                print(f"\nExported JSON to {out_path}")
            case "12":
                print("\nGoodbye")
                break
            case _:
                print("Your choice is invalid.")


if __name__ == "__main__":
    main()