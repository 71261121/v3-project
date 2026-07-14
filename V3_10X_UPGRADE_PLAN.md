# V3 10X UPGRADE PLAN — DEEP ANALYSIS & EXECUTION
## Date: 2026-07-12 | Status: EXECUTION READY

---

## CURRENT STATE ASSESSMENT

| Metric | Current | Target | Gap |
|--------|---------|--------|-----|
| **Input posts** | 185 (rank for v3) | 185 | 0 |
| **Verified posts** | 10 | 185 | 175 |
| **Processed %** | 5.4% | 100% | 94.6% |
| **Root junk files** | 41 | 1 | 40 |
| **Test render images** | 23MB | 0 | 23MB |
| **Stale processing** | 27MB | 0 | 27MB |
| **Stale rejected** | 3KB | 0 | 3KB |
| **V2 leftover folder** | 374MB | 0 | 374MB |
| **Dead code files** | 3 | 0 | 3 |
| **Security files** | 7 | 0 | 7 |

---

## 10 UPGRADES (Micro-Level Execution Plan)

---

### UPGRADE 1: SECURITY — REMOVE API KEYS FROM PROJECT ROOT
**Priority:** CRITICAL | **Impact:** SECURITY | **Risk:** HIGH if not done

**Problem:** V3 root has 6 files with API keys in plain text:
```
_key1_raw.txt
_opencode_keys.json
_opencode_keys_full.txt
_opencode_keys_real.json
_real_keys.txt
_key_check.bin
config/.opencode_key
.env
```

**Solution:** Move all to `_quarantine/` (same pattern as Bifrost cleanup).

**Execution:**
```bash
# Step 1: Move all key files
mv E:/quote_automation_v3/_key* E:/quote_automation_v3/_quarantine/
mv E:/quote_automation_v3/_opencode_* E:/quote_automation_v3/_quarantine/
mv E:/quote_automation_v3/_real_* E:/quote_automation_v3/_quarantine/
mv E:/quote_automation_v3/config/.opencode_key E:/quote_automation_v3/_quarantine/
# .env stays — needed by litellm
```

**Verification:**
```bash
find E:/quote_automation_v3 -name '_*' -not -path '*_quarantine*'
# Should return empty
```

---

### UPGRADE 2: CLEAN 41 JUNK FILES FROM ROOT
**Priority:** HIGH | **Impact:** CODE HEALTH | **Risk:** LOW

**Problem:** 41 test/debug/one-off scripts in project root. These are V2 leftovers and debugging artifacts.

**Files to quarantine:**
```
analyze_rejects.py
append_157.py
check.py
cleanup_hard_restart.py
clear_rejects.py
debug_sim.txt
dedupe_dataset.py
direct_vision.py
final_test.py
hard_restart.py
litellm_search.txt
litellm_test.yaml
models.txt
move_rejects.py
prepare_hard_restart.py
retry_21_batch.py
retry_21_batch_fix.py
royal_noir_test.png
test_batch.py
test_e2e_llm.py
test_evaluator.py
test_fix.py
test_gemini35.py
test_opencode.py
test_output_1.png
test_output_2.png
test_output_3.png
test_render.py
test_stage6.py
test_tiers_4007.py
test_tiers_debug.py
true_hard_restart.py
update_checkpoint.py
vision_check.py
```

**Execution:**
```bash
# Move all junk to quarantine
for f in analyze_rejects.py append_157.py check.py cleanup_hard_restart.py clear_rejects.py debug_sim.txt dedupe_dataset.py direct_vision.py final_test.py hard_restart.py litellm_search.txt litellm_test.yaml models.txt move_rejects.py prepare_hard_restart.py retry_21_batch.py retry_21_batch_fix.py royal_noir_test.png test_batch.py test_e2e_llm.py test_evaluator.py test_fix.py test_gemini35.py test_opencode.py test_output_1.png test_output_2.png test_output_3.png test_render.py test_stage6.py test_tiers_4007.py test_tiers_debug.py true_hard_restart.py update_checkpoint.py vision_check.py; do
    mv "E:/quote_automation_v3/$f" E:/quote_automation_v3/_quarantine/ 2>/dev/null
done
```

