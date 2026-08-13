"""
Configuration for the PII Redaction Tool.
Centralizes all configurable values — nothing is hardcoded in logic files.
"""

import os

import pycountry

# ---------------------------------------------------------------------------
# File Paths
# ---------------------------------------------------------------------------

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
INPUT_FILE = os.path.join(BASE_DIR, "..", "Red Herring Prospectus.docx")
OUTPUT_DIR = os.path.join(BASE_DIR, "output")
OUTPUT_FILE = os.path.join(OUTPUT_DIR, "Red Herring Prospectus_redacted.docx")
GROUND_TRUTH_FILE = os.path.join(BASE_DIR, "ground_truth_sample.json")
ENTITY_MAP_FILE = os.path.join(OUTPUT_DIR, "entity_map.json")

# ---------------------------------------------------------------------------
# spaCy Model
# ---------------------------------------------------------------------------

SPACY_MODEL = os.environ.get("SPACY_MODEL", "en_core_web_lg")

# ---------------------------------------------------------------------------
# PII Entity Types
# ---------------------------------------------------------------------------

PII_TYPES = [
    "PERSON",           # Full names
    "EMAIL_ADDRESS",    # Email addresses
    "PHONE_NUMBER",     # Phone numbers (including Indian format)
    "ORGANIZATION",     # Company names
    "LOCATION",         # Physical/mailing addresses (GPE + LOC)
    "URL",              # Websites
    "IN_CIN",           # Indian Corporate Identity Number
    "CREDIT_CARD",      # Credit card numbers (completeness)
    "US_SSN",           # Social Security Numbers (completeness)
    "IP_ADDRESS",       # IP addresses (completeness)
    "DATE_TIME",        # Dates of birth (context-gated — see below)
]

# ---------------------------------------------------------------------------
# Excluded Entity Types
# ---------------------------------------------------------------------------
# Presidio may detect these, but they are NOT PII in our context.
# NOTE: DATE_TIME is no longer blanket-excluded. Instead, it is
# context-gated: only dates near DOB context words (see CONTEXT_WORDS)
# are accepted. Verified that this specific RHP contains zero
# DOB/PAN/Aadhaar instances, but the gating ensures correctness
# if they ever appear.

EXCLUDED_ENTITY_TYPES = {
    "NRP",              # Nationalities/religious/political groups ("Indian")
    "MEDICAL_LICENSE",  # False positives on alphanumeric codes
    "US_BANK_NUMBER",
    "US_DRIVER_LICENSE",
    "US_ITIN",
    "US_PASSPORT",
    "UK_NHS",
    "AU_ABN",
    "AU_ACN",
    "AU_TFN",
    "AU_MEDICARE",
    "SG_NRIC_FIN",
    "IBAN_CODE",
}

# ---------------------------------------------------------------------------
# Footnote Characters
# ---------------------------------------------------------------------------
# Footnote markers commonly attached to names in tables (e.g. "Kushal*^&").
# These are stripped from entity spans before anonymizer lookup to ensure
# consistency ("Kushal Hegde" and "Kushal Hegde*^&" → same fake name).

FOOTNOTE_CHARS = frozenset("*^&†‡§#")

# ---------------------------------------------------------------------------
# Deny-list Terms
# ---------------------------------------------------------------------------
# Strings that should NEVER be redacted, even if a recognizer triggers.
# Matched via substring/contains logic (not exact match).

DENY_LIST_TERMS = {
    # Document-type terms often misclassified as ORG
    "red herring", "red herring prospectus", "prospectus",
    "draft red herring prospectus", "drhp",

    # Legal/regulatory acronyms
    "scra", "scrr", "sebi", "rbi", "roc", "mca",
    "goi", "gaap", "ind as", "ifrs",

    # Common section/heading words
    "section", "chapter", "annexure", "schedule",

    # Labels falsely tagged as PERSON (the "Email:" bug)
    "email", "e-mail", "cfo", "ceo", "cs", "cmd", "coo", "cto",
    "company secretary", "compliance officer",

    # Financial jargon falsely tagged as ORG
    "asba", "asba account", "ebitda", "adjusted ebitda",
    "brlm", "book running lead manager",
    "bse", "nse", "isin", "ipo",
    "roe", "roce", "pat", "cagr", "eps", "nav", "npa",
    "equity shares", "allotted equity shares",
    "alternate investment fund", "audit committee",
    "5th floor",  # Often tagged as ORG

    # Common entity-type words that aren't PII
    "continuous transposed conductors",

    # Terms falsely tagged as PERSON by spaCy NER
    # (place names, brand names, legislative bodies, document terms)
    "lok sabha", "the lok sabha", "rajya sabha", "the rajya sabha",
    "tanishq showroom", "tanishq",
    "corrigenda", "challan", "fiscals", "fiscal",
    "showroom", "website",

    # Single-word place names commonly mis-tagged as PERSON
    # (multi-word places like "Shivaji Nagar" need different handling)
    "ahmednagar", "ahilyanagar", "erandawane", "vikhroli",
    "kanjurmarg", "prabhadevi", "taloja", "kilovolt",
    "bhonde", "birdewadi", "khalumbre",

    # Multi-word place/building/road names mis-tagged as PERSON
    "lower parel", "shivaji nagar", "deen dayal",
    "appasaheb marathe marg", "chakan taluka",
    "taluka parner", "taluka-khed", "chakan taluka-khed",
    "chakan taluka - khed",
    "gopal house", "gopalkrupa apartment", "pushpakamal apartment",
    "tara chambers", "supa parner industrial park",
    "mauje palve khurd", "gopal bo", "birdewadi chakan",
    "supa ahilyanagar",

    # Engineering/product terms
    "urja suraksha", "grill",
}

