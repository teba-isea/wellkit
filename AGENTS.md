# Working on Wellkit

- Keep calculations in `src/wellkit` and independent numerical checks in `evaluation/`. The wheel contains the library only.
- For scientific changes, cite the source and equation, document units, assumptions, domain and uncertainty, and add an independent expectation through the installed public API. Keep acceptance changes separate from the candidate being assessed.
- Use synthetic cases and examples by default. Cite published cases when using them. Run `uv sync --locked`, `uv run pytest -n auto`, `uv run ruff check` and the affected examples. Verify the installed wheel outside the checkout.
- Write specifications and technical documentation in English.
- Before changing a method, its documentation or a version, or opening a pull request, read `CONTRIBUTING.md`.

## Agent skills

### Issue tracker

Issues, tickets and feature specs live in GitHub Issues on the public repo `teba-isea/wellkit`. Method contracts stay in `specs/`. See `docs/agents/issue-tracker.md`.

### Triage labels

The five default labels: `needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`. See `docs/agents/triage-labels.md`.

### Domain docs

Single-context: `GLOSSARY.md` and `docs/adr/` at the repo root. See `docs/agents/domain.md`.
