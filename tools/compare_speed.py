import json
from pathlib import Path

verified_dir = Path("E:/quote_automation_v3/data/verified")
folders = sorted([f for f in verified_dir.iterdir() if f.is_dir()], key=lambda x: int(x.name.split('_')[1]))

print(f"{'Rank':<10} | {'OCR Time (s)':<15} | {'LLM Time (s)':<15} | {'Render Time (s)':<15} | {'Total Time (s)':<15}")
print("-" * 80)

for folder in folders[-15:]:  # Just check the last 15
    audit_file = folder / "audit.json"
    if audit_file.exists():
        with open(audit_file, "r", encoding="utf-8") as f:
            audit = json.load(f)
            timing = audit.get("timing", {})
            if not timing:
                continue
            rank = folder.name.split('_')[1]
            ocr_time = timing.get("stage_ocr_seconds", 0)
            llm_time = timing.get("stage_llm_seconds", 0)
            render_time = timing.get("stage_render_seconds", 0)
            total_time = timing.get("total_seconds", 0)
            
            # Add a marker if it's the new system (Rank >= 201)
            marker = " (NEW VISION)" if int(rank) >= 201 else " (OLD LOCAL)"
            print(f"Rank {rank:<5}{marker:<13} | {ocr_time:<15.1f} | {llm_time:<15.1f} | {render_time:<15.1f} | {total_time:<15.1f}")
