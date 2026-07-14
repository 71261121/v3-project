import sys
import json
from pathlib import Path
from llm_client import get_client

class EvaluatorAgent:
    def __init__(self, prompts_dir: Path = None):
        self.client = get_client()
        self.prompts_dir = prompts_dir or (Path(__file__).resolve().parent.parent.parent / "prompts")
        with open(self.prompts_dir / "quote_evaluator.txt", "r", encoding="utf-8") as f:
            self.system_prompt = f.read()

    def evaluate(self, original_text: str, distanced_text: str) -> dict:
        prompt = f"ORIGINAL QUOTE:\n{original_text}\n\nREWRITTEN QUOTE:\n{distanced_text}"
        
        result = self.client.call(
            prompt=prompt,
            system=self.system_prompt,
            model_tier="strong",  # Gemini Flash is fast enough to act as a strong evaluator
            temperature_key="generation"
        )
        
        default_fail = {"approved": False, "reason": "Failed to parse evaluator response."}
        
        if not result["success"] or not result.get("content"):
            print(f"Evaluator API Call Failed: {result}")
            return default_fail
            
        try:
            content = result["content"].strip()
            if content.startswith("```json"):
                content = content[7:]
            if content.startswith("```"):
                content = content[3:]
            if content.endswith("```"):
                content = content[:-3]
            parsed = json.loads(content.strip())
            
            return {
                "approved": bool(parsed.get("approved", False)),
                "reason": str(parsed.get("reason", "No reason provided."))
            }
        except Exception as e:
            print(f"Error parsing evaluator response: {e}")
            print(f"Raw content was: {result.get('content')}")
            return default_fail
