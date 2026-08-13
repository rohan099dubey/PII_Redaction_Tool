"""
PII Detector for PII Redaction Tool.

Sets up Microsoft Presidio's AnalyzerEngine with:
  - Built-in recognizers (email, phone, NER for person/org/location)
  - Custom recognizers for Indian phone numbers, URLs, CINs, and
    "Contact Person:" patterns
  - Post-detection filtering: footnote stripping, country/currency
    deny-list, DOB context gating, address span merging

Returns detected entities with spans, types, and confidence scores.
"""

import logging
import re
from dataclasses import dataclass
from typing import List, Optional, Set

from presidio_analyzer import (
    AnalyzerEngine,
    PatternRecognizer,
    Pattern,
    RecognizerRegistry,
)
from presidio_analyzer.nlp_engine import NlpEngineProvider

from config import (
    SPACY_MODEL,
    CONFIDENCE_THRESHOLDS,
    EXCLUDED_ENTITY_TYPES,
    DENY_LIST_TERMS,
    FOOTNOTE_CHARS,
    COUNTRY_CURRENCY_TERMS,
    CONTEXT_WORDS,
    ADDRESS_CONTEXT_WORDS,
)

# Suppress noisy tldextract network warnings in sandboxed/offline envs
# (Presidio uses tldextract internally for URL validation; when it can't
# reach publicsuffix.org it prints a scary but harmless traceback.)
logging.getLogger("tldextract").setLevel(logging.CRITICAL)
try:
    import tldextract
    # Force tldextract to use its bundled suffix list instead of fetching
    tldextract.TLDExtract(suffix_list_urls=None)
except Exception:
    pass  # If tldextract isn't available or fails, Presidio still works


# ---------------------------------------------------------------------------
# Data class for detected entities
# ---------------------------------------------------------------------------

@dataclass
class DetectedEntity:
    """A PII entity detected in text."""
    entity_type: str    # e.g. "PERSON", "EMAIL_ADDRESS"
    start: int          # Start character offset in the source text
    end: int            # End character offset in the source text
    text: str           # The actual detected text
    score: float        # Confidence score (0–1)


# ---------------------------------------------------------------------------
# Custom recognizers
# ---------------------------------------------------------------------------

class IndianPhoneRecognizer(PatternRecognizer):
    """
    Catches Indian phone formats that Presidio's built-in PhoneRecognizer
    may miss:
      - Landlines without country code:  022-68052182, 020 45053237
      - Mobile with +91:                 +91 81081 14949
      - Spaced format:                   + 91 20 4505 3237
    """

    PATTERNS = [
        Pattern("IN_PHONE_LANDLINE",
                r"\b0\d{2,4}[-\s]?\d{6,8}\b", 0.7),
        Pattern("IN_PHONE_MOBILE",
                r"\b\+?91[\s-]?\d{4,5}[\s-]?\d{4,6}\b", 0.75),
        Pattern("IN_PHONE_SPACED",
                r"\b\+\s?91\s\d{2}\s\d{4}\s\d{3,4}\b", 0.75),
    ]

    CONTEXT = ["telephone", "phone", "mobile", "contact", "tel", "fax"]

    def __init__(self):
        super().__init__(
            supported_entity="PHONE_NUMBER",
            patterns=self.PATTERNS,
            context=self.CONTEXT,
            supported_language="en",
            name="IndianPhoneRecognizer",
        )


class CustomUrlRecognizer(PatternRecognizer):
    """Recognizer for website URLs (www.* and https://...)."""

    PATTERNS = [
        Pattern("URL_WWW",
                r"\bwww\.[a-zA-Z0-9-]+\.[a-zA-Z.]+(?:/[^\s)]*)?", 0.85),
        Pattern("URL_HTTPS",
                r"\bhttps?://[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}(?:/[^\s)]*)?", 0.9),
    ]

    def __init__(self):
        super().__init__(
            supported_entity="URL",
            patterns=self.PATTERNS,
            context=["website", "web", "site", "url"],
            supported_language="en",
            name="CustomUrlRecognizer",
        )


