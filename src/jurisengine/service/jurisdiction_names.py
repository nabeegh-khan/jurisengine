"""Names of Canadian jurisdictions, English and French (DESIGN 5.23): a model's sentences may
name only the resolved jurisdiction. Matched on word boundaries; "Canada" alone is not a name
(a provincial answer may say "in Canada"), but "federal" and "Canada Labour Code" are."""
import re

NAMES = {
    "CA": ("federal", "Canada Labour Code", "Code canadien du travail", "fédéral", "fédérale"),
    "CA-AB": ("Alberta", "AB"),
    "CA-BC": ("British Columbia", "Colombie-Britannique", "B.C.", "BC"),
    "CA-MB": ("Manitoba", "MB"),
    "CA-NB": ("New Brunswick", "Nouveau-Brunswick", "NB", "N.B."),
    "CA-NL": ("Newfoundland", "Labrador", "Terre-Neuve", "NL"),
    "CA-NS": ("Nova Scotia", "Nouvelle-Écosse", "NS", "N.S."),
    "CA-NT": ("Northwest Territories", "Territoires du Nord-Ouest"),
    "CA-NU": ("Nunavut",),
    "CA-ON": ("Ontario",),  # "ON" and "Ont." clash with ordinary words
    "CA-PE": ("Prince Edward Island", "Île-du-Prince-Édouard", "PEI", "P.E.I."),
    "CA-QC": ("Quebec", "Québec", "QC"),
    "CA-SK": ("Saskatchewan", "SK"),
    "CA-YT": ("Yukon",),
}


def name_of(jurisdiction: str) -> str:
    return NAMES.get(jurisdiction, (jurisdiction,))[0]


def foreign_names(text: str, jurisdiction: str) -> list[str]:
    """Names of jurisdictions other than `jurisdiction` that `text` mentions, in table order."""
    own = {n.casefold() for n in NAMES.get(jurisdiction, ())}
    found = []
    for code, names in NAMES.items():
        if code == jurisdiction:
            continue
        for name in names:
            if name.casefold() in own:
                continue
            if re.search(rf"(?<!\w){re.escape(name)}(?!\w)", text, flags=_flags(name)):
                found.append(name)
    return found


def _flags(name: str) -> int:
    """Abbreviations (all capitals) match case-sensitively, so 'bc' in a word is not BC."""
    return 0 if name.replace(".", "").isupper() else re.IGNORECASE
