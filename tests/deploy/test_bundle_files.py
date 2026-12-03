"""DESIGN 5.12 step 3, test 2: the function bundle holds what the app reads at run time and
nothing else of the project's: no tests, docs, workflows, scripts, schema, corpus, seed, probes,
build by-products or local settings dotfiles. The run-time files are taken from the code."""
from shipped import (ROOT, exclude_glob, excluded, expand_braces, generated_files, needed, runtime_paths, shipped,
                     shipped_files, tracked_files)

NEVER_SHIPPED = ("tests/", "docs/", ".github/", "scripts/", "db/", "data/corpus/", "data/seed/",
                 "data/probes/", "data/dev/", "data/shifts/")
# The package and the three root files the host needs; every data file or folder allowed beside
# them is derived from the code (shipped.runtime_paths), not listed here.
PACKAGE = "src/jurisengine/"
ROOT_FILES = ("app.py", "pyproject.toml", "vercel.json")

def test_the_glob_is_read_like_the_hosts():
    glob = "{tests/**,**/.env*,*.lock,data/c?rpus/**}"
    assert expand_braces(glob) == ["tests/**", "**/.env*", "*.lock", "data/c?rpus/**"]
    assert excluded("tests/web/test_x.py", glob)
    assert excluded(".env.local", glob) and excluded("a/b/.env", glob)
    assert excluded("uv.lock", glob) and not excluded("a/uv.lock", glob)
    assert excluded("data/corpus/x.txt", glob) and not excluded("data/demo/x.json", glob)
    assert not excluded("src/tests/x.py", glob)


def test_nothing_ships_from_the_folders_the_app_never_reads():
    leaked = [f for f in shipped_files() if f.startswith(NEVER_SHIPPED)]
    assert leaked == []


def test_no_env_file_ships_at_any_depth():
    candidates = [".env", ".env.local", ".env.production.local", "src/jurisengine/.env",
                  ".vercel/.env.production.local"]
    assert shipped(candidates, exclude_glob()) == []
    assert [f for f in shipped_files() if f.rsplit("/", 1)[-1].startswith(".env")] == []


def test_the_builds_by_products_do_not_ship():
    by_products = ["build/lib/jurisengine/__init__.py", "uv.lock", ".python-version",
                   "src/jurisengine.egg-info/PKG-INFO", "src/jurisengine/web/__pycache__/app.cpython-312.pyc",
                   ".pytest_cache/v/cache/nodeids"]
    assert shipped(by_products, exclude_glob()) == []


def test_a_file_is_needed_only_as_package_code_root_file_or_run_time_data():
    runtime = ("data/terms/term_pair.csv", "locales")
    assert needed("src/jurisengine/web/app.py", runtime, PACKAGE, ROOT_FILES)
    assert needed("vercel.json", runtime, PACKAGE, ROOT_FILES)
    assert needed("data/terms/term_pair.csv", runtime, PACKAGE, ROOT_FILES)
    assert needed("locales/en.json", runtime, PACKAGE, ROOT_FILES)
    assert not needed("data/terms/other.csv", runtime, PACKAGE, ROOT_FILES)
    assert not needed("locales_old/en.json", runtime, PACKAGE, ROOT_FILES)
    assert not needed("README.md", runtime, PACKAGE, ROOT_FILES)


def test_only_the_package_its_run_time_data_and_three_root_files_ship():
    runtime = runtime_paths()
    others = [f for f in shipped_files() if not needed(f, runtime, PACKAGE, ROOT_FILES)]
    assert others == []


def test_every_file_the_app_reads_at_run_time_ships():
    runtime = runtime_paths()
    assert runtime, "no run-time path found in the code"
    ships = set(shipped_files())
    tracked = tracked_files() + generated_files()
    for path in runtime:
        if (ROOT / path).is_dir():
            inside = [f for f in tracked if f.startswith(path + "/")]
            assert inside, f"{path}: no tracked file in the folder"
            assert set(inside) <= ships, f"{path}: not all of it ships"
        else:
            assert path in ships, f"{path} is read at run time but does not ship"
