"""Series rejections carry a machine-readable reason."""
from ..._errors import WellkitError


class SeriesError(WellkitError):
    def __init__(self, code: str, message: str | None = None, *, field: str | None = None):
        super().__init__(message or code, code=code, field=field)
