# Hybrid retrieval runs, 17 Nov 2026 (DESIGN 5.33)

In-memory adapter, extractive generator, as of 2026-11-12, main 2202316 plus this branch (every run and score file here regenerated 17 Nov 2026 09:00-09:09 after verifier pass 1 on #203; only seed-hybrid-2.jsonl changed bytes, its q18 dense list).
Corpus vectors: `python -m jurisengine.embed --fixtures data/corpus --out vectors-17nov.jsonl --batch 128`,
openai/text-embedding-3-small through OpenRouter, 4,877 provisions, 17 Nov 2026; the file (151,630,860 bytes)
is not committed; SHA-256 c16ea0c223060a4c90d6aa8ecf1c0553b8870b7f5ef65dfd5d96f72ca7973288.

For each set (dev split `data/dev`, probe set `data/probes`, evaluation set `data/seed`):

    python -m jurisengine.service.cli run --fixtures data/corpus --seed data/seed [--questions data/SET] --as-of 2026-11-12 --out SET-keyword.jsonl
    python -m jurisengine.service.cli run (same options) --retrieval hybrid --embeddings vectors-17nov.jsonl --out SET-hybrid.jsonl
    python -m jurisengine.harness --run SET-MODE.jsonl --fixtures data/corpus --seed data/seed [--questions data/SET] --adapter in-memory
    python -m jurisengine.harness.ranking_recall --run SET-MODE.jsonl --questions data/SET

`SET-hybrid-2.jsonl` and `SET-hybrid-3.jsonl` are the same hybrid run repeated in new processes (new
embedding calls for every question that reaches the dense step), for the determinism check. `tests/test_hybrid_eval.py` recomputes
every figure in docs/EVAL.md from these files.
