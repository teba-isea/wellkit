# Contributing to Wellkit

**English** · [Español](CONTRIBUTING.es.md)

Wellkit is a Python library of petroleum engineering methods built only from public sources. Every method has a written contract, synthetic cases and tests. This guide explains how to propose a change that fits that model. By taking part you agree to follow the [Code of Conduct](CODE_OF_CONDUCT.md). To report a security problem, follow the [security policy](SECURITY.md), not a public issue.

## What you can contribute

- Bug reports with a small synthetic input, the result you got and the result you expected.
- Fixes to existing methods, with a test that fails before the fix.
- New methods or extensions of a method's domain, following the spec-first rule below.
- Corrections and clarifications to the guides, the API reference and the specs.

For a new method or a larger change, open an issue first. Name the method and the public source you plan to use.

## Set up and run the tests

You need [uv](https://docs.astral.sh/uv/) and Git. uv installs a suitable Python (3.11 or later) if you have none. Fork the repository on GitHub, clone your fork and work on a branch. From the repository root:

```sh
uv sync --locked
uv run pytest
```

`uv sync --locked` creates `.venv` from `uv.lock` and installs Wellkit in editable mode with the development tools. `uv run pytest` runs the whole suite. To run one file, pass its path:

```sh
uv run pytest tests/test_sepd.py
```

CI builds a wheel, installs it in a clean environment outside the checkout and runs the same tests on Ubuntu and macOS with Python 3.11 and 3.14. The package has no runtime dependencies, and CI checks that the wheel declares none. Do not add one.

## Spec first

Every new or changed method ships with four things in the same pull request.

1. **A spec in [`specs/`](specs/index.md).** Start from [`specs/template.md`](specs/template.md). Define inputs, units, rules, outputs and rejections. Cite a public, verifiable source for each formula: a DOI, a public paper, a thesis or a textbook with edition and page. Record any decision the source does not make. Add a row to [`specs/index.md`](specs/index.md).
2. **Synthetic cases in [`specs/cases/`](specs/cases/).** A self-contained JSON file with explicit inputs and expected results or rejection codes. Cover nominal cases, limits and rejections. Compute the expected numbers with an independent oracle, such as a closed form, a series or high-precision `Decimal` arithmetic. Never take them from the code under test. [`specs/cases/sepd.json`](specs/cases/sepd.json) names its oracle in the file.
3. **Tests that reproduce the spec's numbers.** Add `tests/test_<name>.py`. Load the JSON from `specs/cases/` and compare with the tolerance the spec declares. Also test validation and the documented limits.
4. **A route through the public API.** Expose the method from one of the eight public modules and document it in the matching page of [`docs/python-api/`](docs/python-api/README.md). Code under `wellkit._kernels` is private. [`tests/test_api_coverage.py`](tests/test_api_coverage.py) fails if a kernel function has no public route and is not listed in `INTERNAL`. A new capability line in [`TODO.md`](TODO.md) also needs its route in `ROUTES` in that file.

Follow the conventions in the [Python API reference](docs/python-api/README.md). Inputs are plain Python values and results are frozen records. Units are in the names. An argument that changes the meaning of a result has no default. Every rejection raises `wellkit.WellkitError`.

## What we do not accept

- Real field data, or any data you are not free to publish. Cases and examples use synthetic data only.
- Formulas, coefficients or tables from sources that cannot be cited and checked by others, such as internal reports, proprietary software or private correspondence.
- Long verbatim copies of copyrighted text, tables or figures. Cite the source and write the method in your own words. A formula restated in a spec is fine.
- Code copied from projects under licenses that are not compatible with Apache-2.0.

## Documentation languages

The README, the guides in [`docs/`](docs/methods.md) and this guide exist in English (`.md`) and Spanish (`.es.md`). If you change one, change the other in the same pull request, with the language switcher at the top of each. The specs are written in Spanish and the API reference in [`docs/python-api/`](docs/python-api/README.md) in English. Edit them in their current language. If you cannot write one of the languages, say so in the pull request and ask for help.

## Pull requests

- One change per pull request. Keep refactors, formatting and new methods in separate pull requests.
- Title in the form `type(scope): subject`, for example `fix(api): preserve exact results and validate public inputs` or `docs(decline): align monthly forecast contract with Wellkit`. Common types are `feat`, `fix`, `docs`, `test`, `refactor`, `build` and `chore`. The scope is the public module or area you change.
- Explain why the change is needed and how you checked it. Link the issue if there is one.
- CI must be green before review.

## Sign your commits (DCO)

Wellkit uses the [Developer Certificate of Origin](https://developercertificate.org) (DCO). By signing off, you state that you wrote the change or have the right to submit it under the project's license. Each commit needs a line like this at the end of its message, with your real name and the email of your Git identity:

```text
Signed-off-by: Your Name <you@example.com>
```

`git commit -s` adds the line for you:

```sh
git commit -s -m "docs(fluids): state the units of gas density"
```

To sign off the last commit, amend it. To sign off the last three, rebase them:

```sh
git commit --amend --no-edit -s
git rebase --signoff HEAD~3
```

Pull requests with unsigned commits are not merged.

## License

Wellkit is licensed under the [Apache License 2.0](https://www.apache.org/licenses/LICENSE-2.0). Your contribution is licensed under the same terms (inbound = outbound), as section 5 of the license states. You keep the copyright to your work.
