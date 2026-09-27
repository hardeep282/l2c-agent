
"""Load the synthetic L2C dataset (51 CSVs) into Postgres and verify row counts.

Run from the project root, after `alembic upgrade head`:
    python data/seed.py
"""
import argparse
import csv
import os
import sys
from pathlib import Path

import psycopg
from dotenv import load_dotenv


def table_name(csv_path: Path, root: Path) -> str:
    """crm/accounts.csv -> crm_accounts (same naming as schema.sql)."""
    return csv_path.relative_to(root).with_suffix("").as_posix().replace("/", "_")


def csv_row_count(csv_path: Path) -> int:
    """Rows in the file, excluding the header; handles quoted line breaks."""
    with csv_path.open(encoding="utf-8", newline="") as fh:
        return sum(1 for _ in csv.reader(fh)) - 1


def main() -> int:
    parser = argparse.ArgumentParser(description="Seed Postgres with the L2C dataset")
    parser.add_argument("--data-dir", default="data/l2c_dataset")
    args = parser.parse_args()

    load_dotenv()
    url = os.environ["DATABASE_URL"].replace("postgresql+psycopg://", "postgresql://")
    root = Path(args.data_dir)
    files = sorted(root.rglob("*.csv"))
    if not files:
        print(f"No CSV files found under {root}")
        return 1

    mismatches = []
    with psycopg.connect(url) as conn, conn.cursor() as cur:
        for f in files:
            table = table_name(f, root)
            with f.open(encoding="utf-8", newline="") as fh:
                header = fh.readline().strip()
                cur.execute(f"TRUNCATE {table}")
                with cur.copy(f"COPY {table} ({header}) FROM STDIN WITH (FORMAT csv)") as copy:
                    while chunk := fh.read(1 << 20):
                        copy.write(chunk)
            cur.execute(f"SELECT count(*) FROM {table}")
            loaded = cur.fetchone()[0]
            expected = csv_row_count(f)
            status = "OK" if loaded == expected else "MISMATCH"
            if status != "OK":
                mismatches.append(table)
            print(f"{status:<9}{table:<45}{loaded:>9,} / {expected:>9,}")

    print(f"\n{len(files)} tables loaded, {len(mismatches)} mismatches")
    return 1 if mismatches else 0


if __name__ == "__main__":
    sys.exit(main())
