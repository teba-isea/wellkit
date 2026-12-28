import asyncio
import json
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest
import wellkit
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from wellkit._registry import OPERATIONS

from wellkit_mcp import catalog, server

HERE = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(HERE), str(HERE / "exam")]
import build_notes  # noqa: E402
import score  # noqa: E402

LEVEL = {"date": "2024-03-01", "level_tvd_ft": 2000, "depth_datum": "KB", "casing_pressure_psi": 100,
         "casing_pressure_basis": "gauge", "atmospheric_pressure_psia": 14.7}


def test_every_stable_operation_can_be_described_and_refuses_an_empty_request():
    for name in OPERATIONS:
        described = catalog.describe(name)
        assert described["ok"] and described["description"], name
        json.dumps(described, allow_nan=False)
        ran = catalog.run(name, {})
        checked = catalog.check_inputs(name, {})
        assert not ran["ok"] and "result" not in ran, name
        json.dumps([ran, checked], allow_nan=False)
        assert [item["input"] for item in checked["missing"]] == [
            item for item, _, required, _ in catalog.parameters(name) if required], name


def test_a_new_operation_appears_without_a_change_here(monkeypatch):
    # A copy: taking a key out of the registry itself would move it to the end for later tests.
    monkeypatch.setattr(catalog, "OPERATIONS",
                        {key: value for key, value in OPERATIONS.items() if key != "diluent.blend_density"})
    catalog._index.cache_clear()
    assert "diluent.blend_density" not in str(catalog.find("blend density diluent", 200))
    monkeypatch.undo()
    catalog._index.cache_clear()
    assert "diluent.blend_density" in str(catalog.find("blend density diluent"))


def test_bundled_notes_match_the_repository_docs():
    assert build_notes.TARGET.read_text(encoding="utf-8") == build_notes.build(), "run build_notes.py"


