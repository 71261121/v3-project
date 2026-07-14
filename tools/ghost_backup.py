
import os
import json
import shutil
from pathlib import Path

def main():
    # Paths
    project_dir = Path('E:/quote_automation_v3')
    verified_dir = project_dir / 'data' / 'verified'
    vault_dir = Path('E:/Quote_Automation_Vault')
    tracking_file = vault_dir / 'last_backup.json'
    
    # 1. Ensure vault exists
    vault_dir.mkdir(parents=True, exist_ok=True)
    
    # 2. Get last milestone
    last_milestone = 0
    if tracking_file.exists():
        try:
            with open(tracking_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
                last_milestone = data.get('last_milestone', 0)
        except Exception:
            pass
            
    # 3. Count verified folders
    if not verified_dir.exists():
        return
        
    count = sum(1 for f in os.listdir(verified_dir) if f.startswith('rank_') and (verified_dir / f).is_dir())
    
    # 4. Calculate milestone (e.g., 193 // 100 * 100 = 100)
    current_milestone = (count // 100) * 100
    
    # 5. Check if we reached a new milestone
    if current_milestone > last_milestone and current_milestone > 0:
        print(f'[GHOST BACKUP] Reached milestone {current_milestone} posts! Creating backup vault...')
        
        # 6. Compress directory
        zip_name = f'Verified_Backup_{current_milestone}'
        zip_path = vault_dir / zip_name
        
        # shutil.make_archive automatically adds .zip extension
        shutil.make_archive(str(zip_path), 'zip', str(verified_dir))
        
        # 7. Update tracking file
        with open(tracking_file, 'w', encoding='utf-8') as f:
            json.dump({'last_milestone': current_milestone}, f)
            
        print(f'[GHOST BACKUP] Backup safely secured at {zip_path}.zip')
    else:
        # No new milestone reached, run silently
        pass

if __name__ == '__main__':
    main()

