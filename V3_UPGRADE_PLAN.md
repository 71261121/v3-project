# V3 UPGRADE — MICRO-LEVEL EXECUTION PLAN

## Executive Summary
V2 has been upgraded with vision-based OCR (replacing native OCR). V3 needs these upgrades while remaining independent.

---

## DISCOVERY: Differences Found

### V2 Has (V3 Missing) — MUST COPY

| # | File | Lines | What It Does | Priority |
|---|------|-------|--------------|----------|
| 1 | `core/agents/vision_ocr_agent.py` | 68 | Vision-based OCR agent (replaces native OCR) | 🔴 CRITICAL |
| 2 | `core/agents/llm_client.py` | 227 | Has `image_path` param + base64 encoding | 🔴 CRITICAL |
| 3 | `run.py` (lines 38, 98-99, 211-233) | ~30 lines | Uses VisionOCRAgent, combines OCR+cleanup | 🔴 CRITICAL |
| 4 | `core/agents/llm_client_backup_vision.py` | 206 | Backup of llm_client with vision | 🟡 MEDIUM |
| 5 | `run_backup_vision2.py` | ~500 | Backup of run.py with vision integration | 🟡 MEDIUM |

### V3 Has (V2 Doesn't) — KEEP (V3-specific)

| # | File/Lines | What It Does |
|---|------------|--------------|
| 1 | `core/engine/renderer.py` (400 lines) | V3 love templates (soft_dawn, velvet_rose, etc.) |
| 2 | `run.py` lines 113, 122, 264-268 | `label_text` param for renderer |
| 3 | `run.py` line 405 | `master_dataset_v3.jsonl` (renamed) |
| 4 | `run.py` lines 409-411 | Creates master_dataset if missing |
| 5 | `config/settings.json` | V3 templates + label_text + input path |

### Both Have (Identical) — NO ACTION

| File | Lines | Status |
|------|-------|--------|
| `caption_agent.py` | 98 | ✅ Identical |
| `cleanup_agent.py` | 93 | ✅ Identical |
| `distancer_agent.py` | 132 | ✅ Identical |
| `evaluator_agent.py` | 46 | ✅ Identical |
| `ocr_agent.py` | 129 | ✅ Identical |
| `similarity.py` | 110 | ✅ Identical |
| `caption_dedup.py` | 73 | ✅ Identical |
| `protected_words.py` | 70 | ✅ Identical |
| `checkpoint.py` | 94 | ✅ Identical |
| `job_queue.py` | 84 | ✅ Identical |
| All 4 prompts | ~1500 | ✅ Identical |

---

## EXECUTION PLAN (6 Steps)

### Step 1: Copy vision_ocr_agent.py to V3
```bash
cp E:\quote_automation_v2\core\agents\vision_ocr_agent.py E:\quote_automation_v3\core\agents\
```
**Risk:** NONE — new file, no existing file modified

### Step 2: Update V3's llm_client.py with vision support
- Add `import base64` (line 21)
- Add `image_path` parameter to `call()` method (line 71)
- Add base64 encoding logic (lines 82-100)
- Add `image_path` parameter to `call_json()` method (line 186)
- **Source:** V2 llm_client.py lines 21, 71, 82-100, 186, 191
- **Risk:** LOW — adding new optional parameter, existing calls unaffected

### Step 3: Update V3's run.py to use VisionOCRAgent
- Change import: `from vision_ocr_agent import VisionOCRAgent` (line 38)
- Change initialization: `self.vision_ocr_agent = VisionOCRAgent()` (line 98)
- Remove old OCR+cleanup initialization (lines 99-100)
- Update STAGE 2 & 3 logic (lines 211-233):
  - Use `self.vision_ocr_agent.extract()` instead of separate OCR + cleanup
  - Combine OCR + cleanup in single API call
- **Keep V3-specific:** label_text, master_dataset_v3.jsonl, checkpoint_v3.json, etc.
- **Risk:** MEDIUM — must preserve V3-specific changes while adding V2 upgrades

### Step 4: Copy llm_client_backup_vision.py to V3
```bash
cp E:\quote_automation_v2\core\agents\llm_client_backup_vision.py E:\quote_automation_v3\core\agents\
```
**Risk:** NONE — backup file, no existing file modified

### Step 5: Copy run_backup_vision2.py to V3
```bash
cp E:\quote_automation_v2\run_backup_vision2.py E:\quote_automation_v3\
```
**Risk:** NONE — backup file, no existing file modified

### Step 6: Verify V3 works with upgrades
- Run 1 post test
- Verify VisionOCRAgent works (single API call for OCR + cleanup)
- Verify all V3-specific features still work (love templates, label_text, v3 files)
- Verify V2 is untouched

---

## V2 PROTECTION CHECKLIST

Before each step, verify:
- [ ] V2 files NOT modified
- [ ] V2 directories NOT touched
- [ ] V2 data NOT altered

After each step, verify:
- [ ] V3 file exists and is correct
- [ ] V2 file unchanged (diff check)

---

## EXPECTED OUTCOME

### V3 After Upgrade
```
core/agents/
├── caption_agent.py           ✅ Identical to V2
├── cleanup_agent.py           ✅ Identical to V2
├── distancer_agent.py         ✅ Identical to V2
├── evaluator_agent.py         ✅ Identical to V2
├── llm_client.py              ✅ UPGRADED with vision support
├── llm_client_backup_vision.py ✅ COPIED from V2
├── llm_client_litellm_backup.py ✅ Identical to V2
├── ocr_agent.py               ✅ Identical to V2
└── vision_ocr_agent.py        ✅ COPIED from V2

core/engine/
├── renderer.py                ✅ V3 love templates (KEEP)
├── renderer_backup.py         ✅ Identical to V2
└── similarity.py              ✅ Identical to V2

run.py                         ✅ UPGRADED with vision + V3-specific
config/settings.json           ✅ V3 templates + label_text (KEEP)
```

### V2 After (No Changes)
```
E:\quote_automation_v2\        ✅ UNTOUCHED
```
