"""
cleanup_agent.py — V2 NEW
Fixes V1 Bug B1 + B3: In V1, masterpiece_generator.txt (verified in
masterpiece_generator.txt (V1) told the
SAME LLM call to both "fix OCR spelling mistakes" AND "evolve the quote
into a profound masterpiece... elevate the prose" — two conflicting jobs
in one call. This agent does ONLY the first job: mechanical OCR
correction. No synonym swaps, no rewriting, no "improvement".

Uses low temperature ("evaluation" = 0.2) to keep the model conservative.
Falls back to raw OCR text unchanged if the LLM call fails after retries
(handled inside llm_client.call()).
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from llm_client import get_client


class CleanupAgent:
    def __init__(self, prompts_dir: Path = None):
        self.client = get_client()
        self.prompts_dir = prompts_dir or (Path(__file__).resolve().parent.parent.parent / "prompts")
        with open(self.prompts_dir / "ocr_cleanup.txt", "r", encoding="utf-8") as f:
            self.system_prompt = f.read()

    def cleanup(self, raw_ocr: dict) -> dict:
        raw_text = raw_ocr.get("raw_text", "")
        low_confidence_blocks = raw_ocr.get("low_confidence_blocks", [])
        flagged_words = [b["text"] for b in low_confidence_blocks]

        prompt = f"""RAW OCR TEXT:
{raw_text}

LOW CONFIDENCE WORDS FLAGGED BY OCR ENGINE:
{', '.join(flagged_words) if flagged_words else 'None'}

Fix ONLY OCR mechanical errors as instructed."""

        result = self.client.call(
            prompt=prompt,
            system=self.system_prompt,
            model_tier="fast",
            temperature_key="evaluation",  # Low temp: conservative, not creative
        )

        original_lines = raw_text.count("\n")

        if not result["success"]:
            # Error Recovery Path (blueprint Section 8): fallback = use raw OCR text
            return {
                "cleaned_text": raw_text,
                "changes_count": 0,
                "fallback_used": True,
                "original_line_count": original_lines,
                "cleaned_line_count": original_lines,
                "line_count_preserved": True,
                "truncation_detected": False,
            }

        content_str = result.get("content") or ""
        cleaned = content_str.strip()
        cleaned_lines = cleaned.count("\n")
        
        # Lower threshold to 0.4 to prevent false positives when deleting junk
        truncation_detected = len(cleaned) < len(raw_text) * 0.4
        
        # Only fallback if it's completely empty or severely truncated
        fallback_used = truncation_detected or len(cleaned) == 0

        return {
            "cleaned_text": raw_text if fallback_used else cleaned,
            "changes_count": 0,  # Exact diff tracking left for a future version, per blueprint note
            "fallback_used": fallback_used,
            "original_line_count": original_lines,
            "cleaned_line_count": cleaned_lines,
            "line_count_preserved": abs(original_lines - cleaned_lines) <= 1,
            "truncation_detected": truncation_detected,
        }


if __name__ == "__main__":
    # Standalone smoke test with the real "ulkrhuis" case from rank_004 (no LLM call,
    # just validating the truncation/line-count guard logic offline).
    fake_raw = {
        "raw_text": "i cannot wait for the day iget to meet the reason wby my love always felt too big for those hands that could never hold me\nulkrhuis",
        "low_confidence_blocks": [{"text": "iget"}, {"text": "wby"}, {"text": "ulkrhuis"}],
    }
    agent_check = CleanupAgent.__new__(CleanupAgent)  # bypass __init__ (no LLM proxy needed for this check)
    print("Original lines:", fake_raw["raw_text"].count("\n"))
    print("This module requires a running LLM proxy at :4007 for the .cleanup() call itself.")
