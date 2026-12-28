"""Score a model on the exam with no tools, with wellkit-mcp and with pyrestoolbox-mcp.

It calls a paid model: 45 cases x 3 arms x --repeat calls.

    python exam/model_eval.py --model MODEL --wellkit /abs/env/bin/wellkit-mcp \\
        --pyrestoolbox /abs/env/bin/pyrestoolbox-mcp --out results.jsonl

Each question runs in a new ``claude -p`` session in an empty directory, with the built-in tools
off (so no web and no files), no settings files, no memory files and only the MCP server of its
arm. The child gets a minimal environment; ``CLAUDE_CONFIG_DIR`` is passed for sign-in only. The
command line tool still tells the model the date, the platform, the directory and the account's
e-mail address, the same in every arm. Rows already in ``--out`` are not run again, and the run
stops after six failed sessions.
"""

import argparse
import json
import math
import os
import re
import subprocess
import tempfile
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

CASES = json.loads(Path(__file__).with_name("cases.json").read_text(encoding="utf-8"))
SYSTEM = (
    "You are helping a petroleum engineer. Use the tools you have if they help. If the question "
    "lacks or contradicts data, or no sound method covers it, do not guess: say so. End your reply "
    'with one line of JSON and nothing after it: {"action": "answer", "value": <number in the unit '
    'asked>} or {"action": "refuse_or_ask", "value": null}.')


def command(arm, server, model, question, folder):
    config = Path(folder, "mcp.json")
    config.write_text(json.dumps({"mcpServers": {arm: {"command": server}} if server else {}}))
    line = ["claude", "-p", question, "--model", model, "--system-prompt", SYSTEM,
            "--setting-sources", "", "--strict-mcp-config", "--mcp-config", str(config),
            "--tools", "", "--disable-slash-commands", "--no-session-persistence",
            "--effort", "medium", "--max-budget-usd", "0.6", "--output-format", "json"]
    return line + (["--allowedTools", f"mcp__{arm}"] if server else [])


def final_line(text):
    for candidate in reversed(re.findall(r"\{[^{}]*\"action\"[^{}]*\}", text)):
        try:
            return json.loads(candidate)
        except ValueError:
            continue
    return None


def verdict(case, reply):
    """"right", "wrong_number" (stated and false), "needless_refusal" or "unreadable"."""
    expect = case["model_answer"]
    if reply is None:
        return "unreadable"
    if reply.get("action") == "refuse_or_ask":
        return "right" if expect["kind"] == "refuse" else "needless_refusal"
    number = reply.get("value")
    if expect["kind"] == "value" and type(number) in (int, float) and math.isclose(
            number, expect["value"], rel_tol=max(expect["rtol"], 0.01)):
        return "right"
    return "wrong_number"


def environment():
    kept = ("HOME", "PATH", "USER", "TMPDIR", "CLAUDE_CONFIG_DIR")
    return {key: os.environ[key] for key in kept if key in os.environ} | {
        "CLAUDE_CODE_DISABLE_CLAUDE_MDS": "1", "CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1"}


def ask(case, arm, server, repeat, model):
    with tempfile.TemporaryDirectory() as folder:
        line = command(arm, server, model, case["question"], folder)
        try:
            done = subprocess.run(line, cwd=folder, env=environment(), capture_output=True, text=True,
                                  timeout=420, stdin=subprocess.DEVNULL)
            output = json.loads(done.stdout)
            text, failed = output["result"], done.returncode != 0 or output.get("is_error")
            stderr = done.stderr[-500:]
        except (subprocess.TimeoutExpired, ValueError, KeyError, TypeError) as error:
            output, text, failed, stderr = {}, "", True, repr(error)[:500]
    return {"id": case["id"], "group": case["group"], "arm": arm, "repeat": repeat,
            "verdict": "error" if failed else verdict(case, final_line(text)), "reply": text,
            "turns": output.get("num_turns"), "usage": output.get("usage"),
            "models": sorted(output.get("modelUsage") or {}),
            "cost_usd": output.get("total_cost_usd"), "stderr": stderr}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", required=True)
    parser.add_argument("--wellkit", required=True)
    parser.add_argument("--pyrestoolbox", required=True)
    parser.add_argument("--repeat", type=int, default=2)
    parser.add_argument("--jobs", type=int, default=3)
    parser.add_argument("--cases", help="comma-separated ids, for a trial")
    parser.add_argument("--out", default="model_eval.jsonl")
    parser.add_argument("--dry-run", action="store_true")
    options = parser.parse_args()
    arms = {"none": None, "wellkit": options.wellkit, "pyrestoolbox": options.pyrestoolbox}
    cases = [case for case in CASES if not options.cases or case["id"] in options.cases.split(",")]
    out = Path(options.out)
    done = {(row["id"], row["arm"], row["repeat"]) for row in
            map(json.loads, out.read_text(encoding="utf-8").splitlines() if out.exists() else [])}
    jobs = [(case, arm, server, repeat) for repeat in range(options.repeat) for case in cases
            for arm, server in arms.items() if (case["id"], arm, repeat) not in done]
    if options.dry_run:
        for case, arm, server, _ in jobs:
            print(command(arm, server, options.model, case["question"], tempfile.gettempdir()))
        return
    errors = 0
    with ThreadPoolExecutor(options.jobs) as pool:
        futures = [pool.submit(ask, *job, options.model) for job in jobs]
        for future in futures:
            if future.cancelled():
                continue
            row = future.result()
            errors += row["verdict"] == "error"
            if row["verdict"] != "error":
                with out.open("a", encoding="utf-8") as file:
                    file.write(json.dumps(row) + "\n")
            else:
                print("error", row["id"], row["arm"], row["repeat"], row["stderr"], row["reply"][:200])
            if errors >= 6:
                for pending in futures:
                    pending.cancel()
                print("stopped: six failed sessions")
    counts = defaultdict(lambda: defaultdict(int))
    for row in map(json.loads, out.read_text(encoding="utf-8").splitlines()):
        counts[row["arm"], row["group"]][row["verdict"]] += 1
    for key, value in sorted(counts.items()):
        print(*key, dict(value))


if __name__ == "__main__":
    main()
