import json
from pathlib import Path
db_path = r"E:\quote_automation_v3\data\verified\master_dataset.jsonl"
lines = Path(db_path).read_text(encoding="utf-8").strip().split("\n")
for line in lines:
    data = json.loads(line)
    if data.get("post_metadata", {}).get("rank") in [14, 174]:
        print(f"Rank {data['post_metadata']['rank']} verified_output:")
        print(json.dumps(data.get('verified_output'), indent=2))
