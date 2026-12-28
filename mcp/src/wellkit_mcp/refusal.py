"""How every part of the server refuses a request."""

from wellkit import WellkitError


def refuse(code, message):
    raise WellkitError(message, code=code)
