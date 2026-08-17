"""Best-effort US/EU-location classification.

Multinational companies (Bosch, Figure AI, etc.) post jobs from every
country on the same ATS board a scan targets - a raw title/keyword match
alone doesn't know "Embedded Software Engineer Jr, Guadalajara" is out of
scope for a job agent scoped to the US and the EU. This is a heuristic
classifier, not an authoritative geocoder: it only ever returns "OTHER"
when it recognizes an explicit signal placing the job outside both target
regions (a country name, a well-known city, or a region marker), and falls
back to "UNKNOWN" - never a confident guess - for anything it doesn't
recognize, so it never hard-rejects a job on a guess.

Returns one of "US", "EU", "OTHER", "UNKNOWN". "EU" means one of the 27
current EU member states (not the wider EEA/Europe - the UK, Switzerland,
Norway, and Turkey are deliberately classified "OTHER", not "EU"). "US"
requires an explicit US state/abbreviation or "United States"/"USA" in the
text, same as before.
"""
from __future__ import annotations

import re
import unicodedata

US_STATES: dict[str, str] = {
    "alabama": "AL", "alaska": "AK", "arizona": "AZ", "arkansas": "AR", "california": "CA",
    "colorado": "CO", "connecticut": "CT", "delaware": "DE", "florida": "FL", "georgia": "GA",
    "hawaii": "HI", "idaho": "ID", "illinois": "IL", "indiana": "IN", "iowa": "IA",
    "kansas": "KS", "kentucky": "KY", "louisiana": "LA", "maine": "ME", "maryland": "MD",
    "massachusetts": "MA", "michigan": "MI", "minnesota": "MN", "mississippi": "MS",
    "missouri": "MO", "montana": "MT", "nebraska": "NE", "nevada": "NV",
    "new hampshire": "NH", "new jersey": "NJ", "new mexico": "NM", "new york": "NY",
    "north carolina": "NC", "north dakota": "ND", "ohio": "OH", "oklahoma": "OK",
    "oregon": "OR", "pennsylvania": "PA", "rhode island": "RI", "south carolina": "SC",
    "south dakota": "SD", "tennessee": "TN", "texas": "TX", "utah": "UT", "vermont": "VT",
    "virginia": "VA", "washington": "WA", "west virginia": "WV", "wisconsin": "WI",
    "wyoming": "WY", "district of columbia": "DC", "puerto rico": "PR",
}
US_STATE_ABBRS = set(US_STATES.values())

# The 27 current EU member states, by name and ISO 3166-1 alpha-2 code.
# Deliberately excludes the UK, Switzerland, Norway, and other non-EU
# European countries/EEA members - those fall through to OTHER below.
EU_COUNTRY_MARKERS = [
    "austria", "belgium", "bulgaria", "croatia", "cyprus", "czech republic", "czechia",
    "denmark", "estonia", "finland", "france", "germany", "greece", "hungary", "ireland",
    "italy", "latvia", "lithuania", "luxembourg", "malta", "netherlands", "poland",
    "portugal", "romania", "slovakia", "slovenia", "spain", "sweden",
]
EU_COUNTRY_ISO2 = {
    "AT", "BE", "BG", "HR", "CY", "CZ", "DK", "EE", "FI", "FR", "DE", "GR", "HU", "IE",
    "IT", "LV", "LT", "LU", "MT", "NL", "PL", "PT", "RO", "SK", "SI", "ES", "SE",
}
EU_CITY_HINTS = [
    "vienna", "graz", "linz", "salzburg",
    "brussels", "antwerp", "ghent", "leuven",
    "sofia", "plovdiv",
    "zagreb", "split",
    "nicosia", "limassol",
    "prague", "brno", "ostrava",
    "copenhagen", "aarhus", "odense",
    "tallinn", "tartu",
    "helsinki", "espoo", "oulu", "tampere",
    "paris", "lyon", "toulouse", "marseille", "nantes", "bordeaux", "lille", "strasbourg",
    "grenoble", "bourbourg",
    "berlin", "munich", "munchen", "hamburg", "frankfurt", "stuttgart", "cologne", "koln",
    "dusseldorf", "dresden", "leipzig", "nuremberg", "nurnberg", "ottobrunn", "gottingen",
    "athens", "thessaloniki",
    "budapest", "debrecen",
    "dublin", "cork", "galway", "limerick",
    "milan", "milano", "rome", "roma", "turin", "torino", "naples", "napoli", "bologna",
    "riga",
    "vilnius", "kaunas",
    "luxembourg city",
    "valletta",
    "amsterdam", "rotterdam", "utrecht", "eindhoven", "the hague", "den haag",
    "warsaw", "warszawa", "krakow", "cracow", "wroclaw", "gdansk", "poznan",
    "lisbon", "lisboa", "porto", "braga", "ovar", "aveiro",
    "bucharest", "bucuresti", "cluj-napoca", "cluj", "timisoara",
    "bratislava", "kosice",
    "ljubljana", "maribor",
    "madrid", "barcelona", "valencia", "seville", "sevilla", "bilbao", "malaga",
    "stockholm", "gothenburg", "goteborg", "malmo", "uppsala",
]

