"""Loader: statute fixtures, then seed CSVs, in one transaction (DESIGN 3)."""
from collections.abc import Iterable
from pathlib import Path

from .fixtures import load_fixtures
from .seed import SEED_ORDER, LoadError, load_seed


def load_all(conn, fixture_paths: Iterable[Path], seed_dir: Path) -> None:
    """Fixtures then seed in one transaction: any bad row rolls everything back."""
    with conn.transaction():
        load_fixtures(conn, fixture_paths)
        load_seed(conn, seed_dir)


__all__ = ["SEED_ORDER", "LoadError", "load_all", "load_fixtures", "load_seed"]
