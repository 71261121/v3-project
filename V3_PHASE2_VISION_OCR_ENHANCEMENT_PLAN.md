# V3 PHASE 2B: VISION OCR ENHANCEMENT — MICRO-LEVEL PLAN

## Date: 2026-07-12 | Status: PLANNING

---

## CURRENT STATE ANALYSIS

### VisionOCRAgent (68 lines) — What Exists
```python
class VisionOCRAgent:
    def __init__(self, prompts_dir: Path = None):
        self.client = get_client()
        self.prompts_dir = prompts_dir or (Path(__file__).resolve().parent.parent.parent / "prompts")
        
        with open(self.prompts_dir / "ocr_cleanup.txt", "r", encoding="utf-8") as f:
            cleanup_rules = f.read()
            
        self.system_prompt = f"""You are a Precision Vision Text Extraction Engine.
...
Return ONLY valid JSON:
{{
  "raw_ocr": "exact text from image",
  "cleaned_text": "cleaned text"
}}"""

    def extract(self, image_path: str) -> dict:
        result = self.client.call_json(
            prompt="Extract the text from this image and apply the cleanup rules. Return JSON only.",
            system=self.system_prompt,
            model_tier="vision",
            temperature_key="evaluation",
            image_path=image_path
        )
        # Error handling, NO_TEXT detection
        return {"raw_ocr": raw_ocr, "cleaned_text": cleaned_text}
```

### What Works
- Single-image OCR + cleanup in one LLM call
- Uses `google-gemini-fast` (Gemini 3.1 Flash-Lite, 5 keys, 75 RPM)
- Temperature 0.0 for deterministic extraction
- Comprehensive cleanup rules (477 lines in `ocr_cleanup.txt`)

### What's Missing (Phase 2B Scope)
| Gap | Impact |
|-----|--------|
| **Single image only** | Multi-slide carousels (2-5 images) only process slide_01.jpg |
| **No layout analysis** | Can't detect quote vs watermark vs UI elements spatially |
| **No handwriting support** | Handwritten quotes fail or hallucinate |
| **No confidence scores** | Can't filter low-quality extractions |
| **No watermark/username detection** | Competitor branding leaks into quotes |
| **No multi-image synthesis** | Best quote from carousel not selected |

---

## ARCHITECTURE: ENHANCED VISION OCR PIPELINE

```
┌─────────────────────────────────────────────────────────────────┐
│                    VISION OCR ENHANCED                          │
├─────────────────────────────────────────────────────────────────┤
│                                                                 │
│  Input: folder with slide_01.jpg, slide_02.jpg, ...            │
│                                                                 │
│  ┌─────────────────┐    ┌─────────────────┐    ┌─────────────┐ │
│  │  LAYOUT ANALYZER│───▶│  PER-IMAGE OCR  │───▶│  CONFIDENCE │ │
│  │  (Gemini Vision)│    │  (Gemini Vision)│    │   SCORER    │ │
│  │  - Regions      │    │  - Raw OCR      │    │  - Per-line │ │
│  │  - Quote box    │    │  - Cleaned      │    │  - Overall  │ │
│  │  - Watermarks   │    │  - Handwriting  │    │  - Flags    │ │
│  │  - Handwriting  │    │  - Metadata     │    │             │ │
│  └─────────────────┘    └─────────────────┘    └──────┬──────┘ │
│                                                        │        │
│  ┌─────────────────┐    ┌─────────────────┐           │        │
│  │  SYNTHESIZER    │◀───│  MULTI-IMAGE    │◀──────────┘        │
│  │  - Best quote   │    │  AGGREGATOR   │                    │
│  │  - Merge lines  │    │  - Align      │                    │
│  │  - Dedupe       │    │  - Rank       │                    │
│  │  - Final clean  │    │  - Select     │                    │
│  └────────┬────────┘    └───────────────┘                    │
│           │                                                  │
│           ▼                                                  │
│  Output: {raw_ocr, cleaned_text, confidence, metadata}      │
│                                                                 │
└─────────────────────────────────────────────────────────────────┘
```

---

## COMPONENT SPECIFICATIONS

### 1. LayoutAnalyzer (`layout_analyzer.py`)

**Purpose**: Analyze image structure BEFORE OCR to guide extraction

**Input**: Single image path
**Output**: 
```json
{
  "regions": [
    {"type": "quote", "bbox": [x,y,w,h], "confidence": 0.95, "lines": 4},
    {"type": "watermark", "bbox": [x,y,w,h], "confidence": 0.98, "text": "@quotesdaily"},
    {"type": "ui_element", "bbox": [x,y,w,h], "confidence": 0.9, "text": "Like • Comment • Share"},
    {"type": "handwriting", "bbox": [x,y,w,h], "confidence": 0.7, "script": "latin"}
  ],
  "primary_quote_region": {"bbox": [...], "confidence": 0.95},
  "image_quality": {"blur": 0.1, "contrast": 0.8, "resolution": [1080, 1350]}
}
```

