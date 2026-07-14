import json
with open(r"E:\quote_automation_v3\checkpoint.json", "r") as f:
    chk = json.load(f)
if "1318770620352075" in chk.get("processed", []):
    chk["processed"].remove("1318770620352075")
    print("Removed 174 from processed")
if "1275419828020488" in chk.get("processed", []):
    chk["processed"].remove("1275419828020488")
    print("Removed 14 from processed")
with open(r"E:\quote_automation_v3\checkpoint.json", "w") as f:
    json.dump(chk, f, indent=4)
