"""
similarity.py — V2 NEW
Fixes V1 Bug B5: V1 had ZERO similarity measurement. "PASS" was
self-reported by the pipeline with no actual check that distancing
had occurred, or that meaning was preserved.

Combines three measurements into one score:
  - char_similarity  (SequenceMatcher / Levenshtein-style ratio)  weight 0.40
  - word_similarity  (Jaccard index over the word sets)           weight 0.40
  - ngram_similarity (Jaccard index over bigrams)                 weight 0.20

Pure Python — difflib + re only, no external dependencies, so it can
be unit tested standalone before any LLM is involved (Session 1 build
order: no dependencies yet).
"""

import re
from difflib import SequenceMatcher

DEFAULT_WEIGHTS = {"char": 0.40, "word": 0.40, "ngram": 0.20}
DEFAULT_SWEET_SPOT = (0.70, 0.98)


def compute_ngrams(text: str, n: int) -> set:
    words = text.split()
    if len(words) < n:
        return set()
    return set(zip(*[words[i:] for i in range(n)]))


class SimilarityEngine:
    def __init__(self, weights: dict = None, sweet_spot: tuple = None):
        self.weights = weights or DEFAULT_WEIGHTS
        self.sweet_spot_min, self.sweet_spot_max = sweet_spot or DEFAULT_SWEET_SPOT

    def compute(self, original: str, tweaked: str) -> dict:
        orig_clean = self._clean(original)
        twk_clean = self._clean(tweaked)

        # 1. Character-level similarity
        char_sim = SequenceMatcher(None, orig_clean, twk_clean, autojunk=False).ratio()

        # 2. Word-level similarity (Jaccard)
        orig_words = set(orig_clean.split())
        twk_words = set(twk_clean.split())
        union_words = orig_words | twk_words
        word_sim = (len(orig_words & twk_words) / len(union_words)) if union_words else 0.0

        # 3. Bigram similarity (Jaccard)
        orig_bigrams = compute_ngrams(orig_clean, 2)
        twk_bigrams = compute_ngrams(twk_clean, 2)
        union_bigrams = orig_bigrams | twk_bigrams
        ngram_sim = (len(orig_bigrams & twk_bigrams) / len(union_bigrams)) if union_bigrams else 0.0

        combined = (
            char_sim * self.weights["char"]
            + word_sim * self.weights["word"]
            + ngram_sim * self.weights["ngram"]
        )

        # Dynamic Sweet Spot calculation
        word_count = len(orig_words)
        has_list = bool(re.search(r'\b\d+[\.\)]\s', original))
        
        dynamic_min = self.sweet_spot_min
        if word_count <= 15:
            dynamic_min = 0.20  # Ultra-permissive for micro-quotes
        elif word_count <= 30 or has_list:
            dynamic_min = 0.35  # Highly permissive for lists and short quotes
        else:
            dynamic_min = 0.50  # Default minimum for normal quotes

        in_sweet = dynamic_min <= combined <= self.sweet_spot_max

        return {
            "char_similarity": round(char_sim, 3),
            "word_similarity": round(word_sim, 3),
            "ngram_similarity": round(ngram_sim, 3),
            "combined_score": round(combined, 3),
            "risk_level": self._get_risk(combined, dynamic_min),
            "in_sweet_spot": in_sweet,
        }

    @staticmethod
    def _clean(text: str) -> str:
        return re.sub(r"[^\w\s]", "", text.lower()).strip()

    @staticmethod
    def _get_risk(score: float, dynamic_min: float) -> str:
        if score >= 0.99:
            return "CRITICAL"   # Exact duplicate -> copyright risk
        elif score >= dynamic_min + 0.10:
            return "LOW"        # Sweet spot for minimal tweaks
        elif score >= dynamic_min:
            return "MEDIUM"     # Slightly heavily tweaked
        else:
            return "HIGH"       # Completely rewritten -> reject


if __name__ == "__main__":
    # Standalone smoke test — run: python similarity.py
    engine = SimilarityEngine()
    original = "some people only loved me in ways that were convenient for them"
    identical = "some people only loved me in ways that were convenient for them"
    distanced = "some folks only cared for me in ways that suited them"
    unrelated = "the weather today is sunny and warm across the entire region"

    print("Identical (expect CRITICAL, ~1.0):", engine.compute(original, identical))
    print("Distanced (expect LOW/MEDIUM, sweet spot likely True):", engine.compute(original, distanced))
    print("Unrelated (expect HIGH):", engine.compute(original, unrelated))
