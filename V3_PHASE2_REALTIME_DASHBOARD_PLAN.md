# V3 PHASE 2: REAL-TIME DASHBOARD & VISION OCR ENHANCEMENT
## Micro-Level Execution Plan
**Date:** 2026-07-12 | **Status:** PLANNING | **Priority:** HIGH

---

## PHASE 2A: REAL-TIME DASHBOARD (WEBSOCKET)

### Problem Statement
Current pipeline runs blind. No live visibility into:
- Which post is being processed right now
- Per-stage timing breakdown in real-time
- Worker utilization across parallel threads
- Live success/fail rate, ETA, throughput
- Error streaming as they happen

### Target Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                        run.py (Pipeline)                        │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐             │
│  │ Worker 1    │  │ Worker 2    │  │ Worker 3    │  ...        │
│  └──────┬──────┘  └──────┬──────┘  └──────┬──────┘             │
│         │                │                │                      │
│         └────────────────┼────────────────┘                      │
│                          ▼                                       │
│              ┌─────────────────────┐                             │
│              │  StatsCollector     │  (thread-safe, in-memory)  │
│              │  - event_queue      │  (maxsize=10000)           │
│              │  - worker_states    │  {worker_id: state}        │
│              │  - stage_timers     │  {post_id: {stage: time}}  │
│              └──────────┬───────────┘                             │
│                         │                                         │
│              ┌──────────▼───────────┐                             │
│              │  WebSocket Server    │  (port 8765, async)        │
│              │  - FastAPI + uvicorn  │  (separate process)        │
│              │  - /ws/dashboard      │  (JSON messages)           │
│              └──────────┬───────────┘                             │
│                         │                                         │
│              ┌──────────▼───────────┐                             │
│              │  Dashboard UI        │  (single HTML file)        │
│              │  - Live table         │  Served by FastAPI         │
│              │  - Charts (Chart.js)  │  /dashboard.html           │
│              │  - WebSocket client   │                            │
│              └──────────────────────┘                             │
└─────────────────────────────────────────────────────────────────┘
```

### File Structure (NEW)
```
E:/quote_automation_v3/
├── dashboard/
│   ├── __init__.py
│   ├── server.py              # FastAPI + WebSocket server
│   ├── collector.py           # StatsCollector (in-process, thread-safe)
│   ├── events.py              # Event definitions (dataclasses)
│   └── static/
│       └── dashboard.html     # Single-file dashboard UI
├── run.py                     # MODIFIED: emit events to collector
└── core/agents/llm_client.py  # MODIFIED: emit timing events
```

### Implementation Steps (Micro-Level)

#### Step 2A.1: Create Event System (`dashboard/events.py`)
```python
# Events emitted by pipeline → collector
@dataclass
class PipelineEvent:
    event_type: str           # "stage_start", "stage_end", "post_complete", "error", "worker_state"
    timestamp: float          # time.time()
    worker_id: int            # 0..parallel-1
    post_id: str              # folder_name
    stage: str                # "OCR", "CLEAN", "DISTANCE", "CAPTION", "RENDER", "VERIFY"
    duration_ms: int          # for stage_end
    status: str               # "running", "success", "failed", "retry"
    metadata: dict            # flexible: tokens, model, error_msg, etc.
```

#### Step 2A.2: Create StatsCollector (`dashboard/collector.py`)
```python
class StatsCollector:
    """Thread-safe in-memory event bus. Single instance per pipeline run."""
    
    def __init__(self, max_events=10000):
        self._event_queue = asyncio.Queue(maxsize=max_events)
        self._worker_states = {}      # worker_id -> WorkerState
        self._post_progress = {}      # post_id -> {stage: status, timings}
        self._lock = asyncio.Lock()
        self._aggregates = {
            "total_processed": 0,
            "verified": 0,
            "rejected": 0,
            "errors": 0,
            "stage_times": defaultdict(list),  # stage -> [durations]
            "throughput_history": deque(maxlen=100),  # posts/min over time
        }
    
    async def emit(self, event: PipelineEvent): ...
    def get_snapshot(self) -> dict: ...  # for WebSocket broadcast
    def get_worker_states(self) -> dict: ...
    def get_post_progress(self, post_id) -> dict: ...
