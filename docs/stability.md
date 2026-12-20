# API stability

Each public module declares its tier in `__stability__`.

| Module | Tier |
| --- | --- |
| `wellkit.production` | stable |
| `wellkit.decline` | stable |
| `wellkit.typewell` | stable |
| `wellkit.series` | stable |
| `wellkit.fluids` | experimental |
| `wellkit.reservoir` | experimental |
| `wellkit.spatial` | experimental |
| `wellkit.sweep` | experimental |
| `wellkit.patterns` | experimental |

The public API of these nine modules consists of the names they export through
`__all__`. Names beginning with an underscore and everything under
`wellkit._kernels` are private. At the package root, `wellkit.WellkitError`
is the error type, `wellkit.ExperimentalWarning` is the warning category,
and `wellkit.__version__` reports the installed package version. The
`__stability__` attribute is module metadata.

## Stable modules

Starting with the 0.x series, Wellkit issues a `DeprecationWarning` for at
least one minor release before removing stable public API or changing it
incompatibly. For example, an API deprecated in 0.5.0 can be removed in
0.6.0 at the earliest.

## Experimental modules

Any minor release may change an experimental module, including its public
API. The first import of each experimental module in a Python process emits
`wellkit.ExperimentalWarning`, a subclass of `UserWarning`. Importing
`wellkit` or a stable module is silent.

Use Python's standard warnings filter before importing an experimental
module to silence this category.

```python
import warnings

from wellkit import ExperimentalWarning

warnings.filterwarnings("ignore", category=ExperimentalWarning)

from wellkit import fluids
```

## Promotion to stable

An experimental module can become stable when all three conditions hold.

1. Its methods accept plain data and return deterministic, serializable
   results that include diagnostics and the method version.
2. Its specifications are in English and cite their sources.
3. A consuming product needs the API.