**Prompt Strategy**: Structured output with `response_format=json_object`
- System: "You are a document layout analyzer for Instagram quote images..."
- Detect: Quote text regions, watermarks (@usernames, page names), UI chrome, handwriting vs printed

---

### 2. Enhanced OCR Agent (`enhanced_vision_ocr_agent.py`)

**Purpose**: Per-image OCR with layout guidance and handwriting support

**New Features**:
```python
class EnhancedVisionOCRAgent:
    def __init__(self):
        self.layout_analyzer = LayoutAnalyzer()
        self.ocr_engine = OCREngine()  # Uses existing call_json
        self.handwriting_engine = HandwritingEngine()  # Specialized prompt
        self.confidence_scorer = ConfidenceScorer()
    
    def extract_single(self, image_path: str) -> dict:
        # 1. Layout analysis
        layout = self.layout_analyzer.analyze(image_path)
        
        # 2. Route to appropriate engine per region
        results = []
        for region in layout["regions"]:
            if region["type"] == "quote":
                ocr_result = self.ocr_engine.extract(image_path, region["bbox"])
            elif region["type"] == "handwriting":
                ocr_result = self.handwriting_engine.extract(image_path, region["bbox"])
            else:
                continue  # Skip watermarks/UI
            results.append({**ocr_result, "region": region})
        
        # 3. Score confidence
        scored = self.confidence_scorer.score(results, layout)
        
        return {
            "raw_ocr": scored["combined_raw"],
            "cleaned_text": scored["combined_cleaned"],
            "confidence": scored["overall_confidence"],
            "regions": scored["regions"],
            "metadata": layout
        }
```