class CINRecognizer(PatternRecognizer):
    """
    Recognizer for Indian Corporate Identity Numbers (CIN).
    Example: U28129PN1979PLC141032
    """

    PATTERNS = [
        Pattern("CIN",
                r"\b[A-Z]\d{5}[A-Z]{2}\d{4}[A-Z]{3}\d{6}\b", 0.9),
    ]

    def __init__(self):
        super().__init__(
            supported_entity="IN_CIN",
            patterns=self.PATTERNS,
            context=["CIN", "Corporate Identity Number", "incorporation"],
            supported_language="en",
            name="CINRecognizer",
        )


class ContactPersonRecognizer(PatternRecognizer):
    """
    Catches names following 'Contact Person:' / 'Contact person:' — a
    pattern spaCy's NER often misses because the surrounding title context
    confuses NER boundary detection.

    Specifically fixes the paragraph-28 bug where "Contact Person:
    Sarthak Malvadkar, Company Secretary..." fails spaCy NER.

    Implementation note: We override `analyze()` to use re.finditer
    directly so we can return the span of just the name (group 1),
    not the full "Contact Person: <name>" match. Presidio's default
    PatternRecognizer returns the full match and extends it further
    using NLP artifacts, which is too greedy for our use case.
    """

    # Regex that captures just the name after "Contact Person:"
    _PATTERN = re.compile(
        r"Contact\s+[Pp]erson\s*:\s*"          # prefix (not returned)
        r"([A-Z][a-z]+(?:\s+[A-Z][a-z]+){1,3})"  # name: 2-4 capitalized words
        r"(?=[,\s;]|$)",                         # followed by comma/space/semicolon/EOL
    )

    PATTERNS = [
        # Dummy pattern — needed to satisfy PatternRecognizer init,
        # but we override analyze() so this never actually fires.
        Pattern("CONTACT_PERSON_DUMMY", r"NEVER_MATCH_PLACEHOLDER", 0.0),
    ]

    def __init__(self):
        super().__init__(
            supported_entity="PERSON",
            patterns=self.PATTERNS,
            supported_language="en",
            name="ContactPersonRecognizer",
        )

    def analyze(self, text, entities, nlp_artifacts=None, regex_flags=None):
        """Override to extract only the name span, not the full match."""
        from presidio_analyzer import RecognizerResult

        results = []
        for match in self._PATTERN.finditer(text):
            name = match.group(1)
            name_start = match.start(1)
            name_end = match.end(1)

            results.append(RecognizerResult(
                entity_type="PERSON",
                start=name_start,
                end=name_end,
                score=0.92,
                analysis_explanation=None,
                recognition_metadata={
                    "recognizer_name": self.name,
                },
            ))

        return results


# ---------------------------------------------------------------------------
# Analyzer factory
# ---------------------------------------------------------------------------

def create_analyzer() -> AnalyzerEngine:
    """
    Create and configure the Presidio AnalyzerEngine with the spaCy
    NLP backend and all recognizers (built-in + custom).
    """
    # Configure spaCy as the NLP engine
    configuration = {
        "nlp_engine_name": "spacy",
        "models": [{"lang_code": "en", "model_name": SPACY_MODEL}],
    }
    provider = NlpEngineProvider(nlp_configuration=configuration)
    nlp_engine = provider.create_engine()

    # Build the recognizer registry
    registry = RecognizerRegistry()
    registry.load_predefined_recognizers(nlp_engine=nlp_engine)

    # Add custom recognizers
    registry.add_recognizer(IndianPhoneRecognizer())
    registry.add_recognizer(CustomUrlRecognizer())
    registry.add_recognizer(CINRecognizer())
    registry.add_recognizer(ContactPersonRecognizer())

    # Create the analyzer engine
    analyzer = AnalyzerEngine(
        nlp_engine=nlp_engine,
        registry=registry,
    )
    return analyzer


