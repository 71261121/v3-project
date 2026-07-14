
import os
import json
import re
from pathlib import Path

def main():
    base_dir = Path('E:/quote_automation_v3')
    verified_dir = base_dir / 'data/verified'
    master_file = verified_dir / 'master_dataset.jsonl'
    
    if not master_file.exists():
        print('[ERROR] master_dataset.jsonl not found.')
        return
        
    # Get all currently existing verified ranks
    existing_verified_ranks = set()
    for folder in os.listdir(verified_dir):
        m = re.search(r'^rank_0*(\d+)_', folder)
        if m:
            existing_verified_ranks.add(int(m.group(1)))
            
    records = []
    modifications = 0
    
    with open(master_file, 'r', encoding='utf-8') as f:
        for line in f:
            if not line.strip(): continue
            rec = json.loads(line)
            rank = rec.get('post_metadata', {}).get('rank')
            
            # Check if it has AI data
            has_ai_data = rec.get('verified_output', {}).get('distanced_quote') is not None
            
            if has_ai_data and rank not in existing_verified_ranks:
                # The folder was deleted, but data exists in JSONL! 
                # Revert to State 2 (Unverified placeholder)
                rec['processing_stage']['ocr_cleaned'] = None
                rec['verified_output']['distanced_quote'] = None
                rec['verified_output']['hook'] = None
                rec['verified_output']['final_caption'] = None
                rec['verified_output']['final_hashtags'] = []
                rec['verified_output']['template_used'] = None
                rec['quality_metrics']['similarity_score'] = None
                rec['quality_metrics']['risk_level'] = None
                modifications += 1
                print(f'[SYNC] Cleared AI data for deleted Rank {rank}')
                
            records.append(rec)
            
    if modifications > 0:
        # Atomic write
        temp_file = master_file.with_name('master_dataset.jsonl.tmp')
        with open(temp_file, 'w', encoding='utf-8') as f:
            for rec in records:
                f.write(json.dumps(rec, ensure_ascii=False) + '\n')
        temp_file.replace(master_file)
        print(f'[SUCCESS] Synced {modifications} deleted ranks.')
    else:
        print('[SUCCESS] Dataset is already perfectly synced with verified directory.')

if __name__ == '__main__':
    main()