**Handwriting Engine**: Specialized prompt with:
- Lower temperature (0.05)
- Chain-of-thought for ambiguous chars
- Context-aware (knowing it's a quote helps)
- Fallback to printed if confidence < 0.6

---

### 3. ConfidenceScorer (`confidence_scorer.py`)

**Purpose**: Quantify extraction quality for filtering

**Scoring Dimensions**:
```python
@dataclass
class ConfidenceScore:
    overall: float           # 0.0-1.0
    line_scores: List[float] # Per-line confidence
    flags: List[str]         # ["LOW_CONTRAST", "HANDWRITING_DETECTED", "PARTIAL_OCCLUSION"]
    
    # Component scores
    layout_confidence: float    # Layout analyzer agreement
    ocr_consistency: float      # Cross-region consistency
    text_coherence: float       # Linguistic validity (language model perplexity)
    completeness: float         # Quote appears complete (has start/end)
```

**Thresholds**:
- `overall >= 0.8`: Auto-accept
- `0.5 <= overall < 0.8`: Flag for review (log warning, continue)
- `overall < 0.5`: Reject post (move to rejected with OCR_QUALITY reason)

---

### 4. MultiImageAggregator (`multi_image_aggregator.py`)

**Purpose**: Select best quote from carousel slides

**Algorithm**:
```python
class MultiImageAggregator:
    def aggregate(self, image_results: List[dict]) -> dict:
        # Filter: only results with confidence > 0.5
        valid = [r for r in image_results if r["confidence"] > 0.5]
        
        if not valid:
            return {"raw_ocr": "", "cleaned_text": "", "confidence": 0.0, "source": "none"}
        
        # Score each candidate
        scored = []
        for r in valid:
            score = self._score_candidate(r)
            scored.append((score, r))
        
        # Pick best
        best = max(scored, key=lambda x: x[0])[1]
        
        # Try to merge complementary lines from other images
        merged = self._merge_complementary(best, valid)
        
        return {
            "raw_ocr": merged["raw_ocr"],
            "cleaned_text": merged["cleaned_text"],
            "confidence": best["confidence"],
            "source_images": [r["image_path"] for r in valid],
            "selected_image": best["image_path"]
        }
    
    def _score_candidate(self, result: dict) -> float:
        # Weighted: confidence * length_bonus * coherence * completeness
        return (
            result["confidence"] * 0.5 +
            min(len(result["cleaned_text"]) / 200, 1.0) * 0.2 +  # Prefer substantial quotes
            result.get("text_coherence", 0.5) * 0.2 +
            result.get("completeness", 0.5) * 0.1
        )
```

---

### 5. VisionOCR Pipeline Integration (`vision_ocr_pipeline.py`)

**New Main Entry Point** (replaces `VisionOCRAgent` in `run.py`):

```python
class VisionOCRPipeline:
    """Drop-in replacement for VisionOCRAgent with multi-image support."""
    
    def __init__(self, prompts_dir: Path = None):
        self.aggregator = MultiImageAggregator()
        self.single_extractor = EnhancedVisionOCRAgent(prompts_dir)
    
    def extract(self, folder_path: Path) -> dict:
        """Extract from all slides in a post folder."""
        slide_paths = sorted(folder_path.glob("slide_*.jpg"))
        
        if not slide_paths:
            return {"raw_ocr": "", "cleaned_text": "", "confidence": 0.0}
        
        # Process all slides in parallel (I/O bound)
        with ThreadPoolExecutor(max_workers=3) as executor:
            futures = {executor.submit(self.single_extractor.extract_single, str(p)): p for p in slide_paths}
            results = [f.result() for f in as_completed(futures)]
        
        # Aggregate
        aggregated = self.aggregator.aggregate(results)
        
        # Add metadata
        aggregated["slides_processed"] = len(slide_paths)
        aggregated["slide_results"] = [
            {"image": r.get("image_path"), "confidence": r.get("confidence", 0)}
            for r in results
        ]
        
        return aggregated
```

---

## IMPLEMENTATION ORDER

| Step | File | Description | Est. Lines | Time |
|------|------|-------------|------------|------|
| 1 | `core/agents/layout_analyzer.py` | Layout analysis with Gemini Vision | ~180 | 0.5d |
| 2 | `core/agents/handwriting_engine.py` | Specialized handwriting OCR | ~150 | 0.5d |
| 3 | `core/agents/confidence_scorer.py` | Multi-dimensional confidence | ~120 | 0.3d |
| 4 | `core/agents/multi_image_aggregator.py` | Carousel synthesis | ~160 | 0.5d |
| 5 | `core/agents/enhanced_vision_ocr_agent.py` | Orchestrator | ~200 | 0.5d |
| 6 | `core/agents/vision_ocr_pipeline.py` | Drop-in replacement | ~100 | 0.3d |
| 7 | `run.py` integration | Swap `VisionOCRAgent` → `VisionOCRPipeline` | ~20 | 0.2d |
| 8 | Tests | Unit + integration | ~200 | 0.5d |

**Total**: ~1130 lines | **3.3 days**

---

## BACKWARD COMPATIBILITY

### Drop-in Replacement
```python
# OLD (run.py line 97)
from vision_ocr_agent import VisionOCRAgent
self.vision_ocr_agent = VisionOCRAgent()

# NEW
from vision_ocr_pipeline import VisionOCRPipeline
self.vision_ocr_pipeline = VisionOCRPipeline()

# Usage stays identical:
# vision_res = self.vision_ocr_pipeline.extract(primary_image)
# raw_ocr = vision_res["raw_ocr"]
# cleaned_text = vision_res["cleaned_text"]
```

### Output Format Preserved
```python
# OLD returns:
{"raw_ocr": "...", "cleaned_text": "..."}

# NEW returns (added fields, old fields unchanged):
{
    "raw_ocr": "...",
    "cleaned_text": "...",
    "confidence": 0.92,
    "slides_processed": 3,
    "slide_results": [...],
    "metadata": {...}
}
```

---

## TEST STRATEGY

### Test Categories

| Category | Test Cases | Data Source |
|----------|------------|-------------|
| **Single Image** | Printed quote, clean background | Existing 185 posts |
| **Multi-Slide** | 2-5 slide carousels | Manual curation (20 posts) |
| **Handwriting** | Cursive, print, mixed | Manual curation (15 posts) |
| **Watermark Heavy** | @usernames, page names, logos | Manual curation (10 posts) |
| **Low Quality** | Blurry, low contrast, partial | Manual curation (10 posts) |
| **Edge Cases** | Empty image, pure text, pure image | Synthetic |

### Success Metrics

| Metric | Target | Measurement |
|--------|--------|-------------|
| **Overall Accuracy** | >95% | Manual eval on 50 posts |
| **Handwriting Detection** | >85% recall | Labeled handwriting set |
| **Watermark Exclusion** | >98% | Known watermark posts |
| **Multi-Slide Selection** | >90% picks best | Human preference test |
| **Confidence Calibration** | Brier <0.1 | Confidence vs actual correctness |
| **Speed Regression** | <10% slower | Benchmark vs old agent |

---

## ROLLBACK PLAN

```bash
# If issues arise:
cp E:/quote_automation_v3/_quarantine/vision_ocr_agent_backup.py \
   E:/quote_automation_v3/core/agents/vision_ocr_agent.py

# Update run.py import back to VisionOCRAgent
# Restart pipeline
```

---

## INTEGRATION CHECKLIST

- [ ] LayoutAnalyzer returns valid JSON for 100% test images
- [ ] HandwritingEngine doesn't crash on non-handwriting (falls back)
- [ ] ConfidenceScorer produces 0.0-1.0 scores consistently
- [ ] MultiImageAggregator handles 1-5 images correctly
- [ ] EnhancedVisionOCRAgent processes single image in <8s
- [ ] VisionOCRPipeline replaces VisionOCRAgent with zero run.py changes beyond import
- [ ] All 15 existing verified posts still pass quality gates
- [ ] New multi-slide posts (10+) process end-to-end
- [ ] Stats logging includes confidence and slides_processed

---

## NEXT: PHASE 3 INTELLIGENCE

See `V3_PHASE3_INTELLIGENCE_PLAN.md` for:
1. Quality Learner Auto-Threshold Tuning
2. Prompt Optimizer Production Deployment  
3. Caption Predictor Real FB Data Training
4. Template Optimizer Auto-Switch
5. Copyright Hardening