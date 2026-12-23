"""Stability marks and warnings at experimental API boundaries."""

from functools import wraps
from sys import modules
from types import ModuleType
from typing import Callable, ParamSpec, TypeVar
from warnings import warn


class ExperimentalWarning(UserWarning):
    """The Wellkit API being used may change in any minor release."""


_warned: set[str] = set()
_P = ParamSpec("_P")
_R = TypeVar("_R")


def _warn_experimental(message: str, *, once: str, stacklevel: int = 3) -> None:
    if once in _warned:
        return
    warn(
        f"{message} "
        "See https://github.com/teba-isea/wellkit/blob/main/docs/stability.md",
        ExperimentalWarning,
        stacklevel=stacklevel,
    )
    _warned.add(once)


def _export_stability(module: ModuleType, name: str) -> str:
    namespace = vars(module)
    return getattr(namespace[name], "__stability__", namespace["__stability__"])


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
    modules[module].__class__ = _ExperimentalModule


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
