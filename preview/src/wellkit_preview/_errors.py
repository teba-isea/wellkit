"""Refusals in the words of Wellkit. A copy of the helpers that Wellkit keeps private."""

from fractions import Fraction
import math

from wellkit import WellkitError


def _number_text(value):
    """Write a number exactly; mark a rational rounded to the nearest float with "about"."""
    if isinstance(value, Fraction):
        try:
            rounded = float(value)
        except OverflowError:
            rounded = 0.0
        if value and not rounded:
            # Outside the float range: math.log10 accepts integers of any size.
            power = math.log10(abs(value.numerator)) - math.log10(value.denominator)
            exponent = math.floor(power)
            digits = round(10 ** (power - exponent), 3)
            return f"about {'-' if value < 0 else ''}{digits}e{exponent:+d}"
        return ("" if rounded == value else "about ") + _number_text(rounded)
    text = repr(value)
    return text[:-2] if text.endswith(".0") else text


def _show(value):
    """``repr`` with rationals written as decimals, including inside containers."""
    if isinstance(value, Fraction):
        return _number_text(value)
    if type(value) is list:
        return f"[{', '.join(map(_show, value))}]"
    if type(value) is tuple:
        return f"({', '.join(map(_show, value))}{',' if len(value) == 1 else ''})"
    if type(value) is dict:
        return "{" + ", ".join(f"{_show(k)}: {_show(v)}" for k, v in value.items()) + "}"
    return repr(value)


class _ValueRejection(WellkitError):
    """Report a rejected value and its constraint at the point of validation."""

    _UNITS = {
        "_f": "°F", "_c": "°C", "_rankine": "°R", "_k": "K",
        "_psia": "psia", "_mpa": "MPa", "_kpa": "kPa",
        "_per_psi": "1/psi", "_per_kpa": "1/kPa",
        "_weight_percent": "wt%", "_molality": "mol/kg", "_mg_l": "mg/L",
        "_kg_per_mol": "kg/mol", "_m": "m", "_m3_per_mol": "m³/mol",
        "_g_mol": "g/mol", "_kg_mol": "kg/mol", "_m3_mol": "m³/mol",
        "_lbm_ft3": "lbm/ft³", "_g_cm3": "g/cm³", "_kg_m3": "kg/m³",
        "_rb_scf": "RB/scf", "_rb_stb": "RB/STB", "_scf_stb": "scf/STB",
        "_rcf_scf": "rcf/scf", "_m3_m3": "m³/m³",
        "_pa_s": "Pa·s", "_cp": "cP", "_api": "°API", "_mol_m3": "mol/m³",
        "_pa_s_m3_per_mol": "Pa·s·m³/mol",
    }

    def __init__(self, code, field, value, expected, *, unit=None):
        if unit is None:
            # The longest suffix wins: "cg_per_kpa" is 1/kPa, not kPa.
            unit = max(((len(suffix), label) for suffix, label in self._UNITS.items()
                        if field.endswith(suffix)), default=(0, ""))[1]
        self.value = value
        self.expected = expected
        self.unit = unit
        try:
            shown = _show(value)
        except (ValueError, TypeError, RecursionError):
            # Python may limit decimal conversion of very large integers.
            shown = f"<{value.bit_length()}-bit integer>" if type(value) is int else object.__repr__(value)
        given = f"{shown} {unit}" if unit else shown
        super().__init__(f"{code}: {field} = {given}. Expected {expected}", code=code, field=field)


class _naming:
    """Name the month, or another date, that a refusal raised inside the block is about.

    Only the message changes. The code, field, context and refused input do not.
    """

    def __init__(self, at, key="month"):
        self.at, self.key = at, key

    def __enter__(self):
        return self

    def __exit__(self, kind, error, trace):
        if isinstance(error, WellkitError) and error.args and str(self.at) not in str(error):
            error.args = (f"{error.args[0]} ({self.key} {self.at})", *error.args[1:])