```

#### Step 2A.3: WebSocket Server (`dashboard/server.py`)
```python
# FastAPI app with:
# - GET /dashboard.html → serves static UI
# - WebSocket /ws/dashboard → pushes snapshot every 1s
# - GET /api/stats → current snapshot (for polling fallback)
# - GET /api/history → last N events

app = FastAPI()
app.mount("/static", StaticFiles(directory="dashboard/static"), name="static")

@app.websocket("/ws/dashboard")
async def websocket_endpoint(ws: WebSocket):
    await ws.accept()
    try:
        while True:
            snapshot = collector.get_snapshot()
            await ws.send_json(snapshot)
            await asyncio.sleep(1.0)  # 1Hz updates
    except WebSocketDisconnect:
        pass
```

#### Step 2A.4: Dashboard UI (`dashboard/static/dashboard.html`)
**Single-file HTML with embedded CSS/JS (Chart.js via CDN)**

Sections:
1. **Header**: Pipeline status, speed, ETA, success rate
2. **Worker Grid**: 5 cards showing each worker's current post, stage, elapsed time
3. **Live Pipeline Table**: Last 20 posts with per-stage timing bars
4. **Charts**: 
   - Throughput over time (line chart)
   - Stage time distribution (bar chart)
   - Success/Fail pie chart
   - Template usage distribution
5. **Error Feed**: Real-time scrolling error log
6. **Controls**: Pause/Resume (future), Clear history

#### Step 2A.5: Integrate into run.py
```python
# In Pipeline.__init__():
from dashboard.collector import StatsCollector, PipelineEvent
self.stats_collector = StatsCollector()

# In _process_item() / run_folder():
# At each stage start:
await self.stats_collector.emit(PipelineEvent(
    event_type="stage_start", worker_id=worker_id, post_id=folder_name,
    stage=stage_name, timestamp=time.time()
))

# At each stage end:
await self.stats_collector.emit(PipelineEvent(
    event_type="stage_end", worker_id=worker_id, post_id=folder_name,
    stage=stage_name, duration_ms=int((time.time()-stage_start)*1000),
    status="success", metadata={"tokens": tokens, "model": model}
))

# On post complete:
await self.stats_collector.emit(PipelineEvent(
    event_type="post_complete", worker_id=worker_id, post_id=folder_name,
    status="verified" if verified else "rejected", ...
))
```

#### Step 2A.6: Launch Script
```bash
# dashboard/start_dashboard.py
import subprocess, sys, os

def start_dashboard():
    """Launch dashboard server as subprocess."""
    dashboard_dir = Path(__file__).parent
    subprocess.Popen([
        sys.executable, "-m", "uvicorn", 
        "dashboard.server:app", 
        "--host", "0.0.0.0", "--port", "8765",
        "--log-level", "warning"
    ], cwd=dashboard_dir)
```

---

## PHASE 2B: VISION OCR ENHANCEMENT

### Problem Statement
Current VisionOCRAgent:
- Single image per post (slide_01.jpg only)
- Basic prompt, no multi-image synthesis
- No handwriting support
- No confidence scoring per line
- No layout awareness (headers, watermarks, captions)

### Target Enhancements

| Feature | Current | Target |
|---------|---------|--------|
| **Multi-image** | 1 image | All slides (1-N) with synthesis |
| **Handwriting** | ❌ | ✅ Detect + transcribe |
| **Layout awareness** | ❌ | ✅ Classify regions (quote, caption, watermark, metadata) |
| **Confidence scoring** | Overall only | Per-line + per-word |
| **Error recovery** | Retry whole | Partial re-scan failed regions |
| **Structured output** | Raw text | JSON: {quote, author, metadata, confidence} |

### File Structure (MODIFY + NEW)
```
core/agents/
├── vision_ocr_agent.py      # MODIFIED: Main agent
├── vision_ocr/
│   ├── __init__.py
│   ├── prompts.py           # Specialized prompts per task
│   ├── layout_analyzer.py   # Classify image regions
│   ├── handwriting.py       # Handwriting detection + transcription
│   ├── confidence.py        # Per-line/word confidence
│   └── synthesizer.py       # Multi-image quote synthesis
```

### Implementation Steps (Micro-Level)

#### Step 2B.1: Multi-Image Support
```python
# vision_ocr_agent.py - Enhanced extract()
def extract(self, image_paths: List[str]) -> Dict:
    """Process multiple slides, synthesize best quote."""
    if len(image_paths) == 1:
        return self._extract_single(image_paths[0])
    
    # Parallel OCR on all slides
    with ThreadPoolExecutor(max_workers=3) as executor:
        results = list(executor.map(self._extract_single, image_paths))
    
    # Synthesize: pick best quote, merge metadata
    return self._synthesize_multi(results)
