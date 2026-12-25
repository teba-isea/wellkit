"""Series rejections carry a machine-readable reason."""
from ..._errors import WellkitError
from ..._validation import shown


class SeriesError(WellkitError):
    def __init__(self, code: str, message: str | None = None, *, field: str | None = None):
        super().__init__(message or code, code=code, field=field)


def refused(code: str, value, expected: str) -> SeriesError:
    """The refusal of one value, which the message shows."""
    return SeriesError(code, f"{code}: got {shown(value)}. Expected {expected}")
