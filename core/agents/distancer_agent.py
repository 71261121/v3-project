"""
distancer_agent.py — V2 NEW
Fixes V1 Bug B3 (strategy conflict) + B5 (no similarity measurement).
Does ONLY copyright distancing: 10-20% word replacement, never a full
creative rewrite. Every attempt is measured with SimilarityEngine and
checked against ProtectedWordsValidator before being accepted. Retries
with varied temperature if the result lands outside the similarity
"sweet spot" (blueprint Section 8: Similarity Out-of-Range retry logic).
"""

import sys
import json
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "engine"))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "utils"))

from llm_client import get_client
from similarity import SimilarityEngine
from protected_words import ProtectedWordsValidator


from evaluator_agent import EvaluatorAgent

class DistancerAgent:
    def __init__(self, prompts_dir: Path = None, max_attempts: int = 3,
                 sweet_spot: tuple = None, hook_default: str = "A hard truth."):
        self.client = get_client()
        self.prompts_dir = prompts_dir or (Path(__file__).resolve().parent.parent.parent / "prompts")
        with open(self.prompts_dir / "quote_distancer.txt", "r", encoding="utf-8") as f:
            self.system_prompt = f.read()
        self.similarity = SimilarityEngine(sweet_spot=sweet_spot)
        self.protected = ProtectedWordsValidator()
        self.evaluator = EvaluatorAgent(prompts_dir)
        self.max_attempts = max_attempts
        self.hook_default = hook_default

    def distance(self, cleaned_text: dict) -> dict:
        original = cleaned_text["cleaned_text"]

        distanced, hook, typography_hint = "", self.hook_default, "medium"
        sim, pw = None, None

        for attempt in range(1, self.max_attempts + 1):
            # Vary temperature per retry so a stuck-out-of-range result actually changes
            temp_key = "generation" if attempt == 1 else "evolution"

            result = self.client.call(
                prompt=f"ORIGINAL QUOTE:\n{original}\n\nOUTPUT ONLY THE FINAL JSON OBJECT. Do not repeat the system prompt.",
                system=self.system_prompt,
                model_tier="strong",
                temperature_key=temp_key,
            )

            if not result["success"] or not result.get("content"):
                continue

            try:
                content = result["content"].strip()
                if content.startswith("```json"):
                    content = content[7:]
                if content.startswith("```"):
                    content = content[3:]
                if content.endswith("```"):
                    content = content[:-3]
                parsed = json.loads(content.strip())
                distanced = parsed.get("distanced_quote", "")
                hook = parsed.get("hook", "A hard truth.")
                typography_hint = parsed.get("typography_hint", "medium")
            except Exception as e:
                print(f"  [Distancer] Warning - JSON parse failed, attempting regex fallback: {e}")
                # Fatal Bug Fix: Never blindly assign the raw LLM string to distanced!
                # If JSON fails (e.g. unescaped quotes), we try a safe regex extraction.
                import re
                content_str = str(result.get("content", "")).strip()
                
                # Gemini sometimes repeats the system prompt. If so, take only the last part.
                if "FINAL OUTPUT" in content_str:
                    content_str = content_str.split("FINAL OUTPUT")[-1]
                elif "{" in content_str and "}" in content_str:
                    # Take the last JSON block
                    content_str = "{" + content_str.rpartition("{")[2].rpartition("}")[0] + "}"

                dq_match = re.search(r'"distanced_quote"\s*:\s*"(.*?)(?<!\\)"\s*(?:,|\})', content_str, re.DOTALL)
                if dq_match:
                    distanced = dq_match.group(1).replace('\\"', '"').replace('\\n', '\n')
                    hook_match = re.search(r'"hook"\s*:\s*"(.*?)"', content_str)
                    hook = hook_match.group(1) if hook_match else self.hook_default
                    typo_match = re.search(r'"typography_hint"\s*:\s*"(.*?)"', content_str)
                    typography_hint = typo_match.group(1) if typo_match else "medium"
                else:
                    print(f"  [Distancer] Invalid JSON from LLM: {e}. Retrying...")
                    continue

            if not distanced:
                continue

            sim = self.similarity.compute(original, distanced)
            pw = self.protected.validate(original, distanced)

            if sim["in_sweet_spot"] and pw["passed"]:
                # --- NEW QUALITY GATE (LLM JUDGE) ---
                evaluation = self.evaluator.evaluate(original, distanced)
                
                # We always log the evaluation attempt (whether pass or fail)
                print(f"  Attempt {attempt}: sim={sim['combined_score']:.3f}, pw={len(pw['violations'])}, judge={evaluation['approved']} -> {evaluation['reason']}")
                
                if evaluation["approved"]:
                    return {
                        "distanced_text": distanced,
                        "hook": hook,
                        "typography_hint": typography_hint,
                        "similarity": sim,
                        "protected_words": pw,
                        "evaluation": evaluation,
                        "attempts": attempt,
                    }
                else:
                    # The judge rejected it. Continue to the next loop iteration (retry)
                    # We store the last evaluation so if it fails completely, we can see why.
                    last_evaluation = evaluation
            else:
                print(f"  Attempt {attempt}: sim={sim['combined_score']:.3f}, pw={len(pw['violations'])} -> retrying...")

        # Max attempts exhausted: return best-effort result flagged for manual review.
        return {
            "distanced_text": distanced,
            "hook": hook,
            "typography_hint": typography_hint,
            "similarity": sim or {"combined_score": 0.0, "in_sweet_spot": False, "risk_level": "UNKNOWN"},
            "protected_words": pw or {"passed": False, "violations": ["no successful LLM response"]},
            "evaluation": last_evaluation if 'last_evaluation' in locals() else {"approved": False, "reason": "Failed similarity or protected words checks."},
            "attempts": self.max_attempts,
            "warning": "Could not reach sweet spot after max attempts",
        }


if __name__ == "__main__":
    print("This module requires a running LLM proxy at :4007 for the .distance() call itself.")
    print("Use similarity.py and protected_words.py standalone tests to validate the scoring logic.")
