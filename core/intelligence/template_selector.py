"""
Template Selector — Intelligently assigns templates based on quote emotion and past performance.
"""
import random
from core.agents.llm_client import LLMClient
from core.intelligence.engagement_db import EngagementDB
from core.engine.renderer import TEMPLATE_ROTATION, PALETTES

class TemplateSelector:
    # Broad emotion buckets mapped to templates that visually fit them
    EMOTION_MAP = {
        "grief_loss":    ["misty_linen", "midnight_blue"],
        "love_romance":  ["velvet_rose", "blush_noir"],
        "healing_hope":  ["sage_whisper", "soft_dawn"],
        "anger_truth":   ["dusk_violet", "midnight_blue"],
        "nostalgia":     ["golden_hour", "ivory_silk"],
        "unknown":       TEMPLATE_ROTATION  # fallback to all
    }

    def __init__(self, llm_client: LLMClient = None, db: EngagementDB = None):
        self.client = llm_client
        self.db = db
        # Static sequential index as a fallback for pure rotation
        self._seq_idx = 0

    def select(self, text: str) -> dict:
        """
        1. Classify emotion of quote
        2. Query DB for best template for this emotion
        3. Fallback to random template from emotion bucket
        Returns: {"template": "...", "emotion_tag": "..."}
        """
        # 1. Fast LLM Emotion Classification
        emotion = self._classify_emotion(text)
        
        # 2. Try to get best template from engagement history
        best_template = None
        if self.db:
            best_template = self.db.get_best_template_for_emotion(emotion)
            
        # 3. Fallback: random from mapped bucket
        if best_template and best_template in PALETTES:
            selected = best_template
        else:
            options = self.EMOTION_MAP.get(emotion, TEMPLATE_ROTATION)
            # Add a bit of randomness but favor rotation to avoid staleness
            self._seq_idx = (self._seq_idx + 1) % len(options)
            selected = options[self._seq_idx]
            
        return {"template": selected, "emotion_tag": emotion}

    def _classify_emotion(self, text: str) -> str:
        """Uses fast LLM tier to classify emotion. Defaults to 'unknown' on error."""
        if not self.client:
            return "unknown"
            
        prompt = (
            f"Quote: \"{text}\"\n\n"
            "Classify the primary emotion of this quote into exactly one of these categories:\n"
            "- grief_loss\n"
            "- love_romance\n"
            "- healing_hope\n"
            "- anger_truth\n"
            "- nostalgia\n\n"
            "Return ONLY the category name. No other text."
        )
        
        res = self.client.call(
            prompt=prompt,
            system="You are an expert emotion classifier.",
            model_tier="fast",
            temperature_key="evaluation", # low temp
            max_tokens=20
        )
        
        if res["success"]:
            tag = res["content"].strip().lower()
            if tag in self.EMOTION_MAP:
                return tag
                
        return "unknown"