# ---------------------------------------------------------------------------
# Detection function
# ---------------------------------------------------------------------------

def detect_pii(
    analyzer: AnalyzerEngine,
    text: str,
    extra_deny_terms: Optional[Set[str]] = None,
) -> List[DetectedEntity]:
    """
    Detect all PII entities in *text*.

    Returns a list of DetectedEntity objects:
      - Filtered by per-type confidence thresholds (from config)
      - Footnote markers stripped from span boundaries
      - Country/currency standalone mentions suppressed
      - DOB context gating applied to DATE_TIME entities
      - De-duplicated so overlapping spans keep only the highest-scoring one
      - Adjacent LOCATION spans merged into single address spans
      - Sorted by start position

    Args:
        analyzer:         The Presidio AnalyzerEngine.
        text:             The text to scan.
        extra_deny_terms: Optional additional deny-list terms (e.g. from
                          the definitions-section parser). Merged with
                          the static DENY_LIST_TERMS from config.
    """
    if not text or not text.strip():
        return []

    # Merge static + dynamic deny-lists
    deny_terms = DENY_LIST_TERMS
    if extra_deny_terms:
        deny_terms = deny_terms | extra_deny_terms

    # Run Presidio
    results = analyzer.analyze(
        text=text,
        language="en",
        entities=None,      # detect all configured types
    )

    # Filter by type exclusion, confidence threshold, and deny-list
    entities: List[DetectedEntity] = []
    for result in results:
        # Skip entity types we don't care about
        if result.entity_type in EXCLUDED_ENTITY_TYPES:
            continue

        threshold = CONFIDENCE_THRESHOLDS.get(
            result.entity_type,
            CONFIDENCE_THRESHOLDS["default"],
        )
        if result.score < threshold:
            continue

        detected_text = text[result.start:result.end]

        # --- Deny-list check (substring/contains matching) ---
        # Only applies to NER-based entity types (PERSON, ORG, LOCATION).
        # Pattern-based entities (EMAIL, URL, PHONE, etc.) are high-precision
        # regex matches that should never be deny-listed — the substring
        # matching would otherwise catch emails containing short terms like
        # "cs" (e.g. "cs.connect@kshinternational.com" contains "cs").
        NER_ENTITY_TYPES = {"PERSON", "ORGANIZATION", "LOCATION"}
        if result.entity_type in NER_ENTITY_TYPES:
            if _is_deny_listed(detected_text, deny_terms):
                continue

        # --- DOB context gating for DATE_TIME ---
        # Only accept DATE_TIME entities that have DOB-related context
        # words within 80 chars. This lets "Date of Birth: 14/03/1985"
        # (score 0.95) through while blocking financial dates.
        if result.entity_type == "DATE_TIME":
            if not _has_context_words(text, result.start, result.end,
                                      CONTEXT_WORDS.get("DATE_TIME", []),
                                      window=80):
                continue

        entities.append(DetectedEntity(
            entity_type=result.entity_type,
            start=result.start,
            end=result.end,
            text=detected_text,
            score=result.score,
        ))

    # --- Strip footnote markers from entity boundaries ---
    entities = _strip_footnote_markers(entities, text)

    # --- Trim "Contact Person:" prefix from PERSON entities ---
    entities = _trim_contact_person_prefix(entities, text)

    # --- Country/currency deny-list (context-aware) ---
    entities = _filter_country_mentions(entities, text)

    # --- De-duplicate overlapping spans ---
    entities = _resolve_overlaps(entities)

    # --- Merge adjacent LOCATION entities into address spans ---
    entities = _merge_adjacent_locations(entities, text)

    return entities


# ---------------------------------------------------------------------------
# Post-detection filters
# ---------------------------------------------------------------------------

