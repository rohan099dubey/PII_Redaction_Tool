"""
Configuration for the PII Redaction Tool.
Centralizes all configurable values — nothing is hardcoded in logic files.
"""

import os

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

SPACY_MODEL = "en_core_web_lg"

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
]

# ---------------------------------------------------------------------------
# Excluded Entity Types
# ---------------------------------------------------------------------------
# Presidio may detect these, but they are NOT PII in our context.

EXCLUDED_ENTITY_TYPES = {
    "NRP",              # Nationalities/religious/political groups ("Indian")
    "MEDICAL_LICENSE",  # False positives on alphanumeric codes
    "DATE_TIME",        # Dates in a prospectus are not PII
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
# Deny-list Terms
# ---------------------------------------------------------------------------
# Strings that should NEVER be redacted, even if a recognizer triggers.
# Matched case-insensitively against the detected entity text.

DENY_LIST_TERMS = {
    # Document-type terms often misclassified as ORG
    "red herring", "red herring prospectus", "prospectus",
    # Legal/regulatory acronyms
    "scra", "scrr", "sebi", "rbi", "roc", "mca",
    "goi", "gaap", "ind as", "ifrs",
    # Common section/heading words
    "section", "chapter", "annexure", "schedule",
}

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
    "US_SSN":        0.85,   # Regex
    "IP_ADDRESS":    0.85,   # Regex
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
}
