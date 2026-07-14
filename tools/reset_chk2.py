import json
chk_path = r"E:\quote_automation_v3\data\processing\checkpoint.json"
with open(chk_path, "r") as f:
    chk = json.load(f)

for code in ["rank_014_1275419828020488", "rank_174_1318770620352075"]:
    if code in chk:
        del chk[code]

with open(chk_path, "w") as f:
    json.dump(chk, f, indent=4)
