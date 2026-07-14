import sys
import json
import shutil
import re
import argparse
from pathlib import Path

def setup_paths():
    base_dir = Path(__file__).resolve().parent.parent
    return {
        "rejected": base_dir / "data" / "rejected",
        "retry_batch": base_dir / "data" / "input" / "retry_batch",
        "processing": base_dir / "data" / "processing",
        "verified": base_dir / "data" / "verified",
        "master": base_dir / "data" / "verified" / "master_dataset.jsonl"
    }

def trigger_retries():
    """Moves eligible rejected posts to a retry batch and primes the cache."""
    paths = setup_paths()
    rejected_dir = paths["rejected"]
    retry_dir = paths["retry_batch"]
    proc_base = paths["processing"]

    if not rejected_dir.exists():
        print("[!] No rejected directory found.")
        return

    retry_dir.mkdir(parents=True, exist_ok=True)
    count = 0

    for folder in rejected_dir.iterdir():
        if not folder.is_dir():
            continue

        cleaned_json = folder / "cleaned_text.json"
        
        # MICRO-LEVEL CHALLENGE: If a post failed before OCR/Cleanup, it cannot be safely retried via caching.
        if not cleaned_json.exists():
            print(f"[SKIP] {folder.name} (Missing cleaned_text.json)")
            continue

        # Prepare processing cache directory
        proc_folder = proc_base / folder.name
        proc_folder.mkdir(parents=True, exist_ok=True)

        # 1. Copy cache files to processing directory
        for f_name in ["validated_input.json", "raw_ocr.json", "cleaned_text.json"]:
            src = folder / f_name
            if src.exists():
                shutil.copy2(src, proc_folder / f_name)

        # 2. Move the entire folder to input/retry_batch
        dest_folder = retry_dir / folder.name
        if dest_folder.exists():
            shutil.rmtree(dest_folder)
        shutil.move(str(folder), str(dest_folder))

        # 3. Purge failed output files from both new input directory and processing cache so run.py regenerates them
        purge_files = [
            "distanced_text.json", "caption_data.json", 
            "audit.json", "image_manifest.json", "caption.txt"
        ]
        for pf in purge_files:
            pf_path = dest_folder / pf
            if pf_path.exists():
                pf_path.unlink()
            
            pf_proc_path = proc_folder / pf
            if pf_proc_path.exists():
                pf_proc_path.unlink()
                
        print(f"[MOVED] {folder.name} -> retry_batch (Cache primed)")
        count += 1

    print(f"\n[SUCCESS] Prepared {count} posts for retry.")
    print("Run `python run.py` (which processes data/input) to execute the retries.")


def sort_master_dataset():
    """Sorts the master_dataset.jsonl by rank sequentially."""
    paths = setup_paths()
    master_file = paths["master"]

    if not master_file.exists():
        print("[!] master_dataset.jsonl not found.")
        return

    records = []
    with open(master_file, "r", encoding="utf-8") as f:
        for line_num, line in enumerate(f, 1):
            if not line.strip():
                continue
            try:
                records.append(json.loads(line))
            except json.JSONDecodeError:
                print(f"[WARNING] Skipping unparseable JSON on line {line_num}")

    if not records:
        print("[!] No valid records found to sort.")
        return

    def get_rank_num(record):
        rank_val = record.get("post_metadata", {}).get("rank", "")
        if isinstance(rank_val, int):
            return rank_val
            
        rank_str = str(rank_val)
        match = re.search(r'(\d+)', rank_str)
        if match:
            return int(match.group(1))
        return 9999999  # Put unparseable ranks at the bottom

    records.sort(key=get_rank_num)

    # Write safely using a temporary file
    temp_file = master_file.with_name(master_file.name + ".tmp")
    try:
        with open(temp_file, "w", encoding="utf-8") as f:
            for rec in records:
                f.write(json.dumps(rec) + "\n")
        
        # Replace original file
        temp_file.replace(master_file)
        print(f"[SUCCESS] Sorted {len(records)} records in master_dataset.jsonl sequentially.")
    except Exception as e:
        print(f"[ERROR] Failed to rewrite master dataset: {e}")
        if temp_file.exists():
            temp_file.unlink()

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Retry Manager for Quote Automation V2")
    parser.add_argument("--trigger", action="store_true", help="Move eligible rejected posts to retry_batch and prep cache")
    parser.add_argument("--sort", action="store_true", help="Sort the master_dataset.jsonl sequentially by rank")
    
    args = parser.parse_args()
    
    if args.trigger:
        trigger_retries()
    elif args.sort:
        sort_master_dataset()
    else:
        parser.print_help()
