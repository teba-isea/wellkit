"""Petroleum engineering methods built from public sources."""
from importlib.metadata import PackageNotFoundError, version as _version
from typing import TYPE_CHECKING

from ._errors import WellkitError
from ._warnings import ExperimentalWarning

try:
    __version__ = _version("wellkit")
except PackageNotFoundError:  # running from a source tree without installation
    __version__ = "0+unknown"

if TYPE_CHECKING:
    from ._call import call as call
    from .serialize import dumps as dumps, from_dict as from_dict, loads as loads, to_dict as to_dict

__all__ = ["ExperimentalWarning", "WellkitError", "__version__", "call", "dumps", "from_dict",
           "loads", "to_dict"]


def __getattr__(name):
    if name == "call":
        from ._call import call
        value = call
    elif name in {"dumps", "from_dict", "loads", "to_dict"}:
        from . import serialize
        value = getattr(serialize, name)
    else:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    globals()[name] = value
    return value


def __dir__():
    return sorted(globals().keys() | set(__all__))
