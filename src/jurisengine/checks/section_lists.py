"""Read the section lists, data/corpus/sections/<instrument>.txt (DESIGN 4, check 7).

One line per section number (`22`, `47.1`); `exclude <number> <reason>` for a number the
official text prints but the corpus leaves out on purpose; `commencement <section id>` for a
provision that states a commencement, coming-into-force or transitional rule. Lines starting
with `#` are comments; blank lines are ignored. Any other line is an input error.
"""
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class SectionList:
    numbers: list[str] = field(default_factory=list)
    excluded: dict[str, str] = field(default_factory=dict)  # number -> reason
    commencements: list[str] = field(default_factory=list)  # section ids


def read_section_lists(path: Path) -> dict[str, SectionList]:
    """Instrument id (the file's stem) -> its list."""
    return {f.stem: _read_list(f) for f in sorted(Path(path).glob("*.txt"))}


def _read_list(file: Path) -> SectionList:
    out = SectionList()
    for number, line in enumerate(file.read_text(encoding="utf-8").splitlines(), start=1):
        words = line.split()
        if not words or words[0].startswith("#"):
            continue
        if _repeats(out, words):  # the check compares sets, so a repeat would hide
            raise ValueError(f"{file.name} line {number}: {' '.join(words[:2])} is listed twice")
        if not _add(out, words):
            raise ValueError(f"{file.name} line {number}: not a section number, "
                             f"'exclude <number> <reason>' or 'commencement <section id>': {line!r}")
    return out


def _repeats(out: SectionList, words: list[str]) -> bool:
    """True when this line's number, excluded number or commencement id is already listed."""
    if words[0] == "exclude" and len(words) >= 2:
        return words[1] in out.excluded
    if words[0] == "commencement" and len(words) >= 2:
        return words[1] in out.commencements
    return len(words) == 1 and words[0] in out.numbers


def _add(out: SectionList, words: list[str]) -> bool:
    """Add one line's entry; False when the line has no known form."""
    if words[0] == "exclude" and len(words) >= 3:
        out.excluded[words[1]] = " ".join(words[2:])
    elif words[0] == "commencement" and len(words) == 2:
        out.commencements.append(words[1])
    elif len(words) == 1 and words[0][0].isdigit():
        out.numbers.append(words[0])
    else:
        return False
    return True
