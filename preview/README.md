# wellkit-preview

Methods of [Wellkit](https://github.com/teba-isea/wellkit) that are not in the library because the
evidence for them is not enough yet. Nothing here is stable: a method can change or be removed in
any version. **The package is not published.** Install it from a checkout of the repository, after
Wellkit:

```sh
uv pip install . ./preview
```

Each document says why the method is not in Wellkit and which data would bring it back.

| Method | Document |
| --- | --- |
| `wellkit_preview.fluids.heavy_oil` | [Heavy oil](docs/heavy-oil.md) |
| `wellkit_preview.connectivity` | [Connectivity](docs/connectivity.md), [method](docs/connectivity-method.md) |
| `wellkit_preview.decline` | [Duong rate fit](docs/duong-rate-fit.md) and its comparison |
| `wellkit_preview.pcp` | [Operating check](docs/operating-check.md), [speed change](docs/speed-change.md) |
| `wellkit_preview.production_clock` | [Monthly interpolation](docs/monthly-interpolation.md) |
| `wellkit_preview.sweep` | [Anisotropic streamlines](docs/anisotropic-streamlines.md) and [fronts](docs/anisotropic-fronts.md) |
| `wellkit_preview.tubing` | [Tubing pressure with free gas](docs/gas-tubing.md) |

Inputs and errors follow Wellkit: units are in the names, NumPy numbers are accepted and refusals
are `wellkit.WellkitError`. The preview records have no `wellkit.dumps` form and `wellkit.call`
does not offer these methods.

## Test

```sh
uv sync --locked
uv pip install -e ./preview
uv run pytest preview/tests
```
