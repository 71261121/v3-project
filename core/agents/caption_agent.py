"""
caption_agent.py — V2 NEW
Fixes V1 Bug B8 (engagement data ignored), B11 (no hashtag performance
context), B12 (no caption dedup). Receives the full llm_context built by
data_loader.py (tier, engagement, top comments, original hashtags) so the
caption is actually informed by what worked, instead of guessing blind.
"""

import sys
import json
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "utils"))

from llm_client import get_client
from caption_dedup import CaptionDeduplicator


class CaptionAgent:
    def __init__(self, prompts_dir: Path = None, history_path: str = None, dedup_threshold: float = 0.75):
        self.client = get_client()
        self.prompts_dir = prompts_dir or (Path(__file__).resolve().parent.parent.parent / "prompts")
        with open(self.prompts_dir / "caption_generator.txt", "r", encoding="utf-8") as f:
            self.system_prompt = f.read()

        default_history = Path(__file__).resolve().parent.parent.parent / "data" / "logs" / "caption_history.json"
        self.dedup = CaptionDeduplicator(str(history_path or default_history), dedup_threshold=dedup_threshold)

    def generate(self, validated_input: dict, distanced_text: dict) -> dict:
        context = validated_input["llm_context"]
        original_caption = validated_input["original_caption"]
        distanced_quote = distanced_text["distanced_text"]

        prompt = f"""ENGAGEMENT CONTEXT:
{context}

ORIGINAL CAPTION (for intent reference only — do NOT copy):
{original_caption}

DISTANCED QUOTE (this is the quote that will appear in the image):
{distanced_quote}

Generate a fresh caption based on the above."""

        result = self.client.call(
            prompt=prompt,
            system=self.system_prompt,
            model_tier="fast",
            temperature_key="generation",
            json_mode=True,
        )

        if not result["success"]:
            # Error Recovery Path (blueprint Section 8): fallback = original caption, minimal rewrite
            fallback_caption = original_caption
            return {
                "caption_text": fallback_caption,
                "hashtags": validated_input.get("original_hashtags", []),
                "full_caption": fallback_caption,
                "word_count": len(fallback_caption.split()),
                "hashtag_count": len(validated_input.get("original_hashtags", [])),
                "cta_present": False,
                "is_unique": False,
                "similarity_to_previous": 1.0,
                "fallback_used": True,
            }

        try:
            parsed = json.loads(result["content"])
            caption_text = parsed.get("caption", "")
            hashtags = parsed.get("hashtags", [])
        except Exception as e:
            print(f"  [CaptionAgent] Warning - JSON parse failed: {e}")
            content = result["content"]
            hashtags = [w.strip("#") for w in content.split() if w.startswith("#")]
            caption_text = content

        hashtag_str = " ".join(f"#{h}" for h in hashtags)
        full_caption = f"{caption_text}\n\n{hashtag_str}"

        is_unique, similarity_to_prev = self.dedup.check(full_caption)
        self.dedup.add(validated_input["shortcode"], full_caption)

        return {
            "caption_text": caption_text,
            "hashtags": hashtags,
            "full_caption": full_caption,
            "word_count": len(caption_text.split()),
            "hashtag_count": len(hashtags),
            "cta_present": any(w in caption_text.lower() for w in ["save", "share", "comment", "tag"]),
            "is_unique": is_unique,
            "similarity_to_previous": round(similarity_to_prev, 3),
            "fallback_used": False,
        }


if __name__ == "__main__":
    print("This module requires a running LLM proxy at :4007 for the .generate() call itself.")