# Deliberately not exhaustive - a best-effort list of recognized non-US,
# non-EU country names, region labels, and commonly-seen cities on global
# ATS boards (including ones observed in real discovery runs against this
# project's seed company list). Extend as you notice more false negatives.
OTHER_COUNTRY_MARKERS = [
    "mexico", "canada", "india", "china", "japan", "singapore", "vietnam",
    "united kingdom", "england", "scotland", "brazil", "argentina", "australia",
    "new zealand", "philippines", "indonesia", "malaysia", "thailand", "south korea",
    "korea", "israel", "united arab emirates", "dubai", "egypt", "south africa",
    "nigeria", "kenya", "norway", "switzerland", "turkey", "russia", "ukraine",
    "colombia", "chile", "peru", "costa rica", "panama", "taiwan", "hong kong",
]
OTHER_CITY_HINTS = [
    "guadalajara", "queretaro", "querétaro", "mexico city", "cdmx",
    "ho chi minh", "hanoi", "ha noi",
    "bengaluru", "bangalore", "hyderabad", "gurgaon", "gurugram", "pune",
    "nashik", "maharashtra",
    "nanjing", "jiangsu", "qingdao", "shandong", "shanghai", "beijing", "shenzhen",
    "guangzhou", "suzhou",
    "toronto", "vancouver", "montreal",
    "london", "edinburgh", "glasgow", "belfast",
    "zurich", "geneva",
    "tokyo", "osaka",
    "sydney", "melbourne",
    "tel aviv",
    "sao paulo", "são paulo", "buenos aires",
    "taipei", "seoul",
]
# "europe"/"emea" are too broad to place confidently in the EU (they also
# cover the UK, Switzerland, Norway, Russia, Middle East, Africa...) - kept
# ambiguous (UNKNOWN) rather than guessed. "apac"/"latam"/"asia" are
# confidently outside both target regions.
AMBIGUOUS_REGION_MARKERS = ["emea", "europe"]
OTHER_REGION_MARKERS = ["apac", "latam", "asia"]


def _fold(text: str) -> str:
    """Strip diacritics so 'Hồ Chí Minh' / 'Göttingen' match their
    ASCII-spelled marker entries too."""
    normalized = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in normalized if not unicodedata.combining(ch))


def classify_location_country(location: str | None) -> str:
    """Returns 'US', 'EU', 'OTHER', or 'UNKNOWN'."""
    if not location or not location.strip():
        return "UNKNOWN"
    loc_lower = _fold(location.lower())

    if re.search(r"\b(united states|usa|u\.s\.a?\.?)\b", loc_lower):
        return "US"
    if re.search(r"(?:^|[\s,/(-])us(?:[\s,/)-]|$)", loc_lower):
        # Bare "US" as its own token (not part of a longer word) - common in
        # ATS location strings like "Remote - US" or "Remote, US".
        return "US"

    for marker in AMBIGUOUS_REGION_MARKERS:
        if re.search(rf"\b{re.escape(marker)}\b", loc_lower):
            return "UNKNOWN"

    for marker in EU_COUNTRY_MARKERS + EU_CITY_HINTS:
        if re.search(rf"\b{re.escape(marker)}\b", loc_lower):
            return "EU"

    for marker in OTHER_COUNTRY_MARKERS + OTHER_CITY_HINTS + OTHER_REGION_MARKERS:
        if re.search(rf"\b{re.escape(marker)}\b", loc_lower):
            return "OTHER"

    for state_name in US_STATES:
        if state_name in loc_lower:
            return "US"

    trailing = re.search(r",\s*([A-Za-z.]{2,6})\s*(?:\(.*\))?\s*$", location)
    if trailing:
        token = trailing.group(1).rstrip(".").upper()
        if token in US_STATE_ABBRS:
            # Checked before EU codes: on US-style ATS boards "City, ST" is
            # far more often a US state than a coincidentally-matching EU
            # ISO code (e.g. "DE" for Delaware vs. Germany, "MT" for
            # Montana vs. Malta) - EU postings more often spell out the
            # country/city name instead of using this trailing-code style.
            return "US"
        if token in EU_COUNTRY_ISO2:
            return "EU"
        if 2 <= len(token) <= 4:
            # A short trailing token after a comma that isn't a recognized
            # US state or EU country code usually is a foreign
            # province/state/region code outside both target regions.
            return "OTHER"

    if "remote" in loc_lower:
        return "UNKNOWN"  # could be US-only, EU-only, or global remote - ambiguous, not guessed

    return "UNKNOWN"
