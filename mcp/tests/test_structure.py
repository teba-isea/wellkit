"""Every record input of every operation can be described and sent as a plain object."""

import pytest
from wellkit._registry import OPERATIONS
from wellkit.serialize import _NAMES

from wellkit_mcp import catalog, schema

PUMP_TEST = {"well": "W-1", "date": "2024-01-01", "speed_rpm": 100, "liquid_without_diluent_stb_day": 200}


def _samples(hint, leaf):
    """(record, request, choices) for each route through ``hint`` to a record, with ``leaf`` in place.

    Where several records are accepted the client names one: ``{"type": ..., "data": ...}``.
    """
    choices = [member for member in schema.members(hint) if member in _NAMES]
    for member in schema.members(hint):
        if member in _NAMES:
            yield member, leaf if len(choices) == 1 else {"type": _NAMES[member], "data": leaf}, len(choices)
        elif (item := schema._item_hint(member)) is not None:
            yield from ((record, [value], count) for record, value, count in _samples(item, leaf))
        elif (item := schema._value_hint(member)) is not None:
            yield from ((record, {"key": value}, count)
                        for record, value, count in _samples(item, leaf))
        elif (positions := schema._position_hints(member)) is not None:
            for place, position in enumerate(positions):
                for record, value, count in _samples(position, leaf):
                    yield record, [value if other == place else None for other in range(len(positions))], count
        else:
            args = getattr(member, "__args__", ())
            assert not any(_mentions_record(arg) for arg in args), f"unhandled container {member}"


def _mentions_record(hint):
    return hint in _NAMES or any(_mentions_record(item) for item in getattr(hint, "__args__", ()))


def _envelopes(value):
    if type(value) is list:
        return [name for item in value for name in _envelopes(item)]
    if type(value) is not dict:
        return []
    if value.keys() == {"wellkit", "type", "data"}:
        return [value["type"]] + _envelopes(value["data"])
    return [name for item in value.values() for name in _envelopes(item)]


def _inputs():
    for operation in OPERATIONS:
        for name, hint, *_ in schema.parameters(operation):
            if _mentions_record(hint):
                yield operation, name, hint


def test_every_record_input_is_described_with_its_fields_and_read_as_a_plain_object():
    seen = 0
    for operation, name, hint in _inputs():
        described = catalog.describe(operation)
        routes = list(_samples(hint, {}))
        assert routes, f"{operation}.{name}"
        if len({record for record, *_ in routes}) > 1:
            routes += [(record, sample, count) for record, value, count in _samples(hint, {})
                       if count == 1 and type(value) is list
                       for sample in [[{"type": _NAMES[record], "data": {}}]]]
            routes = [route for route in routes if not (route[2] == 1 and route[1] == [{}])]
        for record, sample, _ in routes:
            label, where = _NAMES[record], f"{operation}.{name}"
            assert described["input_records"][label]["fields"] or not schema.record_fields(record), where
            assert f"record {label}" in described["inputs"][name], where
            assert label in _envelopes(schema.wrap(sample, hint)), where
            missing, unknown, invalid = schema.check(operation, {name: sample})
            required = [field for field, _, needed in schema.record_fields(record) if needed]
            if required:
                assert any(item["input"].endswith("." + required[0]) for item in missing), where
            seen += 1
    assert seen > 100


@pytest.mark.parametrize("operation, inputs", [
    ("last_test.learn_misses", {"wells": {"W-1": [PUMP_TEST, PUMP_TEST | {"date": "2024-03-01"}]},
                                "quantity": "liquid_without_diluent", "age_limits_days": [90]}),
    ("production.back_forecast_activity", {"histories": {"W-1": [
        {"month": f"2024-{m:02}-01", "volume_bbl": 100} for m in range(1, 13)]},
        "as_of": "2024-12-31", "months": 3}),
])
def test_plain_records_inside_abstract_containers_reach_the_function(operation, inputs):
    names = [name for name, *_ in schema.parameters(operation)]
    inputs = {key: value for key, value in inputs.items() if key in names}
    ran = catalog.run(operation, inputs)
    assert ran["ok"] or ran["refused"]["code"] not in ("invalid_test", "invalid_history",
                                                       "invalid_request", "invalid_envelope"), ran


def test_missing_fields_inside_a_mapping_are_listed_with_their_types():
    ran = catalog.run("production.back_forecast_activity",
                      {"histories": {"W-1": [{"month": "2024-01-01"}]}, "as_of": "2024-12-31", "months": 3})
    listed = ran["refused"]["context"]["missing"]
    assert {"name": "histories.W-1[0].volume_bbl", "type": "number", "unit": "bbl"} in listed
    error = catalog.run("last_test.learn_misses", {})["refused"]["context"]["missing"]
    assert "value" not in [item["type"] for item in error]


@pytest.mark.parametrize("operation, name, wrong", [
    ("last_test.learn_misses", "wells", [PUMP_TEST]),
    ("last_test.learn_misses", "wells", {"W-1": PUMP_TEST}),
    ("last_test.learn_misses", "wells", {"W-1": ["x"]}),
    ("last_test.rate_now", "tests", PUMP_TEST),
    ("last_test.rate_now", "tests", [3]),
    ("last_test.rate_now", "tests", [{"type": "decline.Arps", "data": {}}]),
    ("changes.explain_change", "before", []),
    ("well.annulus_pressure", "level", "2000 ft"),
])
def test_a_wrong_structure_is_never_called_complete(operation, name, wrong):
    checked = catalog.check_inputs(operation, {name: wrong})
    assert checked["invalid"] or checked["unknown_inputs"] or any(
        item["input"].startswith(name) for item in checked["missing"]), checked


@pytest.mark.parametrize("question, expected", [
    ("entrada de agua del acuifero finito", "finite_aquifer."),
    ("hay datos malos en las pruebas", "quality.check_tests"),
])
def test_questions_from_the_review_find_their_operation(question, expected):
    found = [match["operation"] for match in catalog.find(question, 3)["matches"]]
    assert any(name.startswith(expected) for name in found), found
