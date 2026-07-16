"""
Quality Predictor — Pre-flight gate to save LLM API calls.
"""
import re
from core.utils.protected_words import ProtectedWordsValidator

class QualityPredictor:
    def __init__(self, protected_words_manager: ProtectedWordsValidator = None):
        self.pw_manager = protected_words_manager or ProtectedWordsValidator()

    def will_pass(self, text: str) -> dict:
        """
        Runs fast, static heuristics to decide if a quote is worth processing.
        Returns:
            {"pass": True/False, "reason": "...", "confidence": float}
        """
        if not text or not text.strip():
            return {"pass": False, "reason": "Empty text", "confidence": 1.0}
            
        words = text.split()
        word_count = len(words)
        
        # 1. Length check
        if word_count < 3:
            return {"pass": False, "reason": "Text too short (<3 words)", "confidence": 0.95}
            
        if word_count > 150:
            return {"pass": False, "reason": "Text too long (>150 words)", "confidence": 0.80}

        # 2. Gibberish / Symbols check (if less than 50% alphanumeric chars)
        alpha_chars = sum(1 for c in text if c.isalnum())
        total_chars = len(text.replace(" ", "").replace("\n", ""))
        
        if total_chars > 0 and (alpha_chars / total_chars) < 0.5:
            return {"pass": False, "reason": "High non-alphanumeric ratio (gibberish detected)", "confidence": 0.90}
            
        # 3. Protected Words pre-check
        # If there are protected words, distancing is riskier but usually allowed if minimal.
        # However, if > 30% of words are protected, it's almost guaranteed to fail evaluate.
        from core.utils.protected_words import NEVER_TOUCH
        
        orig_words = set(self.pw_manager._tokenize(text))
        found_protected = NEVER_TOUCH & orig_words
        num_protected = len(found_protected)
        
        if num_protected / max(1, word_count) > 0.3:
             return {"pass": False, "reason": f"Too many protected words ({num_protected})", "confidence": 0.85}

        # Passes all static checks
        return {"pass": True, "reason": "Passed pre-flight", "confidence": 0.90}
