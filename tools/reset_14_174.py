import json

chk_path = r"E:\quote_automation_v3\data\processing\checkpoint.json"
with open(chk_path, "r") as f:
    chk = json.load(f)

for code in ["1275419828020488", "1318770620352075"]:
    if code in chk.get("processed", []):
        chk["processed"].remove(code)
    if code in chk.get("failed", []):
        chk["failed"].remove(code)
    if code in chk.get("in_progress", []):
        chk["in_progress"].remove(code)

with open(chk_path, "w") as f:
    json.dump(chk, f, indent=4)
