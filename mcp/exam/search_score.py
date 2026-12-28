"""Rank of the expected operation for each search question. ``--split dev|held`` picks a set.

python exam/search_score.py [--split dev] [--show]
"""

import argparse
import json
from pathlib import Path

from wellkit_mcp import catalog

QUESTIONS = json.loads(Path(__file__).with_name("search_questions.json").read_text(encoding="utf-8"))


def rank(row, limit=6):
    names = [match["operation"] for match in catalog.find(row["question"], limit)["matches"]]
    return next((place for place, name in enumerate(names, 1) if name in row["expected"]), None)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--split", choices=["dev", "held"])
    parser.add_argument("--show", action="store_true", help="list the misses; not for the held set")
    options = parser.parse_args()
    for split in [options.split] if options.split else ["dev", "held"]:
        rows = [row for row in QUESTIONS if row["split"] == split]
        ranks = [rank(row) for row in rows]
        print(split, f"first {sum(r == 1 for r in ranks)}/{len(rows)}",
              f"in three {sum(r is not None and r <= 3 for r in ranks)}/{len(rows)}",
              f"in six {sum(r is not None for r in ranks)}/{len(rows)}")
        if options.show and split == "dev":
            for row, place in zip(rows, ranks):
                if place != 1:
                    print(row["id"], place, row["expected"][0],
                          [m["operation"] for m in catalog.find(row["question"], 3)["matches"]])


if __name__ == "__main__":
    main()
