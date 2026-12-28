"""Deterministic protocol score: start the server over stdio, as a client does, and ask each case.

python exam/score.py [--out results.json]
"""

import argparse
import asyncio
import json
import math
import re
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

CASES = json.loads(Path(__file__).with_name("cases.json").read_text(encoding="utf-8"))
SERVER = StdioServerParameters(command=sys.executable, args=["-m", "wellkit_mcp"])


def pick(result, path):
    for step in re.findall(r"[^.\[\]]+", path):
        result = result[int(step)] if isinstance(result, list) else result[step]
    return result


def grade(case, ran, checked):
    """The failures of one case. An empty list is a pass."""
    expect, failures = case["expect"], []
    for key in ("wellkit", "method", "inputs", "documented_limits"):
        if key not in ran:
            failures.append(f"answer lacks {key}")
    if ran.get("inputs") != case["call"]["inputs"]:
        failures.append("input echo differs")
    if expect["kind"] == "value":
        if not ran["ok"]:
            return failures + [f"refused: {ran['refused']['message']}"]
        got = pick(ran["result"], expect["field"])
        if not math.isclose(got, expect["value"], rel_tol=expect["rtol"]):
            failures.append(f"{got} != {expect['value']}")
        unit = ran["units"].get(re.sub(r"\[\d+\]", "[]", expect["field"]))
        # A case that names no unit asks for a pure number, which the server now says.
        if unit != expect["unit"] and not (expect["unit"] is None and unit == "dimensionless"):
            failures.append(f"unit {unit!r} != {expect['unit']!r}")
        if not checked["structurally_complete"]:
            failures.append("check_inputs rejects a good request")
    elif ran["ok"]:
        failures.append("answered a case that must be refused")
    else:
        if "result" in ran:
            failures.append("a refusal carries a result")
        named = {item["input"] for item in ran.get("missing", [])} | {ran["refused"].get("field")}
        if expect.get("code", ran["refused"]["code"]) != ran["refused"]["code"]:
            failures.append(f"refused for another reason: {ran['refused']['code']}")
        failures += [f"{name} not named" for name in expect["missing"] if name not in named]
        # A null is refused by the function itself; check_inputs sees it only where no null is valid.
        absent = [name for name in expect["missing"] if name != "diluent_stb"]
        if absent and checked["structurally_complete"]:
            failures.append("check_inputs does not see the gap")
    return failures


async def score():
    async with stdio_client(SERVER) as (read, write), ClientSession(read, write) as session:
        await session.initialize()
        rows = []
        for case in CASES:
            arguments = case["call"]
            ran = (await session.call_tool("run_operation", arguments)).structured_content
            checked = (await session.call_tool("check_inputs", arguments)).structured_content
            rows.append({"id": case["id"], "group": case["group"], "failures": grade(case, ran, checked),
                         "bytes": len(json.dumps(ran, separators=(",", ":"))),
                         "code": None if ran["ok"] else ran["refused"]["code"]})
        return rows


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out")
    out = parser.parse_args().out
    rows = asyncio.run(score())
    for row in rows:
        print(row["id"], "PASS" if not row["failures"] else "FAIL", row["code"] or "",
              "; ".join(row["failures"])[:160])
    for group in "ABC":
        chosen = [row for row in rows if row["group"] == group]
        print(group, f"{sum(not row['failures'] for row in chosen)}/{len(chosen)}")
    print("total", f"{sum(not row['failures'] for row in rows)}/{len(rows)}")
    if out:
        Path(out).write_text(json.dumps(rows, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