```

#### Step 2B.2: Layout Analyzer (`vision_ocr/layout_analyzer.py`)
```python
class LayoutAnalyzer:
    """Use vision model to classify image regions."""
    
    LAYOUT_PROMPT = """
    Analyze this Instagram carousel slide. Identify and classify each text region:
    - QUOTE: Main quote text (highest priority)
    - AUTHOR: Author name / attribution
    - CAPTION: Instagram caption text (below quote)
    - WATERMARK: Branding, username, logo
    - METADATA: Dates, hashtags in image, slide numbers
    - UI_ELEMENTS: Buttons, icons, navigation
    
    Return JSON: [{region: "x,y,w,h", type: "QUOTE|AUTHOR|...", text: "...", confidence: 0.95}]
    """
    
    def analyze(self, image_path: str) -> List[Region]:
        # Call vision model with layout prompt
        # Parse JSON response into Region objects
        pass
```

#### Step 2B.3: Handwriting Module (`vision_ocr/handwriting.py`)
```python
class HandwritingProcessor:
    """Detect and transcribe handwritten text regions."""
    
    HANDWRITING_PROMPT = """
    This image may contain HANDWRITTEN text. 
    1. Detect if any handwriting is present (yes/no)
    2. If yes, transcribe ONLY the handwritten portions
    3. Mark confidence per word (0.0-1.0)
    4. Distinguish from printed text
    
    Return: {"has_handwriting": bool, "transcription": str, "word_confidences": [{"word": "...", "conf": 0.8}]}
    """
    
    def process(self, image_path: str, regions: List[Region]) -> HandwritingResult:
        # Filter regions likely to be handwritten (low OCR confidence, cursive style)
        # Call vision model with handwriting prompt
        pass
```

#### Step 2B.4: Confidence Scoring (`vision_ocr/confidence.py`)
```python
class ConfidenceScorer:
    """Per-line and per-word confidence from vision model."""
    
    def score(self, raw_response: dict) -> ConfidenceReport:
        # Vision models return token logprobs or confidence scores
        # Aggregate to line-level and word-level
        return ConfidenceReport(
            overall=0.92,
            lines=[LineConfidence(text="...", confidence=0.95, words=[...])],
            low_confidence_regions=[...]  # Flag for review
        )
```

#### Step 2B.5: Synthesizer (`vision_ocr/synthesizer.py`)
```python
class QuoteSynthesizer:
    """Merge multi-slide OCR results into single best quote."""
    
    def synthesize(self, results: List[OCRResult]) -> OCRResult:
        # 1. Cluster by similarity (same quote across slides)
        # 2. Pick highest confidence version
        # 3. Merge metadata (author from slide 1, caption from slide 2)
        # 4. Flag discrepancies for review
        pass
```

#### Step 2B.6: Update `vision_ocr_agent.py` Integration
```python
class VisionOCRAgent:
    def __init__(self):
        self.layout_analyzer = LayoutAnalyzer()
        self.handwriting = HandwritingProcessor()
        self.confidence = ConfidenceScorer()
        self.synthesizer = QuoteSynthesizer()
        self.llm_client = LLMClient()  # existing
    
    def extract(self, image_paths: Union[str, List[str]]) -> Dict:
        # Normalize to list
        if isinstance(image_paths, str):
            image_paths = [image_paths]
        
        # Process each image through full pipeline
        per_image_results = []
        for img_path in image_paths:
            layout = self.layout_analyzer.analyze(img_path)
            hw = self.handwriting.process(img_path, layout.regions)
            ocr = self._extract_with_layout(img_path, layout, hw)
            conf = self.confidence.score(ocr.raw_response)
            per_image_results.append(OCRResult(...))
        
        # Synthesize
        final = self.synthesizer.synthesize(per_image_results)
        
        return {
            "raw_ocr": final.quote_text,
            "cleaned_text": final.quote_text,  # already cleaned by layout filter
            "confidence": final.confidence.overall,
            "metadata": {
                "author": final.author,
                "slide_count": len(image_paths),
                "handwriting_detected": any(r.handwriting for r in per_image_results),
                "low_confidence_lines": final.confidence.low_confidence_regions,
            }
        }
