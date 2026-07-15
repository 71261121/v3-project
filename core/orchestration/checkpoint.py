"""
checkpoint.py — V2 NEW
Fixes V1 Bug B4 (core/orchestration/ was completely empty — verified,
the folder existed but had zero files) and B7 (rank_002 got stuck
mid-pipeline after a failed AI call and never resumed — verified in
real failed_jobs.json: {"folder": "rank_002_DYObeAJOD8P",
"error": "AI failed to generate masterpiece JSON."} with no retry
and no way to pick back up from where it stopped).

A simple state machine: every stage writes its checkpoint entry BEFORE
running, and a "_DONE" entry after success. On restart, run.py can
ask should_skip_stage() to know exactly which stages are already done
for a given folder, instead of re-running everything from scratch.
"""

import json
from pathlib import Path
from collections import Counter
import threading

STAGES = [
    "PENDING", "VALIDATING", "VALIDATING_DONE",
    "EXTRACTING", "EXTRACTING_DONE",
    "CLEANING", "CLEANING_DONE",
    "DISTANCING", "DISTANCING_DONE",
    "CAPTIONING", "CAPTIONING_DONE",
    "RENDERING", "RENDERING_DONE",
    "VERIFYING", "VERIFYING_DONE", "DONE", "FAILED",
]


class Checkpoint:
    def __init__(self, checkpoint_path: str):
        self.path = Path(checkpoint_path)
        self.lock = threading.Lock()
        self.data = self._load()

    def _load(self) -> dict:
        if self.path.exists():
            try:
                with open(self.path, "r", encoding="utf-8") as f:
                    return json.load(f)
            except (json.JSONDecodeError, OSError):
                # Corrupted checkpoint — start fresh rather than crash
                return {}
        return {}

    def _save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump(self.data, f, indent=2, ensure_ascii=False)

    def save(self, folder: str, stage: str):
        with self.lock:
            self.data[folder] = stage
            self._save()

    def get_stage(self, folder: str) -> str:
        with self.lock:
            return self.data.get(folder, "PENDING")

    def is_done(self, folder: str) -> bool:
        with self.lock:
            return self.data.get(folder) == "DONE"

    def should_skip_stage(self, folder: str, stage: str) -> bool:
        """True if this stage was already completed on a previous run."""
        current = self.get_stage(folder)
        curr_idx = STAGES.index(current) if current in STAGES else 0
        done_marker = stage + "_DONE"
        stage_done_idx = STAGES.index(done_marker) if done_marker in STAGES else 0
        return curr_idx > stage_done_idx

    def get_summary(self) -> dict:
        with self.lock:
            counts = Counter(self.data.values())
            return {
                "done": counts.get("DONE", 0),
                "failed": counts.get("FAILED", 0),
                "in_progress": len(self.data) - counts.get("DONE", 0) - counts.get("FAILED", 0),
                "total_tracked": len(self.data),
            }


if __name__ == "__main__":
    # Standalone smoke test — run: python checkpoint.py
    import tempfile, os

    tmp = os.path.join(tempfile.gettempdir(), "checkpoint_test.json")
    if os.path.exists(tmp):
        os.remove(tmp)

    cp = Checkpoint(tmp)
    cp.save("rank_002_DYObeAJOD8P", "DISTANCING")  # simulate V1's stuck-forever case
    print("Stage:", cp.get_stage("rank_002_DYObeAJOD8P"))
    print("Should skip VALIDATING?", cp.should_skip_stage("rank_002_DYObeAJOD8P", "VALIDATING"))
    print("Should skip DISTANCING?", cp.should_skip_stage("rank_002_DYObeAJOD8P", "DISTANCING"))
    print("Summary:", cp.get_summary())

    os.remove(tmp)
