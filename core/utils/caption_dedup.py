"""
caption_dedup.py — V2 NEW
Fixes V1 Bug B12: V1 had no caption deduplication at all across the
185 posts, so identical/near-identical captions could repeat.

Maintains a persistent history file (JSON) of every caption generated
so far, keyed by shortcode, and flags a new caption as non-unique if
it's too similar (>= dedup_threshold) to ANY previous caption.
"""

import json
import threading
from pathlib import Path
from difflib import SequenceMatcher


class CaptionDeduplicator:
    def __init__(self, history_path: str, dedup_threshold: float = 0.75):
        self.history_path = Path(history_path)
        self.dedup_threshold = dedup_threshold
        self._lock = threading.RLock()
        self.history = self._load()

    def _load(self) -> dict:
        if self.history_path.exists():
            try:
                with open(self.history_path, "r", encoding="utf-8") as f:
                    return json.load(f)
            except (json.JSONDecodeError, OSError):
                return {}
        return {}

    def _save(self):
        self.history_path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.history_path, "w", encoding="utf-8") as f:
            json.dump(self.history, f, indent=2, ensure_ascii=False)

    def check(self, new_caption: str):
        """Returns (is_unique: bool, max_similarity_to_any_previous: float). Thread-safe."""
        with self._lock:
            if not self.history:
                return True, 0.0

            max_sim = 0.0
            # snapshot to avoid mutation during iteration
            history_snapshot = list(self.history.items())

        for _shortcode, prev_caption in history_snapshot:
            sim = SequenceMatcher(None, new_caption[:200], prev_caption[:200]).ratio()
            max_sim = max(max_sim, sim)

        is_unique = max_sim < self.dedup_threshold
        return is_unique, round(max_sim, 3)

    def add(self, shortcode: str, caption: str):
        """Thread-safe add to history."""
        with self._lock:
            self.history[shortcode] = caption
            self._save()


if __name__ == "__main__":
    # Standalone smoke test — run: python caption_dedup.py
    import tempfile, os

    tmp = os.path.join(tempfile.gettempdir(), "caption_history_test.json")
    if os.path.exists(tmp):
        os.remove(tmp)

    dedup = CaptionDeduplicator(tmp, dedup_threshold=0.75)

    c1 = "The hardest part wasn't that they left, it was realizing I gave more than I got. #selfworth #boundaries"
    is_unique, sim = dedup.check(c1)
    print("First caption unique?", is_unique, sim)
    dedup.add("rank_001", c1)

    c2 = "The hardest part wasn't that they left, it was realizing I gave more than I received. #selfworth #boundaries"
    is_unique, sim = dedup.check(c2)
    print("Near-duplicate caption unique?", is_unique, sim)

    os.remove(tmp)
