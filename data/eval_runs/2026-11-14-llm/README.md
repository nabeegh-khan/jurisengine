# llm_phrased against extractive, 14 Nov 2026 (DESIGN 5.23)

Branch feat/llm-generator, in-memory adapter, as of 2026-11-12. Run 2 (this folder's top level) is the configuration that ships: code cites and quotes the gated sections, prompt `llm_phrased.v2`. Run 1 (`run1-model-cites/`) let the model choose the citations; it is kept as the record of why that was dropped (docs/DECISIONS.md). `extractive-*.jsonl` are the extractive runs of the same sets (no model call; the copies in `run1-model-cites/` are identical).

Runs were made with the key in the process environment only (loaded from the git-ignored `.env`, never printed), the budget file `.claude/llm_costs_14nov.json` and a USD 5 cap. Commands (PowerShell, from the repository root; `$env:OPENROUTER_API_KEY` must be set first, by hand):

```
$env:PYTHONPATH="src"
$env:JRAG_COSTS_PATH=".claude\llm_costs_14nov.json"
$env:JRAG_COSTS_CAP="5"
python -m jurisengine.service.cli run --fixtures data\corpus --seed data\seed --as-of 2026-11-12 --generator llm_phrased --model flash-lite --out data\eval_runs\2026-11-14-llm\flash-lite-eval.jsonl
python -m jurisengine.service.cli run --fixtures data\corpus --seed data\seed --questions data\probes --as-of 2026-11-12 --generator llm_phrased --model flash-lite --out data\eval_runs\2026-11-14-llm\flash-lite-probes.jsonl
python -m jurisengine.harness.generator_compare --extractive data\eval_runs\2026-11-14-llm\extractive-eval.jsonl --llm data\eval_runs\2026-11-14-llm\flash-lite-eval.jsonl --fixtures data\corpus --model flash-lite
python -m jurisengine.harness --run data\eval_runs\2026-11-14-llm\flash-lite-eval.jsonl --fixtures data\corpus --seed data\seed --adapter memory
```

Same with `--model haiku`, and with `--questions data\probes` for the probe set. A rerun calls the model again and will not reproduce the run files byte for byte (temperature 0 does not promise identical text); the comparison and harness reports are regenerated from the committed run files. `compare-*.txt` and `harness-*.txt` hold those reports.
