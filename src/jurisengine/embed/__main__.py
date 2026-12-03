"""python -m jurisengine.embed --fixtures DIR --out FILE [--batch N]

Embeds every provision of the fixtures once (DESIGN 5.33) and writes the vectors file. The key
comes only from OPENROUTER_API_KEY; without it the command is an input error and writes nothing."""
import argparse
import os
import sys
from pathlib import Path

from ..service.embedding import KEY_ENV, EmbeddingError, OpenRouterEmbedder
from . import corpus_texts, write_vectors


def embedder_from_env():
    key = os.environ.get(KEY_ENV)
    return OpenRouterEmbedder(key) if key else None


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    embed = embedder_from_env()
    if embed is None:
        print(f"error: set {KEY_ENV} to embed the corpus", file=sys.stderr)
        return 2
    rows = corpus_texts(sorted(args.fixtures.glob("*.txt")))
    vectors = []
    try:
        for start in range(0, len(rows), args.batch):
            batch = rows[start:start + args.batch]
            vectors += embed([text for _, _, text in batch])
    except EmbeddingError as error:
        print(f"error: embedding failed ({error})", file=sys.stderr)
        return 1
    write_vectors(args.out, [(sid, lang, v) for (sid, lang, _), v in zip(rows, vectors)])
    print(f"embedded {len(rows)} provisions")
    return 0


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m jurisengine.embed")
    parser.add_argument("--fixtures", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--batch", type=int, default=64)
    return parser


if __name__ == "__main__":
    sys.exit(main())
