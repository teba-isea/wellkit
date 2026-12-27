"""Every numeric input and output field of a stable operation says what it is measured in."""

from typing import Literal, get_args, get_origin

from wellkit._call import _binding
from wellkit._registry import OPERATIONS
from wellkit._units import _ENTRIES, unit_of
from wellkit.serialize import _NAMES, _export, _record_fields


def _numeric(hint):
    if hint in (int, float):
        return True
    if get_origin(hint) is Literal:
        return False
    return any(_numeric(item) for item in get_args(hint) if item is not Ellipsis)


def _records(hint, found):
    if hint in _NAMES:
        if hint not in found:
            found.add(hint)
            for item in _record_fields(hint).values():
                _records(item, found)
    elif get_origin(hint) is not Literal:
        for item in get_args(hint):
            if type(item) is not list:
                _records(item, found)


def _fields():
    """(owner, field) of every numeric leaf, and the operations whose result has no annotation."""
    fields, records, unannotated = [], set(), []
    for name, operation in OPERATIONS.items():
        signature, hints = _binding(name)
        for parameter in signature.parameters:
            _records(hints.get(parameter), records)
            if _numeric(hints.get(parameter)):
                fields.append((name, parameter))
        for record in operation.records:
            _records(_export(record if "." in record else f"{name.split('.')[0]}.{record}"), records)
        if "return" not in hints:
            unannotated.append(name)
        else:
            _records(hints["return"], records)
            if _numeric(hints["return"]):
                fields.append((name, "return"))
    fields.extend((_NAMES[record], field) for record in records
                  for field, hint in _record_fields(record).items() if _numeric(hint))
    return fields, unannotated


def test_every_numeric_field_states_or_lists_a_unit():
    fields, _ = _fields()
    assert sorted(f"{owner}.{field}" for owner, field in fields if unit_of(owner, field) is None) == []


def test_an_unannotated_result_is_described():
    # An operation without a return annotation returns records it names, or has an entry.
    _, unannotated = _fields()
    assert [name for name in unannotated if not OPERATIONS[name].records
            and (f"{name}.return", "value") not in _ENTRIES] == []


def test_no_entry_is_left_from_a_removed_field():
    fields, _ = _fields()
    known = set(fields) | {(f"{name}.return", "value") for name in OPERATIONS}
    assert sorted(set(_ENTRIES) - known) == []


def test_compound_units_are_not_read_as_their_last_word():
    for field, unit in (("gas_rate_mscf_day", "Mscf/d"), ("gor_scf_bbl", "scf/bbl"),
                        ("productivity_index_m3_s_pa", "m3/s/Pa"),
                        ("displacement_bpd_per_rpm", "bbl/d per rpm"),
                        ("shut_in_pseudo_pressure_psia2_cp", "psia2/cP")):
        assert unit_of("any", field) == unit
