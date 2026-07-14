import sys
import json
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "engine"))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "utils"))

from llm_client import get_client

class VisionOCRAgent:
    def __init__(self, prompts_dir: Path = None):
        self.client = get_client()
        self.prompts_dir = prompts_dir or (Path(__file__).resolve().parent.parent.parent / "prompts")
        
        # We load the existing ocr_cleanup.txt and wrap it with vision instructions
        with open(self.prompts_dir / "ocr_cleanup.txt", "r", encoding="utf-8") as f:
            cleanup_rules = f.read()
            
        self.system_prompt = f"""You are a Precision Vision Text Extraction Engine.

Your task is to read the text from the provided image and return a JSON object with two fields:
1. `raw_ocr`: The exact, literal text you see in the image, preserving all line breaks.
2. `cleaned_text`: The text after applying the cleanup rules below.

If the image contains NO text, return "NO_TEXT" for both fields.

=== CLEANUP RULES ===
{cleanup_rules}

=== OUTPUT FORMAT ===
Return ONLY valid JSON:
{{
  "raw_ocr": "exact text from image",
  "cleaned_text": "cleaned text"
}}
"""

    def extract(self, image_path: str) -> dict:
        """Extracts text from an image and applies cleanup in a single API call."""
        
        print(f"  [VISION OCR] Processing image: {Path(image_path).name}")
        
        # Single LLM call using Vision (Tier 1 Fast Model)
        result = self.client.call_json(
            prompt="Extract the text from this image and apply the cleanup rules. Return JSON only.",
            system=self.system_prompt,
            model_tier="fast", # Tier 1 fast model (3.1 lite flash proxy config)
            temperature_key="evaluation", # Keep temperature low (0.0) for perfect OCR extraction
            image_path=image_path
        )
        
        if "error" in result:
            print(f"  [VISION OCR ERROR] {result['error']}")
            return {"raw_ocr": "", "cleaned_text": ""}
            
        # Ensure fallback defaults if keys are missing
        raw_ocr = result.get("raw_ocr", "")
        cleaned_text = result.get("cleaned_text", "")
        
        # Check if the image was blank
        if raw_ocr == "NO_TEXT" or cleaned_text == "NO_TEXT":
            return {"raw_ocr": "", "cleaned_text": ""}
            
        return {
            "raw_ocr": raw_ocr,
            "cleaned_text": cleaned_text
        }