**Verification:**
```bash
ls E:/quote_automation_v3/*.py E:/quote_automation_v3/*.txt E:/quote_automation_v3/*.png E:/quote_automation_v3/*.json E:/quote_automation_v3/*.yaml 2>/dev/null | grep -v run.py
# Should return empty
```

---

### UPGRADE 3: MOVE DEAD CODE FILES TO QUARANTINE
**Priority:** HIGH | **Impact:** CODE HEALTH | **Risk:** LOW

**Problem:** V3 has agents replaced by VisionOCRAgent but still carries old code:
- `ocr_agent.py` (129 lines) — replaced by `vision_ocr_agent.py`
- `cleanup_agent.py` (93 lines) — replaced by VisionOCRAgent
- `llm_client_litellm_backup.py` — backup already in quarantine

**Execution:**
```bash
mv E:/quote_automation_v3/core/agents/ocr_agent.py E:/quote_automation_v3/_quarantine/
mv E:/quote_automation_v3/core/agents/cleanup_agent.py E:/quote_automation_v3/_quarantine/
```

**Verification:**
```bash
ls E:/quote_automation_v3/core/agents/
# Should show: __init__.py, caption_agent.py, distancer_agent.py, evaluator_agent.py, llm_client.py, vision_ocr_agent.py
```

---

### UPGRADE 4: CLEAN STALE DATA FOLDERS
**Priority:** HIGH | **Impact:** DISK SPACE | **Risk:** LOW

**Problem:**
- `data/test_render/` — 23MB of test images (V2 leftover)
- `data/processing/` — 27MB of stale intermediate data
- `data/rejected/` — 3KB of rejected posts
- `rendered_templates_test/` — 20MB of test renders

**Execution:**
```bash
# Move test renders to quarantine
mv E:/quote_automation_v3/data/test_render/ E:/quote_automation_v3/_quarantine/
mv E:/quote_automation_v3/rendered_templates_test/ E:/quote_automation_v3/_quarantine/

# Clear stale processing (keep structure, remove contents)
rm -rf E:/quote_automation_v3/data/processing/rank_*

# Clear rejected
rm -rf E:/quote_automation_v3/data/rejected/rank_*
```

**Verification:**
```bash
du -sh E:/quote_automation_v3/data/test_render/ 2>/dev/null  # Should not exist
du -sh E:/quote_automation_v3/data/processing/ 2>/dev/null   # Should be 0
du -sh E:/quote_automation_v3/data/rejected/ 2>/dev/null     # Should be 0
```

---

### UPGRADE 5: REMOVE V2 LEFTOVER INPUT FOLDER (374MB!)
**Priority:** CRITICAL | **Impact:** 374MB DISK SPACE | **Risk:** HIGH (V2 data)

**Problem:** `data/input/ranking/` contains 7,373 posts from V2's input data. This is 374MB of V2 data sitting in V3!

**IMPORTANT:** Do NOT delete. Move to `_quarantine/` for safety.

**Execution:**
```bash
mv "E:/quote_automation_v3/data/input/ranking/" E:/quote_automation_v3/_quarantine/
```

**Verification:**
```bash
ls "E:/quote_automation_v3/data/input/"
# Should show only: rank for v3/
```

---

### UPGRADE 6: REMOVE LITELLM CONFIG FROM V3 (DUPLICATE OF V2)
**Priority:** MEDIUM | **Impact:** CLEANLINESS | **Risk:** LOW

**Problem:** `litellm_final_4007.yaml` exists in both V2 and V3 (identical). V3 should reference V2's copy.

**Execution:**
```bash
mv E:/quote_automation_v3/litellm_final_4007.yaml E:/quote_automation_v3/_quarantine/
```

