# Working on Wellkit

Start from the investigator's question in [the catalog](specs/catalog.toml). Read the linked contracts and run the workflow example. Resolve retired evidence through `superseded`. Public examples use synthetic inputs.

- Keep calculations in `src/wellkit`, independent numerical checks in `evaluation` and local experiment tooling in `tools`. The wheel contains the library only.
- Use [Wellkit Lab](.agents/skills/wellkit-lab/SKILL.md) for experiments. The [guide](research/README.md) explains which records are local and how to share one comparison.
- For scientific changes, cite the source and equation, document units, assumptions, domain and uncertainty, and add an independent expectation through the installed public API. Keep acceptance changes separate from the candidate being assessed.
- Run `uv sync --locked`, `uv run pytest`, and the affected examples. Follow [the contribution guide](CONTRIBUTING.md) for review, bilingual docs and DCO sign-off.
