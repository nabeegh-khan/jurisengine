"""Write data/demo/synthetic_events.csv (DESIGN 5.9, beat 0): a synthetic employment-event file
in our own columns. No real person, employer or record; the size and mix are ours.

    python scripts/demo/synthetic_events.py [--out FILE] [--records N]

Fixed seed, so the file is the same on every run. Mix: one hire per record in one of the 13
provinces and territories (codes from the GC data reference standard, DESIGN 3.1), some on
federal work, some with the federal flag empty (review #38 B5), some with a second location in
another province, and some whose only employment ended before the as-of date."""
import argparse
import csv
import random
import sys
from pathlib import Path

PROVINCES = ("CA-NL", "CA-PE", "CA-NS", "CA-NB", "CA-QC", "CA-ON", "CA-MB", "CA-SK", "CA-AB", "CA-BC",
             "CA-YT", "CA-NT", "CA-NU")
WEIGHTS = (2, 1, 3, 2, 22, 39, 4, 3, 12, 13, 1, 1, 1)  # our choice; not taken from any client data
HEADER = ("event_id", "worker_id", "employer_id", "location_id", "location_jurisdiction", "kind",
          "federal_work", "hired_in", "effective_from", "effective_to")
SEED = 20261112
DEFAULT_OUT = Path(__file__).resolve().parents[2] / "data" / "demo" / "synthetic_events.csv"


def rows(records: int, rng: random.Random) -> list[tuple]:
    out = []
    for n in range(1, records + 1):
        worker, home = f"w{n:05d}", rng.choices(PROVINCES, WEIGHTS)[0]
        roll = rng.random()
        federal = "true" if roll < 0.06 else "" if roll < 0.08 else "false"
        employer = f"e-fed{n % 7}" if federal == "true" else f"e{n % 40:02d}"
        ended = rng.random() < 0.03
        out.append((f"{worker}-1", worker, employer, f"l-{home[3:].lower()}-{n % 5}", home, "hire", federal,
                    home, "2024-01-01", "2025-06-01" if ended else ""))
        if not ended and rng.random() < 0.05:
            other = rng.choice([p for p in PROVINCES if p != home])
            out.append((f"{worker}-2", worker, employer, f"l-{other[3:].lower()}-0", other, "transfer",
                        federal, "", "2025-01-01", ""))
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python scripts/demo/synthetic_events.py")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--records", type=int, default=2000)
    args = parser.parse_args(argv)
    with args.out.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(HEADER)
        writer.writerows(rows(args.records, random.Random(SEED)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
