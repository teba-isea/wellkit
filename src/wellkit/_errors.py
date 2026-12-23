"""The single exception type for rejected inputs and unsupported requests."""


class WellkitError(ValueError):
    """A request the library rejects: invalid input, unsupported domain or failed solve.

    It subclasses ``ValueError`` so existing ``except ValueError`` handlers still work.
    ``code`` is a stable machine-readable reason when the method defines one.
    """

    code: str | None = None
    field: str | None = None
    context: dict[str, object] | None = None

    def __init__(self, *args: object, code: str | None = None,
                 field: str | None = None, context: dict[str, object] | None = None):
        super().__init__(*args)
        if code is not None:
            self.code = code
        if field is not None:
            self.field = field
        if context is not None:
            self.context = context

    def to_dict(self) -> dict[str, object]:
        """Return the reason, human-readable message and any structured details."""
        from .serialize import _encode

        result = {"code": self.code, "message": str(self)}
        if self.field is not None:
            result["field"] = self.field
        if self.context is not None:
            result["context"] = _encode(self.context)
        return dict(sorted(result.items()))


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
    }

    def __init__(self, code, field, value, expected, *, unit=None):
        if unit is None:
            unit = next((label for suffix, label in self._UNITS.items() if field.endswith(suffix)), "")
        self.value = value
        self.expected = expected
        self.unit = unit
        try:
            shown = repr(value)
        except (ValueError, TypeError, RecursionError):
            # Python may limit decimal conversion of very large integers.
            shown = f"<{value.bit_length()}-bit integer>" if type(value) is int else object.__repr__(value)
        given = f"{shown} {unit}" if unit else shown
        super().__init__(f"{code}: {field} = {given}. Expected {expected}", code=code, field=field)
