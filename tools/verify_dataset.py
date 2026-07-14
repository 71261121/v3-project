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

required_keys = ["rank", "shortcode", "tier", "engagement", "status", "content"]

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
            
        shortcode = data.get("shortcode")
        rank = data.get("rank")
        
        if shortcode:
            shortcodes[shortcode].append(line_num)
        
        if rank is not None:
            ranks.append(rank)
            
        # Check for missing required fields
        for key in required_keys:
            if key not in data:
                missing_fields.append((line_num, key))

print("=== MICRO-LEVEL VERIFICATION REPORT ===")
print(f"Total Entries Parsed: {total_lines}")

if invalid_json_lines:
    print(f"[!] Found {len(invalid_json_lines)} lines with invalid JSON format. Lines: {invalid_json_lines}")
else:
    print("[+] All lines are perfectly valid JSON format.")

duplicates = {code: lines for code, lines in shortcodes.items() if len(lines) > 1}
if duplicates:
    print(f"[!] Found {len(duplicates)} duplicate shortcodes!")
    for code, lines in duplicates.items():
        print(f"    Shortcode {code} found on lines: {lines}")
else:
    print("[+] Zero duplicate shortcodes found. Perfect uniqueness.")

if missing_fields:
    print(f"[!] Found missing fields in some entries:")
    for line_num, key in missing_fields[:10]:
        print(f"    Line {line_num} is missing '{key}'")
    if len(missing_fields) > 10:
        print(f"    ...and {len(missing_fields) - 10} more.")
else:
    print("[+] All required fields are present in every entry.")

if ranks:
    sorted_ranks = sorted(ranks)
    duplicates_ranks = [r for r in set(ranks) if ranks.count(r) > 1]
    
    if duplicates_ranks:
        print(f"[!] Found {len(duplicates_ranks)} DUPLICATE ranks! Ranks: {duplicates_ranks}")
    else:
        print("[+] All ranks are completely unique.")
        
    print(f"[i] Rank range: {min(ranks)} to {max(ranks)}")
    
    # Check for gaps in ranks
    expected_ranks = set(range(min(ranks), max(ranks) + 1))
    actual_ranks = set(ranks)
    missing_ranks = sorted(list(expected_ranks - actual_ranks))
    if missing_ranks:
        print(f"[!] Notice: There are {len(missing_ranks)} missing rank numbers in the sequence (this might be normal if posts were rejected/deleted).")
        if len(missing_ranks) < 20:
             print(f"    Missing Ranks: {missing_ranks}")
    else:
        print("[+] Rank sequence is perfectly continuous with zero gaps.")
else:
    print("[-] No ranks found to analyze.")

