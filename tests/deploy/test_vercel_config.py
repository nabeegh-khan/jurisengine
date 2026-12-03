"""DESIGN 5.12 step 3, test 1: the function region is pinned to Montréal, so the host's default
(`iad1`, United States) can never be deployed silently."""
from shipped import exclude_glob, vercel_config


def _keys(node, path=()):
    if isinstance(node, dict):
        for key, value in node.items():
            yield path + (key,)
            yield from _keys(value, path + (key,))
    elif isinstance(node, list):
        for value in node:
            yield from _keys(value, path)


def test_vercel_json_pins_yul1():
    assert vercel_config()["regions"] == ["yul1"]


def test_no_other_key_names_a_region():
    region_keys = [p for p in _keys(vercel_config()) if "region" in p[-1].lower()]
    assert region_keys == [("regions",)]


def test_the_exclude_glob_fits_the_hosts_length_limit():
    """The host refuses an `excludeFiles` longer than 256 characters (host CLI error
    INVALID_VERCEL_CONFIG, seen on a local build on 13 Nov 2026)."""
    assert len(exclude_glob()) <= 256
