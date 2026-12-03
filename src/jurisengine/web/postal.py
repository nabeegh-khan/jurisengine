"""A typed Canadian postal code to a jurisdiction (DESIGN 5.28), by the first character of its
forward sortation area: Canada Post, "Addressing guidelines: Postal codes", read 15 Nov 2026.
X is both the Northwest Territories and Nunavut, so it decides nothing; no place name is looked up."""
import re

FIRST_LETTER = {"A": "CA-NL", "B": "CA-NS", "C": "CA-PE", "E": "CA-NB",
                "G": "CA-QC", "H": "CA-QC", "J": "CA-QC",          # Eastern Quebec, Montreal, Western Quebec
                "K": "CA-ON", "L": "CA-ON", "M": "CA-ON", "N": "CA-ON", "P": "CA-ON",
                "R": "CA-MB", "S": "CA-SK", "T": "CA-AB", "V": "CA-BC", "Y": "CA-YT"}
TWO_TERRITORIES = "X"  # Northwest Territories/Nunavut: not split by later characters (not read)
_SHAPE = re.compile(r"[A-Z][0-9][A-Z](?: ?[0-9][A-Z][0-9])?")  # ASCII digits only (pass 1 on #173)


def postal_code_letter(text: str) -> str | None:
    """The first letter when `text` is a full code (A9A 9A9) or an FSA (A9A) with a table letter."""
    stripped = text.strip()
    if not stripped.isascii():  # before upper(): "ſ".upper() is "S" (pass 2 on #173)
        return None
    code = stripped.upper()
    if not _SHAPE.fullmatch(code):
        return None
    letter = code[0]
    return letter if letter in FIRST_LETTER or letter == TWO_TERRITORIES else None


def jurisdiction_of_postal_code(text: str) -> str | None:
    letter = postal_code_letter(text)
    return FIRST_LETTER.get(letter) if letter else None


def is_two_territory_code(text: str) -> bool:
    return postal_code_letter(text) == TWO_TERRITORIES