```

---

## INTEGRATION TESTING PLAN

### Phase 2A Test Matrix
| Test | Input | Expected |
|------|-------|----------|
| Dashboard starts | `python -m dashboard.server` | Server on :8765, UI loads |
| WebSocket connects | Browser → ws://localhost:8765/ws/dashboard | Receives snapshot every 1s |
| Events flow | run.py --limit 5 --parallel 3 | Dashboard updates live |
| Multi-worker tracking | 3 workers processing | 3 worker cards show distinct posts |
| Error display | Force an error | Error appears in feed |
| History persistence | Refresh page | Last 100 events shown |

### Phase 2B Test Matrix
| Test | Input | Expected |
|------|-------|----------|
| Multi-slide post | Folder with slide_01.jpg, slide_02.jpg | Single synthesized quote |
| Handwriting slide | Image with handwritten quote | Handwriting transcribed, flagged |
| Watermark removal | Slide with @username watermark | Watermark excluded from quote |
| Low confidence | Blurry image | low_confidence_lines populated |
| Confidence scoring | Any image | Per-line confidence in output |

---

## ROLLBACK PLAN

```bash
# Phase 2A rollback
# 1. Remove dashboard imports from run.py
# 2. Restore original run.py from backup
cp _quarantine/run_backup_phase2.py run.py

# Phase 2B rollback
cp _quarantine/vision_ocr_agent_backup.py core/agents/vision_ocr_agent.py
rm -rf core/agents/vision_ocr/
```

---

## DEPENDENCIES

### New Python Packages
```txt
fastapi>=0.104.0
uvicorn[standard]>=0.24.0
websockets>=12.0
chart.js (CDN in HTML, no pip install)
```

### System
- Port 8765 available for dashboard WebSocket
- No additional model costs (uses existing LiteLLM models)

---

## ESTIMATED EFFORT

| Component | Files | Lines | Days |
|-----------|-------|-------|------|
| Dashboard Server | 3 | ~400 | 1.0 |
| Dashboard UI | 1 | ~500 | 1.0 |
| Stats Collector | 1 | ~200 | 0.5 |
| Run.py Integration | 1 | ~100 | 0.5 |
| **Phase 2A Total** | **6** | **~1200** | **3.0** |
| Layout Analyzer | 1 | ~150 | 0.5 |
| Handwriting Module | 1 | ~150 | 0.5 |
| Confidence Scorer | 1 | ~100 | 0.3 |
| Synthesizer | 1 | ~150 | 0.5 |
| VisionOCR Integration | 1 | ~200 | 0.5 |
| **Phase 2B Total** | **5** | **~750** | **2.3** |
| **PHASE 2 GRAND TOTAL** | **11** | **~1950** | **5.3 days** |

---

## SUCCESS CRITERIA

### Phase 2A (Dashboard)
- [ ] Dashboard accessible at `http://localhost:8765/dashboard.html`
- [ ] Real-time updates at 1Hz via WebSocket
- [ ] All 5 workers tracked simultaneously
- [ ] Per-stage timing visible live
- [ ] ETA calculation accurate within 10%
- [ ] Error feed shows exceptions in real-time
- [ ] Zero impact on pipeline throughput (<1% overhead)

### Phase 2B (Vision OCR)
- [ ] Multi-slide posts (2-5 images) processed correctly
- [ ] Handwriting detection accuracy >85% on test set
- [ ] Watermark/username exclusion >95%
- [ ] Per-line confidence scores in output JSON
- [ ] Synthesis picks best quote from multi-slide
- [ ] Backward compatible: single-image posts still work
- [ ] No regression on existing 185 posts

---

## NEXT: PHASE 3 PLAN
See `V3_PHASE3_INTELLIGENCE_PLAN.md` for:
- Quality Learner Auto-Threshold Tuning
- Prompt Optimizer Production Deployment
- Caption Predictor Real FB Data Training
- Template Optimizer Auto-Switch
- Copyright Hardening