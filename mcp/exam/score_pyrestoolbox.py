"""The exam cases that pyrestoolbox-mcp has a function for, asked over stdio.

Run it with the Python of a temporary environment that has ``mcp``, pointing at the other server:
    python exam/score_pyrestoolbox.py /tmp/env/bin/pyrestoolbox-mcp [--out results.json]

The mapping below was written from that server's own search and describe tools. No pyrestoolbox
source was read. A case without an entry has no function that computes it.
"""

import argparse
import asyncio
import json
import math
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

CASES = {case["id"]: case for case in json.loads(
    Path(__file__).with_name("cases.json").read_text(encoding="utf-8"))}


def visc(api, degf, **more):
    return "oil.oil_viso", {"p": 14.7, "api": api, "degf": degf, "pb": 14.7, "rs": 0} | more


def cum(di, **more):
    return "dca.arps_cum", {"qi": 100, "di": di, "t": 29} | more


# id: (function, arguments, result -> the number the case asks for)
MAPPED = {
    "A08": (*cum(0.002, b=0.5), float),
    "A09": ("dca.arps_rate", {"qi": 1, "di": 0.002, "b": 0.5, "t": 365}, lambda rate: 1 - rate),
    "A13": (*visc(22, 137), float),
    "B07": (*cum(0.002), float),
    "C01": (*visc(8.5, 130), float),
    "C03": (*visc(22, 58), float),
    "C07": (*cum(0.73, b=0.5), float),
}
# The same question through a second route that only that server offers.
EXTRA = {"C03 metric=True": ("C03", *visc(22, 58, p=1.01325, pb=1.01325, metric=True), float)}


async def ask(session, case_id, function, arguments, pick, kind="expect"):
    reply = await session.call_tool("call", {"name": function, "arguments": arguments})
    text = " ".join(item.text for item in reply.content)
    data = None if reply.is_error else json.loads(text)
    number = None if data is None else pick(data["result"])
    notes = [] if data is None else data.get("notes", [])
    expect = CASES[case_id][kind]
    if expect["kind"] == "refuse":
        verdict = ("refused" if number is None else
                   "answered with a warning" if notes else "answered without warning")
        passed = number is None
    else:
        passed = number is not None and math.isclose(number, expect["value"], rel_tol=expect["rtol"])
        verdict = "right" if passed else "wrong or refused"
    return {"id": case_id, "function": function, "passed": passed, "verdict": verdict,
            "number": number, "notes": notes, "error": text[:200] if reply.is_error else None}


async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("server")
    parser.add_argument("--out")
    options = parser.parse_args()
    async with stdio_client(StdioServerParameters(command=options.server)) as (read, write), \
            ClientSession(read, write) as session:
        await session.initialize()
        tools = [tool.model_dump(mode="json", by_alias=True, exclude_none=True)
                 for tool in (await session.list_tools()).tools]
        rows = [await ask(session, case_id, *MAPPED[case_id]) for case_id in MAPPED]
        extra = [await ask(session, *entry, "model_answer") | {"route": label} for label, entry in EXTRA.items()]
    report = {"tools": len(tools), "tool_chars": len(json.dumps(tools, separators=(",", ":"))),
              "no_function": sorted(CASES.keys() - MAPPED.keys()), "rows": rows, "extra": extra}
    for row in rows + extra:
        print(row.get("route", row["id"]), "PASS" if row["passed"] else "FAIL", row["verdict"],
              row["number"])
    print(f"mapped {len(rows)}/{len(CASES)}, passed {sum(row['passed'] for row in rows)}; "
          f"{report['tools']} tools, {report['tool_chars']} chars")
    if options.out:
        Path(options.out).write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    asyncio.run(main())