def test_the_package_goes_with_one_version_of_wellkit():
    """It reads private helpers of Wellkit: both are released together, with the same number."""
    project = tomllib.loads((HERE / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    assert project["version"] == wellkit.__version__
    assert f"wellkit[tables]=={wellkit.__version__}" in project["dependencies"]


def test_an_experimental_operation_says_so_and_a_stable_one_does_not():
    for name, expected in (("last_test.rate_now", True), ("survey.rod_contact", True),
                           ("production.tune_activity_weight", True), ("survey.positions", False),
                           ("multiphase.water_cut", False)):
        for answer in (catalog.describe(name), catalog.run(name, {})):
            assert ("maturity" in answer) is expected, name


def test_the_server_reports_every_default_the_library_fills():
    history = [{"month": "2024-01-01", "volume_bbl": 10}]
    ran = catalog.run("production.persist_monthly",
                      {"history": history, "as_of": "2024-01-31", "months": 1})
    assert ran["ok"] and ran["library_defaults_used"]["history[0].complete"] is True
    assert ran["input_units"]["history[].volume_bbl"] == "bbl"
    checked = catalog.check_inputs("well.annulus_pressure", {"level": LEVEL})
    named = [item["input"] for item in checked["missing"]]
    assert "effective_oil_fraction" in named and not any(item.startswith("level") for item in named)


def test_an_annual_decline_sent_as_daily_is_answered_with_a_warning():
    curve = {"type": "decline.Arps", "data": {"anchor": "2024-02-01", "q0_bbl_day": 100,
                                              "decline_per_day": 0.73, "b": 0.5}}
    inputs = {"curve": curve, "as_of": "2024-01-31", "months": 1}
    ran = catalog.run("decline.forecast", inputs)
    assert ran["ok"] and ran["warnings"][0]["likely_unit"] == "1/year"
    curve["data"]["decline_per_day"] = 0.002
    assert "warnings" not in catalog.run("decline.forecast", inputs)


def test_output_units_are_described_before_running():
    described = catalog.describe("diluent.net_crude")
    fields = described["output_records"]["diluent.NetCrude"]["fields"]
    assert fields["net_crude_stb"].endswith("[STB]")


def test_all_gaps_are_named_at_once_including_nested_ones():
    ran = catalog.run("well.annulus_pressure", {"level": {"date": "2024-03-01"}, "typo": 1})
    named = {item["input"] for item in ran["missing"]}
    assert {"level.level_tvd_ft", "level.casing_pressure_basis", "gas", "depth_tvd_ft"} <= named
    assert ran["unknown_inputs"] == ["typo"]


@pytest.mark.parametrize("inputs", [None, [], "x", {"oil_bbl": float("nan"), "water_bbl": 1}])
def test_malformed_requests_are_refusals(inputs):
    for function in (catalog.run, catalog.check_inputs):
        answer = function("multiphase.water_cut", inputs)
        json.dumps(answer, allow_nan=False)
        assert not answer["ok"] or answer["invalid"] or answer["missing"]


def test_tool_arguments_are_checked():
    for name, arguments in (("run_operation", {"operation": "x"}), ("nope", {}),
                            ("find_operation", {"question": 3})):
        assert server.answer(name, arguments)["refused"]["code"] == "invalid_request"
    assert server.answer("run_operation", {"operation": "no.such", "inputs": {}})["refused"][
        "code"] == "unknown_operation"


def test_context_size():
    tools = [tool.model_dump(mode="json", by_alias=True, exclude_none=True) for tool in server.TOOLS]
    assert len(json.dumps(tools)) + len(server.INSTRUCTIONS) < 3500
    assert max(len(json.dumps(catalog.describe(name))) for name in OPERATIONS) < 16000
    assert max(len(json.dumps(catalog.find(q))) for q in ("oil pressure rate water", "pump")) < 4000


def test_protocol_exam():
    rows = asyncio.run(score.score())
    failed = {row["id"] for row in rows if row["failures"]}
    # Known limits: a value in the wrong unit that stays inside the domain cannot be detected.
    assert len(rows) == 43 and failed == {"C06", "C07"}, rows


def test_stdio_client_sees_four_tools_and_errors_are_marked():
    async def talk():
        parameters = StdioServerParameters(command=sys.executable, args=["-m", "wellkit_mcp"])
        async with stdio_client(parameters) as (read, write), ClientSession(read, write) as session:
            started = await session.initialize()
            tools = (await session.list_tools()).tools
            refused = await session.call_tool("run_operation", {
                "operation": "multiphase.water_cut", "inputs": {"oil_bbl": 1}})
            return started, tools, refused

    started, tools, refused = asyncio.run(talk())
    assert started.server_info.version == wellkit.__version__
    assert [tool.name for tool in tools] == ["find_operation", "describe_operation",
                                             "check_inputs", "run_operation"]
    assert refused.is_error and refused.structured_content["missing"][0]["input"] == "water_bbl"


def test_the_server_uses_no_network_and_writes_no_file():
    """An audit hook ends the session on a connection, a name lookup or a write."""
    guard = """
import os, sys
def hook(event, args):
    write = event == "open" and isinstance(args[2], int) and args[2] & (os.O_WRONLY | os.O_RDWR)
    path = str(args[0]) if args else ""
    if write and not isinstance(args[0], int) and not path.endswith(".pyc") and ".pyc." not in path and path != os.devnull:
        raise SystemExit(f"write {path}")
    # On Windows asyncio wakes itself through a pair of sockets of its own machine.
    if os.name == "nt" and event in ("socket.connect", "socket.bind") and args[1][0] in ("127.0.0.1", "::1"):
        return
    if event in ("socket.connect", "socket.bind", "socket.getaddrinfo", "subprocess.Popen"):
        raise SystemExit(event)
from wellkit_mcp.server import main
sys.addaudithook(hook)
main()
"""
    messages = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
            "protocolVersion": "2025-06-18", "capabilities": {},
            "clientInfo": {"name": "t", "version": "0"}}},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        *({"jsonrpc": "2.0", "id": number, "method": "tools/call", "params": {
            "name": name, "arguments": arguments}} for number, (name, arguments) in enumerate((
                ("find_operation", {"question": "pump"}),
                ("describe_operation", {"operation": "pcp.pump_load"}),
                ("run_operation", {"operation": "multiphase.water_cut",
                                   "inputs": {"oil_bbl": 1, "water_bbl": 3}})), start=2))]
    child = subprocess.Popen([sys.executable, "-c", guard], stdin=subprocess.PIPE,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    replies = {}
    try:
        for message in messages:
            child.stdin.write(json.dumps(message) + "\n")
            child.stdin.flush()
            if "id" in message:
                line = child.stdout.readline()
                assert line, child.stderr.read()
                replies[message["id"]] = json.loads(line)
    finally:
        child.kill()
        child.communicate()
    assert replies[4]["result"]["structuredContent"]["result"] == {"value": 0.75}
