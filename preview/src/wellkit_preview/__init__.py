"""Methods that are not in Wellkit yet, because the evidence for them is not enough.

Each may change or be removed in any version. Import the module that has the method, for
example ``from wellkit_preview import fluids``. Errors are ``wellkit.WellkitError``.
"""
from importlib.metadata import PackageNotFoundError, version as _version

try:
    __version__ = _version("wellkit-preview")
except PackageNotFoundError:  # running from a source tree without installation
    __version__ = "0+unknown"
