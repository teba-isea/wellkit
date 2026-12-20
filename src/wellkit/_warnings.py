"""Import warnings for Wellkit's experimental APIs."""

from warnings import warn


class ExperimentalWarning(UserWarning):
    """The imported Wellkit module may change in any minor release."""


_warned_modules: set[str] = set()


def _warn_experimental(module: str) -> None:
    if module in _warned_modules:
        return
    warn(
        f"{module} is experimental and may change in any minor release. "
        "See https://github.com/teba-isea/wellkit/blob/main/docs/stability.md",
        ExperimentalWarning,
        stacklevel=3,
    )
    _warned_modules.add(module)
