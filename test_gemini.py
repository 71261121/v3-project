import sys, json, re
sys.path.insert(0, 'E:/quote_automation_v3/core/agents')
sys.path.insert(0, 'E:/quote_automation_v3/core/utils')
from llm_client import get_client

client = get_client()
with open('E:/quote_automation_v3/prompts/quote_distancer.txt', 'r', encoding='utf-8') as f:
    sys_prompt = f.read()

original = "When I text you 'good morning,' it's not autopilot..."

res = client.call(prompt=f"ORIGINAL QUOTE:\n{original}", system=sys_prompt, model_tier="strong")
print("SUCCESS:", res["success"])
print("RAW OUTPUT:")
print(res.get("content"))
