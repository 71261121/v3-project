"""
job_queue.py — V2 NEW
Part of the B4 fix (empty core/orchestration/). Builds a priority queue
so VIRAL posts (highest engagement, most valuable) get processed before
HIGH_PERFORMANCE and STANDARD posts — useful when running only a
partial batch, or when the pipeline is interrupted midway and you want
the best posts done first.
"""

import os
import json
from pathlib import Path


class JobQueue:
    """Priority queue: VIRAL -> HIGH_PERFORMANCE -> STANDARD"""

    TIER_PRIORITY = {
        "VIRAL": 1,
        "HIGH_PERFORMANCE": 2,
        "STANDARD": 3,
    }

    def build(self, input_dir: Path, verified_dir: Path = None, rejected_dir: Path = None, tier_filter: str = None) -> list:
        input_dir = Path(input_dir)
        folders = []

        # Build Source of Truth set from verified and rejected directories
        completed_folders = set()
        
        if verified_dir and verified_dir.exists():
            for f in os.listdir(verified_dir):
                completed_folders.add(f)
                
        if rejected_dir and rejected_dir.exists():
            for f in os.listdir(rejected_dir):
                completed_folders.add(f)

        for folder_name in sorted(os.listdir(input_dir)):
            if not folder_name.startswith("rank_"):
                continue
                
            # If it's already in verified/ or rejected/, skip it entirely
            if folder_name in completed_folders:
                continue
                
            folder_path = input_dir / folder_name
            if not folder_path.is_dir():
                continue

            info_path = folder_path / "info.json"
            tier = "STANDARD"
            rank = 999

            if info_path.exists():
                with open(info_path, "r", encoding="utf-8") as f:
                    info = json.load(f)
                tier = info.get("tier", "STANDARD")
                rank = info.get("rank", 999)

            if tier_filter and tier != tier_filter:
                continue

            folders.append({
                "folder_name": folder_name,
                "folder_path": folder_path,
                "tier": tier,
                "rank": rank,
                "priority": self.TIER_PRIORITY.get(tier, 3),
            })

        return sorted(folders, key=lambda x: (x["priority"], x["rank"]))


if __name__ == "__main__":
    # Standalone smoke test against real V1 input data (read-only).
    sample_input = Path(r"E:\quote_automation_v3\data\input\rank for v3")
    if sample_input.exists():
        queue = JobQueue().build(sample_input)
        print(f"Total folders queued: {len(queue)}")
        for item in queue[:5]:
            print(f"  [{item['priority']}] {item['tier']:>17} rank={item['rank']:<4} {item['folder_name']}")
    else:
        print(f"Sample input folder not found: {sample_input}")
