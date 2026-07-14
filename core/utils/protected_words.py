"""
protected_words.py — V2 NEW
Fixes V1 Bug B13: protected words were enforced by prompt text ONLY.
An LLM can ignore prompt instructions; this module checks the actual
output in code, after every LLM call, so a violation can never slip
through silently.

Three tiers:
  NEVER_TOUCH  -> hard failure if removed (validate().passed = False)
  RARELY_TOUCH -> soft warning only, does not fail the gate
"""

NEVER_TOUCH = {
    "god", "allah", "lord", "mother", "father",
    "death", "die", "died", "loss", "family"
}

RARELY_TOUCH = {
    "peace", "silence", "soul", "heart", "love",
    "healing", "pain", "hurt", "calm"
}


class ProtectedWordsValidator:
    """Validates that emotionally-critical words survive the distancing pass."""

    def validate(self, original: str, tweaked: str) -> dict:
        orig_words = set(self._tokenize(original))
        twk_words = set(self._tokenize(tweaked))

        violations = []
        warnings = []

        # NEVER_TOUCH: hard failure if the word existed in the original
        # but disappeared entirely from the distanced/tweaked text.
        for word in NEVER_TOUCH:
            if word in orig_words and word not in twk_words:
                violations.append(f"NEVER_TOUCH word '{word}' removed from distanced quote")

        # RARELY_TOUCH: warning only, does not fail the quality gate.
        for word in RARELY_TOUCH:
            if word in orig_words and word not in twk_words:
                warnings.append(f"RARELY_TOUCH word '{word}' was changed")

        return {
            "violations": violations,
            "warnings": warnings,
            "passed": len(violations) == 0,
            "never_touch_found_in_original": sorted(NEVER_TOUCH & orig_words),
            "rarely_touch_found_in_original": sorted(RARELY_TOUCH & orig_words),
            "never_touch_preserved": sorted(w for w in NEVER_TOUCH if w in orig_words and w in twk_words),
        }

    @staticmethod
    def _tokenize(text: str) -> list:
        import re
        # Strip punctuation so "love," / "love." / "Love" all match "love"
        cleaned = re.sub(r"[^\w\s]", " ", text.lower())
        return cleaned.split()


if __name__ == "__main__":
    # Standalone smoke test — run: python protected_words.py
    validator = ProtectedWordsValidator()
    original = "some people only loved me in ways that were convenient, but I have no family left."
    tweaked_ok = "some folks merely cared for me in ways that suited them, but I have no family left."
    tweaked_bad = "some folks merely cared for them in ways that suited them, alone in the world."

    print("PASS case:", validator.validate(original, tweaked_ok))
    print("FAIL case:", validator.validate(original, tweaked_bad))
