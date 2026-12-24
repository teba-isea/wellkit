"""Stability marks and warnings at experimental API boundaries."""

from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps
from sys import modules
from types import FunctionType, ModuleType
from typing import TYPE_CHECKING, Callable, ParamSpec, TypeVar
from warnings import warn

from ._registry import tier_of


class ExperimentalWarning(UserWarning):
    """The Wellkit API being used may change in any minor release."""


_warned: set[str] = set()
_used: ContextVar[list[str] | None] = ContextVar("wellkit_experimental_use", default=None)
_P = ParamSpec("_P")
_R = TypeVar("_R")


def _warn_experimental(message: str, *, once: str, stacklevel: int = 3) -> None:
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
        stacklevel=stacklevel,
    )
    _warned.add(once)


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
    """Set ``__stability__`` on the functions and classes that a public module exports."""
    namespace = vars(modules[module])
    for name in namespace["__all__"]:
        if isinstance(namespace[name], (type, FunctionType)):
            namespace[name].__stability__ = _export_stability(modules[module], name)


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


def _experimental_method(method: Callable[_P, _R]) -> Callable[_P, _R]:
    receiver_name = method.__code__.co_varnames[0]

    @wraps(method)
    def wrapped(*args: _P.args, **kwargs: _P.kwargs) -> _R:
        receiver = args[0] if args else kwargs.get(receiver_name)
        if receiver is None:
            return method(*args, **kwargs)
        cls = receiver if isinstance(receiver, type) else type(receiver)
        name = f"{cls.__module__}.{cls.__name__}.{method.__name__}"
        _warn_experimental(f"{name} is experimental and may change in any minor release.", once=name)
        return method(*args, **kwargs)

    vars(wrapped)["__stability__"] = "experimental"
    return wrapped
