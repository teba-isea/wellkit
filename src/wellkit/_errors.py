"""The single exception type for rejected inputs and unsupported requests."""


class WellkitError(ValueError):
    """A request the library rejects: invalid input, unsupported domain or failed solve.

    It subclasses ``ValueError`` so existing ``except ValueError`` handlers still work.
    ``code`` is a stable machine-readable reason when the method defines one.
    """

    code: str | None = None

    def __init__(self, *args: object, code: str | None = None):
        super().__init__(*args)
        if code is not None:
            self.code = code
