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
