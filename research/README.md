# Compare two Wellkit installations

**English** · [Español](README.es.md)

Use this checkout as the trusted protocol. Build the candidate separately. Choose a [workflow](../specs/catalog.toml), read its active contracts and state the hypothesis, intended use, metric, acceptable error, selection rule and budget before searching. Keep notes, downloads, private data and failed variants outside Git.

## Reproduce a comparison

This example evaluates the published 0.3.2 interface and the current checkout under one Python version. Run from the repository root with uv and a POSIX shell. The temporary environments may be recreated. Study records persist in `~/.wellkit/lab` or in an external directory selected by `WELLKIT_LAB_HOME`.

```sh
work=$(mktemp -d)
uv venv --python 3.11 "$work/base"
uv venv --python 3.11 "$work/candidate"
uv pip install --python "$work/base/bin/python" wellkit==0.3.2
uv build --wheel --out-dir "$work/dist"
uv pip install --python "$work/candidate/bin/python" "$work"/dist/*.whl
"$work/base/bin/python" tools/lab.py run pilot base --python "$work/base/bin/python"
"$work/base/bin/python" tools/lab.py run pilot trial --python "$work/candidate/bin/python"
"$work/base/bin/python" tools/lab.py compare pilot base trial
"$work/base/bin/python" tools/lab.py export pilot base trial --output "$work/evidence.json"
```

Use a fresh study name to repeat the example. Each run has a 60-second default evaluation budget (`--timeout`). Exit 0 records a pass, 1 records a scientific failure, and 2 signals a setup or record error. The tool refuses overwrites. Run labels identify installations locally. Record the source commit, wheel hash and environment lock separately for reconstruction. The package digest covers installed files excluding bytecode caches.

## Interpret and share

The [fixed protocol](../evaluation/evaluate.py) checks shared public behavior, including analytic tank depletion, calendar volumes, gas scaling, IDW and radial transit. It uses exact zeros and a relative rounding allowance of 1e-12 for these well-scaled synthetic cases. Review each new tolerance against the scale and conditioning of its problem. See [the acceptance cases](../specs/workflow-controls.md). A pass applies to the tested inputs. Compare accuracy or speed on a separately specified metric before claiming improvement.

The export contains measurements in protocol order, fingerprints, Python version and completed run count including the baseline. Inspect it before sharing. Include the question, source revisions, data rights, selection history, failed attempts relevant to interpretation, independent confirmation and reproduction command in a selected study under `research/studies/`. A public reproducer uses publishable synthetic data. Keep customer data and private validation in the investigator's environment. Archive large public inputs externally with version, license and checksum.

Use an approved evaluator on both installations. PR verification also runs the base evaluator when present. A new protocol needs independent review and a fresh baseline. An isolated Python import path does not sandbox arbitrary candidate code. Run trusted builds locally. Field claims require appropriate independent observations. [Adaptive reuse of evaluation data](https://doi.org/10.1126/science.aaa9375) · [Reproducibility](https://doi.org/10.1371/journal.pcbi.1003285)

[Design a production forecast comparison](production-forecasting.md) · [Backtest monthly oil forecasts with Wellkit Lab](dca.md)
