import json
from collections import defaultdict
from pathlib import Path

dataset_path = Path(r"E:\quote_automation_v3\data\verified\master_dataset.jsonl")

total_lines = 0
verified_count = 0
shortcodes = defaultdict(list)
ranks = []
invalid_json = []
missing_fields = []
empty_quotes = []

with open(dataset_path, "r", encoding="utf-8") as f:
    for line_num, line in enumerate(f, 1):
        line = line.strip()
        if not line: continue
        total_lines += 1
        
        try:
            data = json.loads(line)
        except:
            invalid_json.append(line_num)
            continue
            
        post_meta = data.get("post_metadata", {})
        verified_out = data.get("verified_output", {})
        
        shortcode = post_meta.get("shortcode")
        rank = post_meta.get("rank")
        
        if shortcode:
            shortcodes[shortcode].append(line_num)
        if rank is not None:
            ranks.append(rank)

        # Only check posts that have ACTUALLY been processed by the pipeline
        template_used = verified_out.get("template_used")
        if not template_used: 
            continue
            
        verified_count += 1
        
        quote = verified_out.get("distanced_quote")
        caption = verified_out.get("final_caption")
        
        if not quote or quote.strip() == "":
            empty_quotes.append(line_num)
        if not caption or caption.strip() == "":
            missing_fields.append((line_num, "final_caption"))

print("=== MICRO-LEVEL VERIFICATION REPORT (V3) ===")
print(f"Total Database Rows: {total_lines}")
print(f"Fully Processed & Verified Posts: {verified_count}")
print(f"Duplicate Ranks (in entire DB): {[r for r in set(ranks) if ranks.count(r) > 1]}")
print(f"Duplicate Shortcodes: {[c for c, ls in shortcodes.items() if len(ls) > 1]}")
print(f"Processed posts with missing/empty quotes: {len(empty_quotes)}")
print(f"Processed posts with missing fields: {len(missing_fields)}")
if empty_quotes:
    print(f"Lines with empty quotes: {empty_quotes}")