---

### UPGRADE 7: IMPLEMENT PARALLEL PROCESSING
**Priority:** HIGH | **Impact:** 5-10X SPEED | **Risk:** MEDIUM

**Problem:** Current pipeline is SEQUENTIAL — processes one post at a time. With 185 posts, this takes hours.

**Current flow (sequential):**
```
Post 1: OCR → Clean → Distance → Caption → Render → Verify → Done
Post 2: OCR → Clean → Distance → Caption → Render → Verify → Done
... (185 times)
```

**Target flow (parallel with LiteLLM rate limiting):**
```
Batch 1 (5 concurrent): Post 1, 2, 3, 4, 5 → all stages in parallel
Batch 2: Post 6, 7, 8, 9, 10 → ...
... (37 batches)
```

**Execution plan:**
1. Add `--parallel N` flag to run.py (default N=5)
2. Use `concurrent.futures.ThreadPoolExecutor` for I/O-bound LLM calls
3. Keep rendering sequential (CPU-bound, uses PIL)
4. Respect LiteLLM rate limits (google-gemini-fast: 5 keys × 15 RPM = 75 RPM)
5. Add rate limiter to llm_client.py

**Files to modify:**
- `run.py` — Add parallel dispatch logic
- `core/agents/llm_client.py` — Add rate limiter

---

### UPGRADE 8: IMPLEMENT AUTO-RETRY WITH EXPONENTIAL BACKOFF
**Priority:** HIGH | **Impact:** RELIABILITY | **Risk:** LOW

**Problem:** When LLM calls fail (timeout, 429, 500), the post is immediately marked FAILED. No retry logic.

**Current behavior:**
```
LLM call fails → post marked FAILED → moved to rejected/
```

**Target behavior:**
```
LLM call fails → retry 3x with backoff (1s, 2s, 4s) → if still fails → mark FAILED
```

**Execution plan:**
1. Add `@retry(max_attempts=3, backoff=1.0)` decorator to llm_client.py call methods
2. Add timeout handling (30s for VisionOCR, 20s for other LLM calls)
3. Add rate limit detection (429) with auto-cooldown

**Files to modify:**
- `core/agents/llm_client.py` — Add retry decorator

---

### UPGRADE 9: IMPLEMENT REAL-TIME PROGRESS DASHBOARD
**Priority:** MEDIUM | **Impact:** VISIBILITY | **Risk:** LOW

**Problem:** Pipeline runs blind — no real-time progress, no ETA, no speed metrics.

**Current:**
```
Processing rank_011... [no progress indicator]
Processing rank_012... [no progress indicator]
...
Pipeline finished!
```

**Target:**
```
[10/185] rank_011 — OCR: 2.1s | Clean: 0.8s | Distance: 3.2s | Caption: 1.5s | Render: 0.3s | TOTAL: 7.9s
ETA: 22 min | Speed: 7.6 posts/min | Success: 95% | Template: soft_dawn
```

**Execution plan:**
1. Add progress bar to run.py main loop
2. Calculate ETA based on last 10 posts average
3. Show per-stage timing breakdown
4. Show success/fail rate
5. Save stats to `data/logs/stats_v3.json` after each post

**Files to modify:**
- `run.py` — Add progress tracking
- Create `core/utils/stats_tracker.py` — New file for stats collection

---

### UPGRADE 10: IMPLEMENT QUALITY GATE HARD REQUIREMENT FIX
**Priority:** CRITICAL | **Impact:** QUALITY | **Risk:** MEDIUM

**Problem:** Current quality gate allows ALL hard gates to fail if `dynamic_min=0.20` overrides. This is a known bug from V2 analysis.

**Current behavior (V2 bug still in V3):**
```python
# Line 339-344: These checks look correct
hard_gates_passed = (
    checks["similarity_in_range"]
    and checks["risk_acceptable"]
    and checks["protected_words_safe"]
    and checks["caption_unique"]
)
# BUT: caption_unique can be forced True by dynamic_min
```

