"""
Standalone SQLite creation/seed script.

Run this once before first launching the Streamlit app:

    python db/seed.py

It creates data/rfp_evaluation.db (if missing), applies schema.sql, and
seeds the five example evaluation criteria from the project brief
(weights already sum to 100%). Safe to re-run: it will not duplicate
criteria unless you pass --force to wipe and reseed.
"""

import argparse
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from db import database  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description="Create and seed the RFP evaluation database.")
    parser.add_argument("--force", action="store_true", help="Wipe existing criteria and reseed.")
    args = parser.parse_args()

    database.init_db()
    database.seed_default_criteria(force=args.force)

    criteria = database.get_active_criteria()
    total_weight = database.active_weights_total()

    print(f"Database ready at: {database.DB_PATH}")
    print(f"Active criteria ({len(criteria)}):")
    for c in criteria:
        print(f"  - {c['name']}: weight={c['weight']*100:.0f}%, max_score={c['max_score']}")
    print(f"Total active weight: {total_weight*100:.1f}%")
    if abs(total_weight - 1.0) > 1e-6:
        print("WARNING: active criteria weights do not sum to 100%.")


if __name__ == "__main__":
    main()