def _is_deny_listed(detected_text: str, deny_terms: Set[str]) -> bool:
    """
    Check if detected_text matches any deny-list term.

    Matching strategy varies by term length to avoid false suppressions:
      - Short terms (≤3 chars): exact match only ("cs" blocks "CS" but not "ICICI Securities")
      - Medium terms (4-6 chars): word-boundary match ("asba" blocks "ASBA Account" but not "Kasba")
      - Long terms (7+ chars): substring match ("red herring" blocks "This Red Herring Prospectus")

    Returns True if the text should be denied (not redacted).
    """
    normalized = detected_text.strip().lower()
    if not normalized:
        return False

    # Split into words for word-boundary matching
    normalized_words = set(normalized.split())

    for term in deny_terms:
        term_len = len(term)

        if term_len <= 3:
            # Short terms: exact match only
            if normalized == term:
                return True
        elif term_len <= 6:
            # Medium terms: word-boundary match
            # (term must appear as a complete word in the detected text)
            term_words = set(term.split())
            if term_words.issubset(normalized_words):
                return True
            # Also check if detected text is exactly the term
            if normalized == term:
                return True
        else:
            # Long terms: substring match
            if term in normalized or normalized in term:
                return True

    return False


def _trim_contact_person_prefix(
    entities: List[DetectedEntity], text: str
) -> List[DetectedEntity]:
    """
    Trim 'Contact Person:' / 'Contact person:' prefix from PERSON entities.

    Presidio's PatternRecognizer returns the full regex match, so
    entities from ContactPersonRecognizer look like:
        "Contact Person: Sarthak Malvadkar"
    We need to trim to just "Sarthak Malvadkar".

    Also trims trailing words that aren't part of the name
    (e.g. "Website", "Telephone", "SEBI").
    """
    # Words that should not be part of a person's name
    TRAILING_NON_NAME = {
        "website", "telephone", "tel", "phone", "fax", "email",
        "e-mail", "sebi", "registration",
    }

    cleaned = []
    for entity in entities:
        if entity.entity_type != "PERSON":
            cleaned.append(entity)
            continue

        new_text = entity.text
        new_start = entity.start

        # Strip "Contact Person:" / "Contact person:" prefix
        prefix_match = re.match(
            r"Contact\s+[Pp]erson\s*:\s*", new_text
        )
        if prefix_match:
            prefix_len = prefix_match.end()
            new_text = new_text[prefix_len:]
            new_start = entity.start + prefix_len

        # Strip trailing non-name words
        words = new_text.split()
        while words and words[-1].lower().rstrip(",:;") in TRAILING_NON_NAME:
            removed = words.pop()
            new_text = new_text[:new_text.rfind(removed)].rstrip()

        if not new_text.strip():
            continue

        new_end = new_start + len(new_text)

        cleaned.append(DetectedEntity(
            entity_type="PERSON",
            start=new_start,
            end=new_end,
            text=new_text,
            score=entity.score,
        ))

    return cleaned


def _strip_footnote_markers(
    entities: List[DetectedEntity], text: str
) -> List[DetectedEntity]:
    """
    Strip trailing footnote punctuation (*^&†‡§#) from entity spans.

    Fixes the consistency bug where "Kushal Subbayya Hegde" and
    "Kushal Subbayya Hegde*^&" were treated as two different entities
    with two different fake names.
    """
    cleaned = []
    for entity in entities:
        new_end = entity.end
        # Strip trailing footnote characters
        while new_end > entity.start and text[new_end - 1] in FOOTNOTE_CHARS:
            new_end -= 1

        # Also strip leading footnote characters (rare but defensive)
        new_start = entity.start
        while new_start < new_end and text[new_start] in FOOTNOTE_CHARS:
            new_start += 1

        if new_start >= new_end:
            continue  # Entity was nothing but footnote chars

        new_text = text[new_start:new_end].strip()
        if not new_text:
            continue

        cleaned.append(DetectedEntity(
            entity_type=entity.entity_type,
            start=new_start,
            end=new_end,
            text=new_text,
            score=entity.score,
        ))

    return cleaned


