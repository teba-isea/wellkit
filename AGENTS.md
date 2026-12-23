# Working on Wellkit

- Keep calculations in `src/wellkit` and independent numerical checks in `evaluation/`. The wheel contains the library only.
- For scientific changes, cite the source and equation, document units, assumptions, domain and uncertainty, and add an independent expectation through the installed public API. Keep acceptance changes separate from the candidate being assessed.
- Use synthetic cases and examples by default. Cite published cases when using them. Run `uv sync --locked`, `uv run pytest` and the affected examples. Verify the installed wheel outside the checkout.
- Write specifications and technical documentation in English.
