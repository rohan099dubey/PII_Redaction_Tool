"""
Anonymizer for PII Redaction Tool.

Provides the EntityMapper class that:
  - Generates realistic fake PII via Faker
  - Maintains a stateful mapping so the same entity always gets the same
    replacement across the entire document
  - Supports partial/fuzzy name matching (e.g. "Kushal Hegde" maps to the
    same person as "Kushal Subbayya Hegde")
  - Preserves case patterns (UPPER, lower, Title)
"""

import json
import os
from typing import Dict, Optional

from faker import Faker


class EntityMapper:
    """
    Maintains a consistent, reproducible mapping from real PII to fake PII.

    Usage::

        mapper = EntityMapper(seed=42)
        fake_name = mapper.get_replacement("Kushal Subbayya Hegde", "PERSON")
        # ... later in the document ...
        same_name = mapper.get_replacement("Kushal Subbayya Hegde", "PERSON")
        assert fake_name == same_name
    """

    def __init__(self, seed: int = 42):
        self.faker = Faker()
        Faker.seed(seed)
        self.entity_map: Dict[str, Dict] = {}
        # Structure:
        # {
        #   "kushal subbayya hegde": {
        #       "type": "PERSON",
        #       "original": "Kushal Subbayya Hegde",
        #       "replacement": "James Robert Wilson"
        #   },
        # }

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def get_replacement(self, original_text: str, entity_type: str) -> str:
        """
        Return a fake replacement for *original_text*, creating one if needed.
        The same original always returns the same replacement.
        """
        key = self._normalize(original_text)
        if not key:
            return original_text

        # 1. Exact match
        if key in self.entity_map:
            return self._match_case(
                original_text,
                self.entity_map[key]["replacement"],
            )

        # 2. Partial / fuzzy match (names & orgs only)
        partial = self._find_partial_match(key, entity_type)
        if partial:
            return self._match_case(original_text, partial)

        # 3. Generate new fake
        replacement = self._generate_fake(entity_type)
        self.entity_map[key] = {
            "type": entity_type,
            "original": original_text,
            "replacement": replacement,
        }
        return self._match_case(original_text, replacement)

    def save_map(self, filepath: str) -> None:
        """Persist the entity mapping to a JSON file for review."""
        os.makedirs(os.path.dirname(filepath), exist_ok=True)
        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(self.entity_map, f, indent=2, ensure_ascii=False)

    def get_stats(self) -> dict:
        """Return counts of unique entities grouped by type."""
        type_counts: Dict[str, int] = {}
        for entry in self.entity_map.values():
            t = entry["type"]
            type_counts[t] = type_counts.get(t, 0) + 1
        return {
            "total_unique_entities": len(self.entity_map),
            "by_type": type_counts,
        }

    # ------------------------------------------------------------------
    # Fake generation
    # ------------------------------------------------------------------

    def _generate_fake(self, entity_type: str) -> str:
        """Generate a realistic fake value for *entity_type*."""
        generators = {
            "PERSON":        self.faker.name,
            "EMAIL_ADDRESS": self.faker.email,
            "PHONE_NUMBER":  lambda: self.faker.phone_number(),
            "ORGANIZATION":  lambda: self.faker.company(),
            "LOCATION":      lambda: self.faker.address().replace("\n", ", "),
            "GPE":           lambda: self.faker.city(),
            "URL":           lambda: self.faker.url(),
            "DATE_TIME":     lambda: self.faker.date(),
            "IN_CIN": lambda: (
                f"U{self.faker.random_number(5, True)}"
                f"{''.join(self.faker.random_letters(2)).upper()}"
                f"{self.faker.random_number(4, True)}"
                f"{''.join(self.faker.random_letters(3)).upper()}"
                f"{self.faker.random_number(6, True)}"
            ),
            "CREDIT_CARD":   lambda: self.faker.credit_card_number(),
            "US_SSN":        lambda: self.faker.ssn(),
            "IP_ADDRESS":    lambda: self.faker.ipv4(),
        }
        generator = generators.get(entity_type,
                                   lambda: f"[REDACTED_{entity_type}]")
        return generator()

    # ------------------------------------------------------------------
    # Partial / fuzzy matching
    # ------------------------------------------------------------------

    def _find_partial_match(
        self, key: str, entity_type: str
    ) -> Optional[str]:
        """
        Check whether *key* is a partial match of an existing entity.

        Only applies to PERSON and ORGANIZATION types.
        Example: "kushal hegde" matches "kushal subbayya hegde".
        """
        if entity_type not in ("PERSON", "ORGANIZATION"):
            return None

        key_words = set(key.split())
        if len(key_words) < 2:
            return None

        for existing_key, entry in self.entity_map.items():
            if entry["type"] != entity_type:
                continue

            existing_words = set(existing_key.split())

            # Short name is a subset of the stored full name
            if key_words.issubset(existing_words):
                return self._derive_short_name(
                    entry["replacement"], key, existing_key
                )

            # Stored name is a subset of the new (longer) key
            if existing_words.issubset(key_words) and len(existing_words) >= 2:
                return entry["replacement"]

        return None

    def _derive_short_name(
        self, full_replacement: str, short_key: str, full_key: str
    ) -> str:
        """
        Shorten a fake name to match the word-count of the original short form.

        "James Robert Wilson" → "James Wilson"
        (mirrors "Kushal Subbayya Hegde" → "Kushal Hegde")
        """
        full_key_words = full_key.split()
        short_key_words = short_key.split()
        replacement_words = full_replacement.split()

        if len(full_key_words) == len(replacement_words):
            indices = []
            for sw in short_key_words:
                for i, fw in enumerate(full_key_words):
                    if fw == sw and i not in indices:
                        indices.append(i)
                        break
            result = [replacement_words[i]
                      for i in sorted(indices)
                      if i < len(replacement_words)]
            if result:
                return " ".join(result)

        # Fallback: first + last
        if len(replacement_words) >= 2:
            return f"{replacement_words[0]} {replacement_words[-1]}"
        return full_replacement

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _match_case(original: str, replacement: str) -> str:
        """Mirror the original text's casing onto the replacement."""
        if original.isupper():
            return replacement.upper()
        if original.islower():
            return replacement.lower()
        if original.istitle():
            return replacement.title()
        return replacement

    @staticmethod
    def _normalize(text: str) -> str:
        """Lowercase, strip, collapse whitespace, and remove footnote markers.

        Ensures that "Kushal Subbayya Hegde*^&" normalizes to the same key
        as "Kushal Subbayya Hegde", so the anonymizer produces consistent
        fake names regardless of whether footnote markers are attached.
        """
        FOOTNOTE_CHARS = set("*^&†‡§#")
        cleaned = text.strip()
        # Strip trailing footnote markers
        while cleaned and cleaned[-1] in FOOTNOTE_CHARS:
            cleaned = cleaned[:-1]
        # Strip leading footnote markers (rare but defensive)
        while cleaned and cleaned[0] in FOOTNOTE_CHARS:
            cleaned = cleaned[1:]
        return " ".join(cleaned.strip().lower().split())


