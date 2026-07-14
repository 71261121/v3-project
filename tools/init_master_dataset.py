
import os
import json
import re
from pathlib import Path

def main():
    base_dir = Path('E:/quote_automation_v3')
    input_dir = base_dir / 'data/input/rank for v3'
    verified_file = base_dir / 'data/verified/master_dataset.jsonl'
    backup_file = base_dir / 'data/verified/master_dataset_backup.jsonl'
    
    # 1. Load existing verified ranks
    existing_records = {}
    if backup_file.exists():
        with open(backup_file, 'r', encoding='utf-8') as f:
            for line in f:
                if line.strip():
                    rec = json.loads(line)
                    r = rec.get('post_metadata', {}).get('rank')
                    if r is not None:
                        existing_records[r] = rec

    # 2. Build mapping of all input folders by rank
    input_folders = {}
    for folder in os.listdir(input_dir):
        m = re.search(r'^rank_0*(\d+)_', folder)
        if m:
            r = int(m.group(1))
            input_folders[r] = input_dir / folder
            
    max_rank = max(max(existing_records.keys(), default=0), max(input_folders.keys(), default=0))
    if max_rank == 0: max_rank = 4482
    
    new_records = []
    
    for r in range(1, max_rank + 1):
        if r in existing_records:
            new_records.append(existing_records[r])
        elif r in input_folders:
            # Load info.json to build blank slot
            info_file = input_folders[r] / 'info.json'
            if info_file.exists():
                with open(info_file, 'r', encoding='utf-8') as f:
                    info = json.load(f)
            else:
                info = {}
            
            # Format the blank record
            rec = {
                'post_metadata': {
                    'rank': r,
                    'shortcode': info.get('post_id'),
                    'tier': info.get('tier', 'STANDARD'),
                    'timestamp': None
                },
                'original_input': {
                    'ocr_raw': None,
                    'original_caption': info.get('content'),
                    'original_hashtags': info.get('hashtags', [])
                },
                'processing_stage': {
                    'ocr_cleaned': None
                },
                'verified_output': {
                    'distanced_quote': None,
                    'hook': None,
                    'final_caption': None,
                    'final_hashtags': [],
                    'template_used': None
                },
                'quality_metrics': {
                    'similarity_score': None,
                    'risk_level': None
                }
            }
            new_records.append(rec)
        else:
            # Completely missing
            rec = {
                'post_metadata': {
                    'rank': r,
                    'shortcode': None,
                    'tier': None,
                    'timestamp': None
                },
                'original_input': {
                    'ocr_raw': None,
                    'original_caption': None,
                    'original_hashtags': []
                },
                'processing_stage': {
                    'ocr_cleaned': None
                },
                'verified_output': {
                    'distanced_quote': None,
                    'hook': None,
                    'final_caption': None,
                    'final_hashtags': [],
                    'template_used': None
                },
                'quality_metrics': {
                    'similarity_score': None,
                    'risk_level': None
                }
            }
            new_records.append(rec)
            
    # Write safe using temp file
    temp_file = verified_file.with_name('master_dataset.jsonl.tmp')
    with open(temp_file, 'w', encoding='utf-8') as f:
        for rec in new_records:
            f.write(json.dumps(rec, ensure_ascii=False) + '\n')
            
    temp_file.replace(verified_file)
    print(f'Successfully initialized master_dataset.jsonl with {len(new_records)} ranks!')

if __name__ == '__main__':
    main()

