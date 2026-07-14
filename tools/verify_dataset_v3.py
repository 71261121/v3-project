import json
from collections import defaultdict
from pathlib import Path

dataset_path = Path(r"E:\quote_automation_v3\data\verified\master_dataset.jsonl")

if not dataset_path.exists():
    print(f"Error: File not found at {dataset_path}")
    exit(1)

total_lines = 0
shortcodes = defaultdict(list)
ranks = []
invalid_json_lines = []
missing_fields = []
empty_quotes = []

with open(dataset_path, "r", encoding="utf-8") as f:
    for line_num, line in enumerate(f, 1):
        line = line.strip()
        if not line:
            continue
        total_lines += 1
        try:
            data = json.loads(line)
        except json.JSONDecodeError:
            invalid_json_lines.append(line_num)
            continue
            
        post_meta = data.get("post_metadata", {})
        verified_out = data.get("verified_output", {})
        
        shortcode = post_meta.get("shortcode")
        rank = post_meta.get("rank")
        quote = verified_out.get("distanced_quote")
        
        if shortcode:
            shortcodes[shortcode].append(line_num)
        
        if rank is not None:
            ranks.append(rank)
            
        if not quote or quote.strip() == "":
            empty_quotes.append(line_num)

        # Check critical fields
        if not post_meta.get("tier"): missing_fields.append((line_num, "tier"))
        if not verified_out.get("final_caption"): missing_fields.append((line_num, "final_caption"))

print("=== MICRO-LEVEL VERIFICATION REPORT ===")
print(f"Total Entries Parsed: {total_lines}")

if invalid_json_lines:
    print(f"[!] Found {len(invalid_json_lines)} lines with invalid JSON.")
else:
    print("[+] JSON Formatting: Perfect.")

duplicates = {code: lines for code, lines in shortcodes.items() if len(lines) > 1}
if duplicates:
    print(f"[!] Found {len(duplicates)} duplicate shortcodes!")
else:
    print("[+] Shortcodes Uniqueness: 100% Unique. Zero Duplicates.")

if ranks:
    duplicates_ranks = [r for r in set(ranks) if ranks.count(r) > 1]
    if duplicates_ranks:
        print(f"[!] Found {len(duplicates_ranks)} DUPLICATE ranks! Ranks: {duplicates_ranks}")
    else:
        print("[+] Ranks Uniqueness: 100% Unique. Zero Duplicates.")
        
    print(f"[i] Rank range: {min(ranks)} to {max(ranks)}")
    
    expected_ranks = set(range(1, max(ranks) + 1))
    actual_ranks = set(ranks)
    missing_ranks = sorted(list(expected_ranks - actual_ranks))
    print(f"[i] Total missing ranks (likely rejected posts): {len(missing_ranks)}")

if empty_quotes:
    print(f"[!] Found {len(empty_quotes)} entries with EMPTY distanced quotes!")
else:
    print("[+] Distanced Quotes: All entries have valid quote content.")

if missing_fields:
    print(f"[!] Found {len(missing_fields)} missing critical fields!")
else:
    print("[+] Critical Fields: All entries are fully populated.")

