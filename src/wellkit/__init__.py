"""Petroleum engineering methods built from public sources."""
from importlib import import_module as _import_module
from importlib.metadata import PackageNotFoundError, version as _version
from typing import TYPE_CHECKING

from ._errors import WellkitError

try:
    __version__ = _version("wellkit")
except PackageNotFoundError:  # running from a source tree without installation
    __version__ = "0+unknown"

if TYPE_CHECKING:
    from ._call import call as call
    from .serialize import dumps as dumps, from_dict as from_dict, loads as loads, to_dict as to_dict

__all__ = ["WellkitError", "__version__", "call", "dumps", "from_dict",
           "loads", "to_dict"]
_LAZY_MODULES = {"decline", "production", "series", "serialize", "typewell"}


def __getattr__(name):
    if name == "ExperimentalWarning":
        raise ImportError("wellkit.ExperimentalWarning was removed: Wellkit does not warn about "
                          "maturity, and docs/stability.md lists what is experimental. Remove the "
                          "filter or the import that names it", name=__name__)
    if name in _LAZY_MODULES:
        value = _import_module(f".{name}", __name__)
    elif name == "call":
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
    return sorted(globals().keys() | set(__all__) | _LAZY_MODULES)