def _filter_country_mentions(
    entities: List[DetectedEntity], text: str
) -> List[DetectedEntity]:
    """
    Suppress standalone country/currency mentions that are used
    narratively (e.g. "India", "USD", "the United States") rather
    than as part of an address.

    Rules:
      - Only applies to LOCATION entities
      - Only suppresses short mentions (≤3 tokens)
      - Does NOT suppress if an address context word appears within
        50 chars before the entity (it might be part of a real address)
    """
    filtered = []
    for entity in entities:
        if entity.entity_type != "LOCATION":
            filtered.append(entity)
            continue

        # Only apply to short mentions
        token_count = len(entity.text.split())
        if token_count > 3:
            filtered.append(entity)
            continue

        # Check if it's a country/currency term
        normalized = entity.text.strip().lower()
        if normalized not in COUNTRY_CURRENCY_TERMS:
            filtered.append(entity)
            continue

        # Check for nearby address context words
        # If an address context word appears within 50 chars before,
        # keep the entity (it's part of an address)
        context_before = text[max(0, entity.start - 50):entity.start].lower()
        has_address_context = any(
            word in context_before for word in ADDRESS_CONTEXT_WORDS
        )

        if has_address_context:
            # Part of an address — keep it
            filtered.append(entity)
        else:
            # Standalone narrative mention — suppress
            continue

    return filtered


def _has_context_words(
    text: str, start: int, end: int,
    context_words: List[str], window: int = 80,
) -> bool:
    """
    Check if any context words appear within *window* chars of the entity.
    Used for DOB context gating of DATE_TIME entities.
    """
    surrounding = text[max(0, start - window):end + window].lower()
    return any(cw.lower() in surrounding for cw in context_words)


def _merge_adjacent_locations(
    entities: List[DetectedEntity], text: str,
    max_gap: int = 5,
) -> List[DetectedEntity]:
    """
    Merge adjacent LOCATION entities that are separated by at most
    *max_gap* characters (typically comma + space or similar punctuation).

    This fixes the address fragmentation issue where
    "Village Birdewadi, Pune – 410 501, Maharashtra, India"
    is detected as 4 separate LOCATION entities instead of 1.

    Non-LOCATION entities are passed through unchanged.
    """
    if not entities:
        return entities

    # Separate LOCATION and non-LOCATION entities
    locations = [e for e in entities if e.entity_type == "LOCATION"]
    others = [e for e in entities if e.entity_type != "LOCATION"]

    if len(locations) <= 1:
        return entities

    # Sort locations by start position (should already be sorted)
    locations.sort(key=lambda e: e.start)

    merged: List[DetectedEntity] = [locations[0]]
    for loc in locations[1:]:
        prev = merged[-1]
        gap = loc.start - prev.end
        gap_text = text[prev.end:loc.start]

        # Merge if the gap is small and contains only punctuation/whitespace
        if 0 <= gap <= max_gap and re.match(r'^[\s,;–\-]*$', gap_text):
            # Extend the previous entity to cover this one
            merged_text = text[prev.start:loc.end]
            merged[-1] = DetectedEntity(
                entity_type="LOCATION",
                start=prev.start,
                end=loc.end,
                text=merged_text,
                score=max(prev.score, loc.score),
            )
        else:
            merged.append(loc)

    # Recombine and sort by start position
    result = others + merged
    result.sort(key=lambda e: e.start)
    return result


# ---------------------------------------------------------------------------
# Overlap resolution
# ---------------------------------------------------------------------------

def _resolve_overlaps(entities: List[DetectedEntity]) -> List[DetectedEntity]:
    """
    When two entities overlap (e.g. the same span detected as both PERSON
    and LOCATION), keep only the one with the higher confidence score.
    """
    if not entities:
        return []

    # Greedily select by descending score
    entities.sort(key=lambda e: e.score, reverse=True)

    kept: List[DetectedEntity] = []
    for entity in entities:
        overlaps = any(
            entity.start < k.end and entity.end > k.start
            for k in kept
        )
        if not overlaps:
            kept.append(entity)

    # Return sorted by start position
    kept.sort(key=lambda e: e.start)
    return kept
