"""Series rejections carry their stable reason as both message and ``code``."""
from ..._errors import WellkitError


class SeriesError(WellkitError):
    def __init__(self, code: str):
        self.code = code
        super().__init__(code)
