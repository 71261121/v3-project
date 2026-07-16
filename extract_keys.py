import json
with open(r'C:\Users\mdsal\.gemini\antigravity\brain\2713793f-8d54-4e43-a7df-c718224df63c\.system_generated\logs\transcript_full.jsonl', encoding='utf-8') as f:
    for line in f:
        data = json.loads(line)
        if data.get('type') == 'USER_INPUT':
            print(data['content'])
            break
