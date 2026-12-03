"""A typed work location (DESIGN 5.10): a closed map from the 14 codes and their English names
(reference table, 3.1) to a jurisdiction. Anything else maps to None and is refused upstream."""
from ..reference import JURISDICTIONS
from .postal import is_two_territory_code, jurisdiction_of_postal_code

# Federal law only by its name "Canada (federal)" (section 5): a bare "CA" is also how people
# write California, so it is left out and refused like any other unknown place.
_MAP = {key.casefold(): j["code"] for j in JURISDICTIONS for key in (j["code"], j["name"])
        if key != "CA"}


def jurisdiction_of(location: str) -> str | None:
    """A postal code first (DESIGN 5.28), then the closed names; never a place-name lookup."""
    return jurisdiction_of_postal_code(location) or _MAP.get(" ".join(location.split()).casefold())


def location_hint(location: str, locale: dict[str, str]) -> str | None:
    """What to type instead when the typed text decided nothing (5.28)."""
    if jurisdiction_of(location) is not None:
        return None
    return locale["hint.territory_x" if is_two_territory_code(location) else "hint.postal_code"]