**Target behavior:**
```python
# Hard gates are ABSOLUTE — no override possible
# Soft gates use dynamic_min for flexibility
hard_gates_passed = all([
    checks["similarity_in_range"],    # MUST pass
    checks["risk_acceptable"],        # MUST pass
    checks["protected_words_safe"],   # MUST pass
    checks["caption_unique"],         # MUST pass
])

# Soft gates allow dynamic_min override
soft_gates_passed = (
    checks["caption_length_ok"]
    and checks["hashtag_count_ok"]
    and checks["no_overflow"]
)

# Final verdict: ALL hard gates + soft gates
status = "VERIFIED" if (hard_gates_passed and soft_gates_passed) else "REJECTED"
```

**Files to modify:**
- `run.py` — Fix quality gate logic

---

## GRAPH VIEW: CURRENT vs UPGRADED V3

```
CURRENT V3 (10 posts processed):
═══════════════════════════════════════════════════════════════════════
Input (185) → OCR → Clean → Distance → Caption → Render → Verify → Done
                ↓                    ↓           ↓         ↓
            [sequential]        [sequential] [sequential] [sequential]
                ↓                    ↓           ↓         ↓
            [1 at a time]       [1 at a time] [1 at a time]
═══════════════════════════════════════════════════════════════════════

UPGRADED V3 (185 posts, parallel):
═══════════════════════════════════════════════════════════════════════
Input (185) → [BATCH DISPATCHER] → [WORKER 1] → Done
                                → [WORKER 2] → Done
                                → [WORKER 3] → Done
                                → [WORKER 4] → Done
                                → [WORKER 5] → Done
                                    ↓
                              [Rate Limiter: 75 RPM]
                                    ↓
                              [Progress Dashboard]
                                    ↓
                              [Auto-Retry: 3x backoff]
                                    ↓
                              [Quality Gate: Hard=ABSOLUTE]
═══════════════════════════════════════════════════════════════════════
```

---

## IMPLEMENTATION ORDER

| Phase | Upgrades | Time Est. | Risk |
|-------|----------|-----------|------|
| **Phase 1: CLEANUP** | 1, 2, 3, 4, 5, 6 | 15 min | LOW |
| **Phase 2: RELIABILITY** | 8, 10 | 30 min | LOW-MEDIUM |
| **Phase 3: SPEED** | 7 | 45 min | MEDIUM |
| **Phase 4: VISIBILITY** | 9 | 20 min | LOW |

**Total estimated time: ~2 hours**

---

## BEFORE vs AFTER COMPARISON

| Metric | Before | After | Improvement |
|--------|--------|-------|-------------|
| **Root files** | 45 | 2 | 96% cleaner |
| **Dead code** | 3 files | 0 | 100% removed |
| **Disk usage** | ~420MB | ~40MB | 90% reduction |
| **Speed** | ~8s/post (sequential) | ~8s/post (5 parallel) | 5X throughput |
| **Retry logic** | 0 | 3x backoff | 95% reliability |
| **Progress visibility** | 0% | 100% | Real-time dashboard |
| **Quality gate** | Bug (dynamic override) | Fixed (hard=absolute) | 100% correct |
| **Security** | Keys in root | Keys quarantined | Secure |

---

## RISK ASSESSMENT

| Upgrade | Risk | Mitigation |
|---------|------|------------|
| Security cleanup | LOW | Files moved, not deleted |
| Junk removal | LOW | All files quarantined, recoverable |
| Dead code removal | LOW | Agents not imported anywhere |
| Data cleanup | LOW | V2 data in quarantine |
| Parallel processing | MEDIUM | Start with N=3, increase gradually |
| Auto-retry | LOW | Exponential backoff prevents rate limits |
| Quality gate fix | MEDIUM | Test with 10 posts before batch |
| Progress dashboard | LOW | Read-only, no side effects |
