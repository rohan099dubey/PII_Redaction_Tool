"""
PII Detector for PII Redaction Tool.

Sets up Microsoft Presidio's AnalyzerEngine with:
  - Built-in recognizers (email, phone, NER for person/org/location)
  - Custom recognizers for Indian phone numbers, URLs, and CINs

Returns detected entities with spans, types, and confidence scores.
"""

from dataclasses import dataclass
from typing import List

from presidio_analyzer import (
    AnalyzerEngine,
    PatternRecognizer,
    Pattern,
    RecognizerRegistry,
)
from presidio_analyzer.nlp_engine import NlpEngineProvider

from config import SPACY_MODEL, CONFIDENCE_THRESHOLDS, EXCLUDED_ENTITY_TYPES, DENY_LIST_TERMS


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

    # Create the analyzer engine
    analyzer = AnalyzerEngine(
        nlp_engine=nlp_engine,
        registry=registry,
    )
    return analyzer


# ---------------------------------------------------------------------------
# Detection function
# ---------------------------------------------------------------------------

def detect_pii(analyzer: AnalyzerEngine, text: str) -> List[DetectedEntity]:
    """
    Detect all PII entities in *text*.

    Returns a list of DetectedEntity objects:
      - Filtered by per-type confidence thresholds (from config)
      - De-duplicated so overlapping spans keep only the highest-scoring one
      - Sorted by start position
    """
    if not text or not text.strip():
        return []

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

        # Skip deny-listed terms (case-insensitive)
        if detected_text.strip().lower() in DENY_LIST_TERMS:
            continue

        entities.append(DetectedEntity(
            entity_type=result.entity_type,
            start=result.start,
            end=result.end,
            text=detected_text,
            score=result.score,
        ))

    # De-duplicate overlapping spans
    entities = _resolve_overlaps(entities)
    return entities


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
