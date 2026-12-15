# Contributing to Wellkit

**English** · [Español](CONTRIBUTING.es.md)

Wellkit is a Python library of petroleum engineering methods built only from public sources. Every method has a written contract, synthetic cases and tests. This guide explains how to propose a change that fits that model. By taking part you agree to follow the [Code of Conduct](CODE_OF_CONDUCT.md). To report a security problem, follow the [security policy](SECURITY.md), not a public issue.

## What you can contribute

- Bug reports with a small synthetic input, the result you got and the result you expected.
- Fixes to existing methods, with a test that fails before the fix.
- New methods or extensions of a method's domain, following the spec-first rule below.
- Corrections and clarifications to the guides, the API reference and the specs.

For a new method or a larger change, open an issue first. Name the method and the public source you plan to use.

## From a use case to a library change

Start with something a developer is trying to do. In the issue or pull request, describe the input, the expected result, and where the current workflow gets in the way. Use a small synthetic case. If a guide or example solves the problem, change that first.

- **Example:** uses a documented API to do something useful. Put the runnable script in `examples/` and check that it works against an installed wheel.
- **Experiment:** tries a capability Wellkit does not offer yet. If it is useful to review publicly, put a runnable prototype in `research/studies/` with the question, synthetic inputs, command, findings, and limitations. Keep it outside `src/wellkit/` and the wheel. It has no compatibility promise. Do not include anything you cannot publish.
- **Public method:** solves a demonstrated use case with a contract callers can rely on. Before promoting a prototype, show how a caller will use it, declare units and assumptions, and verify both expected results and rejections. Follow [Spec first](#spec-first) and have someone other than the author review it before merging.

When fixing confusing behavior in a published API, add a regression test that uses the documented import and reports what changed for callers. Leave experiments out of release instructions until they become supported methods.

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

CI builds a wheel, installs it in a clean environment outside the checkout and runs the same tests on Ubuntu and macOS with Python 3.11 and 3.14. Declare runtime libraries in `pyproject.toml`, explain their scientific or maintenance benefit, and update `uv.lock`. Keep tools used only for research or tests out of runtime requirements.

## Spec first

Every new or changed method ships with four things in the same pull request.

1. **A spec in [`specs/`](specs/index.md).** Start from [`specs/template.md`](specs/template.md). Define inputs, units, rules, outputs and rejections. Cite a public, verifiable source for each formula: a DOI, a public paper, a thesis or a textbook with edition and page. Record any decision the source does not make. Add a row to [`specs/index.md`](specs/index.md).
2. **Synthetic cases in [`specs/cases/`](specs/cases/).** A self-contained JSON file with explicit inputs and expected results or rejection codes. Cover nominal cases, limits and rejections. Compute the expected numbers with an independent oracle, such as a closed form, a series or high-precision `Decimal` arithmetic. Never take them from the code under test. [`specs/cases/sepd.json`](specs/cases/sepd.json) names its oracle in the file.
3. **Tests that reproduce the spec's numbers.** Add `tests/test_<name>.py`. Load the JSON from `specs/cases/` and compare with the tolerance the spec declares. Also test validation and the documented limits.
4. **A route through the public API.** Expose the method from the appropriate public module and document it in the matching page of [`docs/python-api/`](docs/python-api/README.md). Code under `wellkit._kernels` is private. [`tests/test_api_coverage.py`](tests/test_api_coverage.py) fails if a kernel function has no public route and is not listed in `INTERNAL`. Register the workflow, example and active contracts in [the catalog](specs/catalog.toml). Mark replaced contracts under `superseded`.

Follow the conventions in the [Python API reference](docs/python-api/README.md). Inputs are plain Python values and results are frozen records. Units are in the names. An argument that changes the meaning of a result has no default. Every rejection raises `wellkit.WellkitError`.

## What we do not accept

- Real field data, or any data you are not free to publish. Cases and examples use synthetic data only.
- Formulas, coefficients or tables from sources that cannot be cited and checked by others, such as internal reports, proprietary software or private correspondence.
- Long verbatim copies of copyrighted text, tables or figures. Cite the source and write the method in your own words. A formula restated in a spec is fine.
- Code copied from projects under licenses that are not compatible with Apache-2.0.

## Documentation languages

The README, the guides in [`docs/`](docs/methods.md) and this guide exist in English (`.md`) and Spanish (`.es.md`). If you change one, change the other in the same pull request, with the language switcher at the top of each. The specs are written in Spanish and the API reference in [`docs/python-api/`](docs/python-api/README.md) in English. Edit them in their current language. If you cannot write one of the languages, say so in the pull request and ask for help.

## Branches and releases

`main` is the only permanent development branch. Start each change from the latest `main`, open a pull request back to it and delete the working branch after merge. Name new branches for their purpose, for example `feat/pvt-gas-density`, `fix/decline-zero-rate`, `docs/forecast-examples` or `exp/pvt-correlation-range`. Existing branches can keep their names.

For an experiment, record the question and conclusion before closing the branch. If others should be able to reproduce it, submit the prototype and synthetic inputs under `research/studies/`. To ship a new method or a change to numerical results, keep the evidence described under [Spec first](#spec-first) in the same PR. Before merging, obtain a review from someone other than the author who can check the formula, units, domain and expected results. Record their approval in the PR.

Branch protection requires a pull request, the four CI matrix checks, DCO sign-off and resolved review conversations, including for administrators. Force pushes and branch deletion are blocked on `main`.

To release, tag the reviewed commit with `vX.Y.Z` matching the version in `pyproject.toml`. Record changes to numerical results in [CHANGELOG.md](CHANGELOG.md), identifying the method and affected inputs. If the project commits to supporting an older series, create a maintenance branch such as `maint/0.3.x` from its latest release tag, extend CI to cover it and apply relevant fixes to both supported lines.

Keep campaigns and downloads outside Git. [Wellkit Lab](research/README.md) compares two installations and exports selected evidence.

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

Wellkit is licensed under the [Apache License 2.0](LICENSE). Your contribution is licensed under the same terms (inbound = outbound), as section 5 of the license states. You keep the copyright to your work.
