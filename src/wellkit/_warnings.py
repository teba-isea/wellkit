"""Stability marks and warnings at experimental API boundaries."""

from contextlib import contextmanager
from contextvars import ContextVar
from sys import _getframe, modules
from types import FunctionType, ModuleType
from typing import TYPE_CHECKING
from warnings import warn

from ._boundary import accepts_numpy, convert_when_built
from ._registry import OPERATIONS, tier_of


class ExperimentalWarning(UserWarning):
    """The Wellkit API being used may change in any minor release."""


_warned: set[str] = set()
_used: ContextVar[list[str] | None] = ContextVar("wellkit_experimental_use", default=None)


def _warn_experimental(message: str, *, once: str, stacklevel: int | None = None) -> None:
    """Warn once. Without ``stacklevel`` the warning names the user's line."""
    used = _used.get()
    if used is not None:
        used.append(message)
        return
    if once in _warned:
        return
    warn(
        f"{message} "
        "See https://github.com/teba-isea/wellkit/blob/main/docs/stability.md",
        ExperimentalWarning,
        stacklevel=_caller_level() - 1 if stacklevel is None else stacklevel,
    )
    _warned.add(once)


def _caller_level() -> int:
    """The ``stacklevel`` with which a helper called by the current function names the user's line.

    It is the first line outside Wellkit, however deep the call came from.
    """
    level, frame = 2, _getframe(1)
    # The globals name the module also for the __init__ that dataclass writes, which has no file.
    while frame is not None and frame.f_globals.get("__name__", "").partition(".")[0] == "wellkit":
        level, frame = level + 1, frame.f_back
    return level


@contextmanager
def _record_experimental_use():
    """List the experimental warnings of a block instead of issuing them.

    ``wellkit.call`` refuses a result that used an experimental option its registry entry forgot.
    """
    used: list[str] = []
    token = _used.set(used)
    try:
        yield used
    finally:
        _used.reset(token)


def _export_stability(module: ModuleType, name: str) -> str:
    """Tier of one export: its registry entry, or its module's tier for an alias or a protocol."""
    namespace = vars(module)
    return tier_of(f"{namespace['__name__'].rpartition('.')[2]}.{name}") or namespace["__stability__"]


def _mark_tiers(module: str) -> None:
    """Set ``__stability__`` on the functions and classes that a public module exports.

    The stable functions and the records also start to accept NumPy numbers here.
    """
    namespace = vars(modules[module])
    for name in namespace["__all__"]:
        export = namespace[name]
        if not isinstance(export, (type, FunctionType)):
            continue
        tier = _export_stability(modules[module], name)
        if isinstance(export, type):
            convert_when_built(export)
        elif tier == "stable" and f"{module.rpartition('.')[2]}.{name}" in OPERATIONS:
            export = namespace[name] = accepts_numpy(export, module)
        export.__stability__ = tier  # type: ignore[attr-defined]


class _ExperimentalModule(ModuleType):
    def __getattribute__(self, name: str):
        value = super().__getattribute__(name)
        if name.startswith("_"):
            return value
        namespace = vars(self)
        if name in namespace["__all__"] and _export_stability(self, name) == "experimental":
            module = namespace["__name__"]
            _warn_experimental(
                f"{module} still has experimental API that may change in any minor release. "
                f"Accessed experimental export {module}.{name}.",
                once=module,
            )
        return value


def _warn_on_experimental_exports(module: str) -> None:
    _mark_tiers(module)
    modules[module].__class__ = _ExperimentalModule


if TYPE_CHECKING:
    _experimental_property = property
else:
    class _experimental_property(property):
        """A property that the stability tables list as experimental. Reading it emits no warning."""

        __stability__ = "experimental"