# ---------------------------------------------------------------------------
# Country / Currency Deny-list (via pycountry)
# ---------------------------------------------------------------------------
# Comprehensive set of country names, ISO codes, and currency codes.
# These are blanket-denied for LOCATION entities when they appear as
# short standalone mentions (≤3 tokens) not preceded by address context.

def _build_country_currency_terms():
    """
    Build a comprehensive set of country names/codes and currency codes
    from the pycountry database. This covers ~250 countries and ~170
    currencies automatically — no manual list to maintain.
    """
    terms = set()

    # Country names and codes
    for country in pycountry.countries:
        terms.add(country.name.lower())
        terms.add(country.alpha_2.lower())
        terms.add(country.alpha_3.lower())
        # Some countries have common_name (e.g. "Bolivia" vs official name)
        if hasattr(country, "common_name"):
            terms.add(country.common_name.lower())
        # Official names
        if hasattr(country, "official_name"):
            terms.add(country.official_name.lower())

    # Currency codes (USD, INR, EUR, etc.)
    for currency in pycountry.currencies:
        terms.add(currency.alpha_3.lower())
        terms.add(currency.name.lower())

    # Supplementary informal abbreviations not in ISO standard
    # (reviewer tested: UAE is missed because official code is AE/ARE)
    informal = {
        "uae", "uk", "usa", "s. korea", "n. korea",
        "vatican", "congo", "ivory coast", "czech republic",
        "holland", "burma", "persia", "ceylon",
        "the united states", "the united kingdom",
        "the republic of india",
        "united states dollars", "us dollars", "us dollar",
        "indian rupees", "indian rupee",
    }
    terms.update(informal)

    return frozenset(terms)


COUNTRY_CURRENCY_TERMS = _build_country_currency_terms()

# ---------------------------------------------------------------------------
# Confidence Thresholds
# ---------------------------------------------------------------------------
# Minimum confidence score to trigger redaction for each entity type.

CONFIDENCE_THRESHOLDS = {
    "default":       0.5,
    "EMAIL_ADDRESS": 0.8,    # Regex — high precision
    "PHONE_NUMBER":  0.65,   # Flexible for Indian formats
    "PERSON":        0.6,    # NER — slightly raised to reduce FP
    "ORGANIZATION":  0.6,    # NER — slightly raised to reduce FP
    "LOCATION":      0.55,   # Addresses are hard, be inclusive
    "URL":           0.8,    # Pattern-based
    "IN_CIN":        0.85,   # Regex — high precision
    "CREDIT_CARD":   0.85,   # Regex
    "US_SSN":        0.4,    # Lowered: bare SSNs score ~0.5; verified zero FPs
    "IP_ADDRESS":    0.5,    # Lowered: bare IPs score ~0.6; verified zero FPs
    "DATE_TIME":     0.85,   # High threshold — only DOB-context dates pass
}

# ---------------------------------------------------------------------------
# Context Words (boost confidence when these appear nearby)
# ---------------------------------------------------------------------------

CONTEXT_WORDS = {
    "PERSON": [
        "Mr.", "Mrs.", "Ms.", "Shri", "Smt.", "Dr.",
        "Contact Person", "Director", "Chairman", "CEO", "CFO",
        "Secretary", "Officer", "Promoter",
    ],
    "PHONE_NUMBER": [
        "Telephone", "Tel", "Phone", "Mobile", "Contact", "Fax",
    ],
    "EMAIL_ADDRESS": [
        "Email", "E-mail", "email", "e-mail",
    ],
    "ORGANIZATION": [
        "Ltd", "Limited", "Private", "Inc", "Corp", "LLP",
        "Bank", "Securities", "Trust", "Foundation",
    ],
    "LOCATION": [
        "Office", "Address", "Registered", "Corporate",
        "Floor", "Tower", "Marg", "Road", "Street",
        "Village", "Taluka", "District",
    ],
    "DATE_TIME": [
        "date of birth", "dob", "born on", "born", "birthday",
        "birth date", "d.o.b", "d.o.b.",
    ],
}

# Address context words — used to decide whether a short LOCATION match
# near these words should be kept (it might be part of a real address)
# rather than suppressed by the country deny-list.
ADDRESS_CONTEXT_WORDS = [
    "office", "address", "registered", "corporate",
    "floor", "tower", "marg", "road", "street",
    "village", "taluka", "district", "gat no",
    "plot", "survey", "block", "lane", "nagar",
]
