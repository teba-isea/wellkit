"""Petroleum engineering methods built from public sources."""
from importlib.metadata import PackageNotFoundError, version as _version

from ._errors import WellkitError
from ._warnings import ExperimentalWarning

try:
    __version__ = _version("wellkit")
except PackageNotFoundError:  # running from a source tree without installation
    __version__ = "0+unknown"

from .serialize import dumps, from_dict, loads, to_dict
from ._call import call

__all__ = ["ExperimentalWarning", "WellkitError", "__version__", "call", "dumps", "from_dict",
           "loads", "to_dict"]