class BlackoutMapper:
    """
    Replaces PII with solid black-bar characters (█████).

    Unlike EntityMapper which generates realistic fakes, this mapper
    produces traditional redaction bars matching the original text length.
    Implements the same interface as EntityMapper so they're interchangeable.
    """

    def __init__(self, bar_char: str = "█"):
        self.bar_char = bar_char
        self.entity_map: Dict[str, Dict] = {}

    def get_replacement(self, original_text: str, entity_type: str) -> str:
        """Return a bar of █ characters matching the original text length."""
        key = original_text.strip().lower()
        replacement = self.bar_char * max(len(original_text.strip()), 3)

        if key not in self.entity_map:
            self.entity_map[key] = {
                "type": entity_type,
                "original": original_text.strip(),
                "replacement": "[REDACTED]",
            }

        return replacement

    def save_map(self, filepath: str) -> None:
        """Save the entity map to a JSON file."""
        os.makedirs(os.path.dirname(filepath), exist_ok=True)
        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(self.entity_map, f, indent=2, ensure_ascii=False)

    def get_stats(self) -> dict:
        """Return summary statistics."""
        by_type: Dict[str, int] = {}
        for entry in self.entity_map.values():
            t = entry["type"]
            by_type[t] = by_type.get(t, 0) + 1
        return {
            "total_unique_entities": len(self.entity_map),
            "by_type": by_type,
        }
