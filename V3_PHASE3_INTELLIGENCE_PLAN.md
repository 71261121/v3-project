# V3 PHASE 3: INTELLIGENCE — MICRO-LEVEL PLAN

## Date: 2026-07-12 | Status: PLANNING

---

## CURRENT STATE: PHASE 1 INTELLIGENCE COMPONENTS

All 5 components **initialized and recording** (verified via test runs):

| Component | File | Outcomes Recorded | Data File |
|-----------|------|-------------------|-----------|
| **QualityLearner** | `quality_learner.py` | 2 | `quality_learning.json` |
| **CaptionPredictor** | `caption_predictor.py` | 1 | `caption_performance.json` |
| **TemplateOptimizer** | `template_optimizer.py` | 1 | `template_ab_test.json` |
| **AutoRetryManager** | `auto_retry_manager.py` | Active (circuit breakers) | In-memory |
| **PromptOptimizer** | `prompt_optimizer.py` | Initialized (base prompts loaded) | `prompt_evolution.json` |

**Integration**: `V3Integrations.record_pipeline_outcome()` called after quality gate in `run.py:488-497`

---

## PHASE 3A: QUALITY LEARNER AUTO-THRESHOLD TUNING

### Goal
Automatically adjust quality gate thresholds based on historical performance to maximize verification rate while maintaining quality.

### Current Quality Gates (7 gates, all HARD in V3)
```python
# run.py:517-545
checks = {
    "similarity_in_range": bool(sim.get("in_sweet_spot", False)),      # G1
    "risk_acceptable": sim.get("risk_level") in ("LOW", "MEDIUM"),     # G2
    "caption_unique": bool(caption_data.get("is_unique", False)),      # G6
    "caption_length_ok": min_words <= word_count <= max_words,         # G4
    "hashtag_count_ok": min_tags <= hashtag_count <= max_tags,         # G5
    "no_overflow": not render_result.get("overflow_detected", False),  # G7
    "protected_words_safe": bool(pw.get("passed", False)),             # G3
}
```

### Architecture: Adaptive Threshold Manager

```python
# core/agents/adaptive_threshold_manager.py (NEW)

class AdaptiveThresholdManager:
    """
    Dynamically adjusts soft gate thresholds based on QualityLearner data.
    Hard gates (G1, G2, G3, G6) NEVER adjusted.
    """
    
    HARD_GATES = {"similarity_in_range", "risk_acceptable", 
                  "protected_words_safe", "caption_unique"}
    
    SOFT_GATES = {
        "caption_length_ok": {"min": 30, "max": 150, "current_min": 50, "current_max": 120},
        "hashtag_count_ok": {"min": 5, "max": 25, "current_min": 8, "current_max": 20},
        "no_overflow": {"current_threshold": 1.0},  # Boolean, but can relax font size
    }
    
    def __init__(self, quality_learner: QualityLearner):
        self.ql = quality_learner
        self.adjustment_interval = 50  # posts
        self.min_samples = 30
        self.target_verification_rate = 0.75  # Target 75% pass rate
        self.max_adjustment_per_cycle = 0.10  # Max 10% change per cycle
    
    def should_adjust(self) -> bool:
        """Check if enough new data since last adjustment."""
        return len(self.ql.outcomes) % self.adjustment_interval == 0
    
    def compute_optimal_thresholds(self) -> Dict[str, Any]:
        """Use QualityLearner stats to find thresholds that hit target rate."""
        if len(self.ql.outcomes) < self.min_samples:
            return self.SOFT_GATES  # Not enough data
        
        # Analyze gate failure patterns
        gate_stats = self.ql.gate_statistics
        
        adjustments = {}
        for gate_name, config in self.SOFT_GATES.items():
            if gate_name not in gate_stats:
                continue
            
            stats = gate_stats[gate_name]
            pass_rate = stats["passed"] / max(stats["passed"] + stats["failed"], 1)
            
            # If pass rate too low, relax threshold
            # If pass rate too high, tighten threshold
            current_values = stats.get("values", [])
            
            if gate_name == "caption_length_ok":
                # Analyze word count distribution of VERIFIED posts
                verified_word_counts = [
                    o.word_count for o in self.ql.outcomes 
                    if o.status == "VERIFIED"
                ]
                if verified_word_counts:
                    p10 = np.percentile(verified_word_counts, 10)
                    p90 = np.percentile(verified_word_counts, 90)
                    adjustments[gate_name] = {
                        "current_min": int(p10 * 0.9),
                        "current_max": int(p90 * 1.1)
                    }
            
            elif gate_name == "hashtag_count_ok":
                verified_hashtag_counts = [
                    o.hashtag_count for o in self.ql.outcomes 
                    if o.status == "VERIFIED"
                ]
                if verified_hashtag_counts:
                    p10 = np.percentile(verified_hashtag_counts, 10)
                    p90 = np.percentile(verified_hashtag_counts, 90)
                    adjustments[gate_name] = {
                        "current_min": int(p10 * 0.8),
                        "current_max": int(p90 * 1.2)
                    }
        
        return {**self.SOFT_GATES, **adjustments}
    
    def apply_thresholds(self, thresholds: Dict) -> None:
        """Update run.py caption_cfg with new thresholds."""
        # Persist to config file for run.py to load
        config_path = Path("config/thresholds.json")
        config_path.write_text(json.dumps(thresholds, indent=2))
    
    def run_adjustment_cycle(self):
        """Main entry point - called from run.py after every N posts."""
        if not self.should_adjust():
            return
        
        new_thresholds = self.compute_optimal_thresholds()
        self.apply_thresholds(new_thresholds)
        print(f"[ADAPTIVE THRESHOLDS] Updated: {new_thresholds}")
```

### Integration Points

1. **run.py**: Load thresholds from `config/thresholds.json` at startup
2. **run.py**: Call `adaptive_manager.run_adjustment_cycle()` after each post
3. **QualityLearner**: Already tracks gate statistics per template/tier

### Config File: `config/thresholds.json`
```json
{
  "caption": {
    "min_words": 45,
    "max_words": 132,
    "min_hashtags": 7,
    "max_hashtags": 24
  },
  "rendering": {
    "max_overflow_ratio": 1.05
  },
  "last_updated": "2026-07-12T10:00:00Z",
  "version": 1
}
```

### Safety Guards
- Hard gates **never** adjusted (enforced in code)
- Max 10% change per cycle
- Minimum 30 samples before first adjustment
- Rollback if verification rate drops >15% after adjustment
- Human approval required for changes >25% from defaults

---

## PHASE 3B: PROMPT OPTIMIZER PRODUCTION DEPLOYMENT

### Current State
- `PromptOptimizer` initialized with base prompts from `prompts/` folder
- Evolution methods implemented: `evolve()`, `promote_best()`, `record_outcome()`
- **NOT YET CONNECTED** to pipeline for live A/B testing

### Architecture: Live Prompt Evolution Loop

```
┌────────────────────────────────────────────────────────────────┐
│                    PROMPT OPTIMIZATION LOOP                    │
├────────────────────────────────────────────────────────────────┤
│                                                                │
│  run_folder()                                                 │
│       │                                                        │
│       ▼                                                        │
│  Get current prompt for agent (distancer/captioner/evaluator) │
│       │                                                        │
│       ▼                                                        │
│  LLM Call with prompt version V                               │
│       │                                                        │
│       ▼                                                        │
│  Quality Gate → VERIFIED/REJECTED                             │
│       │                                                        │
│       ▼                                                        │
│  V3Integrations.record_pipeline_outcome()                     │
│       │                                                        │
│       ├──────────────────┬──────────────────┐                 │
│       ▼                  ▼                  ▼                 │
│  QualityLearner    CaptionPredictor   PromptOptimizer        │
│  .record_outcome()   .record_outcome()  .record_outcome()    │
│       │                  │                  │                 │
│       │                  │                  ▼                 │
│       │                  │          Update prompt fitness    │
│       │                  │                  │                 │
│       │                  │                  ▼                 │
│       │                  │          Should evolve? (20 evals) │
│       │                  │                  │                 │
│       │                  │          YES  ▼  NO                │
│       │                  │          evolve()                 │
│       │                  │          New version V+1          │
│       │                  │                  │                 │
│       │                  │                  ▼                 │
│       │                  │          Promote if better        │
│       │                  │                  │                 │
│       └──────────────────┴──────────────────┘                 │
│                                                                │
└────────────────────────────────────────────────────────────────┘
```

### Implementation Steps

#### 1. Wire PromptOptimizer into V3Integrations
```python
# v3_integrations.py - add to record_pipeline_outcome()

# 4. Record to PromptOptimizer
from prompt_optimizer import PromptGenome
prompt_outcome = PromptGenome(
    agent_type="distancer",  # or "captioner", "evaluator"
    version=self.prompt_optimizer.current_version["distancer"],
    quality_score=quality_score,
    verified=(audit["status"] == "VERIFIED"),
    similarity_score=similarity_score,
    timestamp=time.time(),
)
self.prompt_optimizer.record_outcome(prompt_outcome)

# Check if should evolve (every 20 evaluations)
if self.prompt_optimizer.should_evolve("distancer"):
    new_version = self.prompt_optimizer.evolve("distancer", llm_client=self.llm_client)
    if new_version:
        print(f"[PROMPT OPTIMIZER] Evolved distancer to v{new_version}")
```

#### 2. Add LLM-Assisted Mutation
```python
# prompt_optimizer.py - enhance _llm_mutate()

def _llm_mutate(self, prompt: str, agent_type: str, strategy: str, llm_client) -> str:
    """Use LLM to intelligently mutate prompt."""
    
    mutation_prompts = {
        "add_specificity": f"""Improve this {agent_type} prompt by adding more specific instructions.
Current prompt:
{prompt}

Add specific, actionable instructions without changing the core task.
Return ONLY the improved prompt.""",
        
        "tighten_constraints": f"""Make this {agent_type} prompt stricter by tightening constraints.
Current prompt:
{prompt}

Add explicit HARD constraints. Return ONLY the improved prompt.""",
        
        "add_negative_example": f"""Add negative examples to this {agent_type} prompt showing what NOT to do.
Current prompt:
{prompt}

Add a "=== NEGATIVE EXAMPLES ===" section. Return ONLY the improved prompt.""",
    }
    
    mutation_prompt = mutation_prompts.get(strategy, mutation_prompts["add_specificity"])
    
    result = llm_client.call(
        prompt=mutation_prompt,
        system="You are a prompt engineering expert. Improve prompts precisely.",
        model_tier="strong",  # Use 70B model for prompt engineering
        temperature_key="evolution",
        json_mode=False
    )
    
    if result["success"] and result["content"]:
        return result["content"].strip()
    return prompt  # Fallback
```

#### 3. A/B Testing Framework
```python
# prompt_optimizer.py - add A/B test method

def run_ab_test(self, agent_type: str, version_a: int, version_b: int, 
                n_trials: int = 10) -> Dict:
    """Run controlled A/B test between two prompt versions."""
    
    # Get prompts
    prompt_a = self.get_prompt_by_version(agent_type, version_a)
    prompt_b = self.get_prompt_by_version(agent_type, version_b)
    
    # Run on same inputs (sample from recent posts)
    test_inputs = self._get_test_inputs(n_trials)
    
    results_a = []
    results_b = []
    
    for inp in test_inputs:
        # Run both prompts on same input
        result_a = self._test_prompt(prompt_a, inp)
        result_b = self._test_prompt(prompt_b, inp)
        results_a.append(result_a)
        results_b.append(result_b)
    
    # Statistical significance test
    from scipy import stats
    t_stat, p_value = stats.ttest_ind(
        [r["quality_score"] for r in results_a],
        [r["quality_score"] for r in results_b]
    )
    
    return {
        "version_a": version_a,
        "version_b": version_b,
        "mean_a": np.mean([r["quality_score"] for r in results_a]),
        "mean_b": np.mean([r["quality_score"] for r in results_b]),
        "p_value": p_value,
        "significant": p_value < 0.05,
        "winner": version_b if np.mean(results_b) > np.mean(results_a) else version_a
    }
```

#### 4. Production Deployment Config
```python
# config/prompt_optimizer.json
{
  "enabled": true,
  "agents": ["distancer", "captioner", "evaluator"],
  "min_evaluations_before_evolve": 20,
  "evolve_interval": 50,  # posts
  "ab_test_trials": 10,
  "significance_threshold": 0.05,
  "promotion_threshold": 0.03,  # 3% improvement required
  "max_versions_per_agent": 20,
  "mutation_strategies": [
    "add_specificity",
    "tighten_constraints", 
    "add_negative_example",
    "add_reasoning_step"
  ]
}
```

### Safety Guards
- **Never** evolve evaluator prompt without human approval (quality gate integrity)
- A/B test required before promotion
- Max 3% fitness improvement required for auto-promotion
- Rollback if verification rate drops >10% after promotion
- Version history preserved indefinitely

---

## PHASE 3C: CAPTION PREDICTOR REAL FB DATA TRAINING

### Current State
- `CaptionPredictor` initialized with feature extraction
- 1 outcome recorded (test)
- RandomForest-style predictor scaffolded but **untrained**

### Training Data Pipeline

```python
# core/agents/caption_trainer.py (NEW)

class CaptionTrainer:
    """
    Trains CaptionPredictor on real Facebook/Instagram engagement data.
    Uses anti-gravity data warehouse (7,373 posts, 5,647 photos, 1,213 reels).
    """
    
    DATA_SOURCE = Path(r"C:\Users\mdsal\.gemini\antigravity\scratch")
    
    def __init__(self, predictor: CaptionPredictor):
        self.predictor = predictor
        self.data_loader = FBDataLoader(self.DATA_SOURCE)
    
    def load_training_data(self, min_engagement: int = 100) -> List[CaptionOutcome]:
        """Load and preprocess FB data for training."""
        
        # Get posts with captions + engagement
        posts = self.data_loader.get_posts_with_captions()
        
        outcomes = []
        for post in posts:
            if post.engagement.total < min_engagement:
                continue
            
            # Extract features
            features = self._extract_features(post.caption_text)
            
            # Target: engagement rate (or viral probability)
            target = post.engagement.rate  # likes+comments+shares / views
            
            outcome = CaptionOutcome(
                shortcode=post.shortcode,
                caption_text=post.caption_text,
                hashtags=post.hashtags,
                word_count=features.word_count,
                hashtag_count=features.hashtag_count,
                has_cta=features.has_cta,
                cta_type=features.cta_type,
                sentiment_score=features.sentiment,
                emoji_count=features.emoji_count,
                question_count=features.question_count,
                engagement_tier=self._engagement_to_tier(target),
                template="unknown",  # FB posts don't have our templates
                predicted_score=0.0,  # Will be filled after training
                timestamp=post.timestamp,
            )
            outcomes.append(outcome)
        
        return outcomes
    
    def _extract_features(self, caption: str) -> CaptionFeatures:
        """Rich feature extraction for caption performance prediction."""
        return CaptionFeatures(
            word_count=len(caption.split()),
            hashtag_count=caption.count("#"),
            has_cta=any(kw in caption.lower() for kw in 
                       ["save", "share", "comment", "follow", "link in bio"]),
            cta_type=self._classify_cta(caption),
            sentiment=self._compute_sentiment(caption),
            emoji_count=len([c for c in caption if c in EMOJI_SET]),
            question_count=caption.count("?"),
            # Advanced
            readability_score=self._flesch_kincaid(caption),
            emotional_arc=self._emotional_arc(caption),
            hook_strength=self._hook_strength(caption),
            hashtag_diversity=self._hashtag_diversity(caption),
        )
    
    def train(self, outcomes: List[CaptionOutcome]) -> Dict:
        """Train the predictor on FB data."""
        # Add to predictor's training set
        for o in outcomes:
            self.predictor.add_training_sample(o)
        
        # Train model
        metrics = self.predictor.train_model()
        
        return metrics
    
    def validate_on_holdout(self, holdout_size: int = 100) -> Dict:
        """Validate on held-out FB posts."""
        # Split data
        # Compute MAE, R², correlation
        pass
```

### Feature Engineering (Micro-Level)

| Feature | Type | Extraction Method |
|---------|------|-------------------|
| **word_count** | Numeric | `len(text.split())` |
| **hashtag_count** | Numeric | `text.count('#')` |
| **has_cta** | Binary | Keyword matching |
| **cta_type** | Categorical | `save/share/comment/follow/link` |
| **sentiment** | Numeric [-1,1] | VADER / TextBlob |
| **emoji_count** | Numeric | Unicode emoji regex |
| **question_count** | Numeric | `text.count('?')` |
| **readability** | Numeric | Flesch-Kincaid grade |
| **emotional_arc** | Categorical | Start→middle→end valence |
| **hook_strength** | Numeric [0,1] | First 15 words analysis |
| **hashtag_diversity** | Numeric | Unique hashtags / total |
| **line_breaks** | Numeric | `text.count('\n')` |
| **avg_word_length** | Numeric | `np.mean([len(w) for w in words])` |
| **uppercase_ratio** | Numeric | Caps / total chars |
| **contains_number** | Binary | Any digit in text |
| **mention_count** | Numeric | `@` count |

### Model Architecture
```python
# caption_predictor.py - enhance train_model()

def train_model(self):
    """Train Gradient Boosting Regressor (better than RF for tabular)."""
    from sklearn.ensemble import GradientBoostingRegressor
    from sklearn.model_selection import cross_val_score
    
    X = self._prepare_features()  # (n_samples, n_features)
    y = self._prepare_targets()   # engagement_rate or viral_probability
    
    self.model = GradientBoostingRegressor(
        n_estimators=200,
        learning_rate=0.1,
        max_depth=5,
        subsample=0.8,
        random_state=42
    )
    
    # Cross-validation
    cv_scores = cross_val_score(self.model, X, y, cv=5, scoring='neg_mean_absolute_error')
    self.model.fit(X, y)
    
    return {
        "cv_mae": -cv_scores.mean(),
        "cv_std": cv_scores.std(),
        "feature_importance": dict(zip(self.feature_names, self.model.feature_importances_)),
        "n_samples": len(X)
    }
```

### Integration: Use Predictions in Pipeline
```python
# run.py - before caption generation, get prediction

# In CaptionAgent.generate():
def generate(self, validated_input, distanced_text):
    # Get prediction for each template option
    template_predictions = {}
    for template in self.templates:
        predicted_score = self.caption_predictor.predict(
            caption_text="",  # Will be generated
            template=template,
            tier=validated_input["tier"],
            engagement=validated_input["engagement"]
        )
        template_predictions[template] = predicted_score
    
    # Bias template selection toward higher predicted engagement
    # (TemplateOptimizer also does this - coordinate!)
```

---

## PHASE 3D: TEMPLATE OPTIMIZER AUTO-SWITCH

### Current State
- `TemplateOptimizer` records outcomes per template
- A/B test framework scaffolded
- **NOT YET** auto-switching templates based on performance

### Auto-Switch Logic

```python
# template_optimizer.py - add auto_switch()

class TemplateOptimizer:
    # ... existing code ...
    
    def should_auto_switch(self, template: str, min_samples: int = 30) -> bool:
        """Determine if template should be retired/promoted."""
        stats = self.template_stats.get(template)
        if not stats or stats.total < min_samples:
            return False
        
        # If verification rate < 40% after 30 samples, retire
        if stats.verification_rate < 0.40:
            return True
        
        # If verification rate > 85% and significantly better than average, promote
        avg_rate = np.mean([s.verification_rate for s in self.template_stats.values()])
        if stats.verification_rate > avg_rate + 0.15:
            return True
        
        return False
    
    def auto_switch(self) -> List[str]:
        """Execute switches. Returns list of actions taken."""
        actions = []
        
        for template, stats in self.template_stats.items():
            if stats.total >= 30:
                if stats.verification_rate < 0.40:
                    # Retire template
                    self.retire_template(template)
                    actions.append(f"RETIRED: {template} (rate={stats.verification_rate:.1%})")
                
                elif stats.verification_rate > 0.85:
                    # Promote to preferred
                    self.promote_template(template)
                    actions.append(f"PROMOTED: {template} (rate={stats.verification_rate:.1%})")
        
        return actions
    
    def retire_template(self, template: str):
        """Move template to retired list, reduce selection weight to 0."""
        self.retired_templates.add(template)
        self.template_weights[template] = 0.0
        self.save()
    
    def promote_template(self, template: str):
        """Increase selection weight for high-performing template."""
        self.template_weights[template] = self.template_weights.get(template, 1.0) * 1.5
        self.save()
    
    def get_selection_weights(self) -> Dict[str, float]:
        """Get weights for weighted random selection."""
        weights = {}
        for t in self.templates:
            if t in self.retired_templates:
                weights[t] = 0.0
            else:
                weights[t] = self.template_weights.get(t, 1.0)
        return weights
```

### Integration: Weighted Template Selection
```python
# run.py - modify next_template()

def next_template(self, lock=None) -> str:
    if lock:
        with lock:
            weights = self.template_optimizer.get_selection_weights()
            # Weighted random selection
            templates = list(weights.keys())
            probs = [weights[t] for t in templates]
            total = sum(probs)
            if total == 0:
                return self.template_list[0]  # Fallback
            probs = [p/total for p in probs]
            selected = np.random.choice(templates, p=probs)
            return selected
    else:
        # Sequential fallback
        return self.template_list[self._template_index % len(self.template_list)]
```

### Safety Guards
- Minimum 30 samples before any action
- Retired templates can be manually restored
- Max weight multiplier: 3x base
- Human approval for retirement of >50 sample templates
- A/B test before full retirement

---

## PHASE 3E: COPYRIGHT HARDENING

### Threat Model
| Risk | Source | Impact |
|------|--------|--------|
| **Verbatim quotes** | Distancer similarity >0.95 | DMCA takedown, legal liability |
| **Protected text** | Bible verses, lyrics, poems | Copyright infringement |
| **Author attribution** | Missing/incorrect attribution | Moral rights violation |
| **Derivative works** | Distanced quote too close to original | Not transformative enough |

### Current Protections
- `ProtectedWordsValidator` - blocks specific words/phrases
- Similarity sweet spot (0.75-0.90) - prevents too-close rewrites
- Quality gate: `protected_words_safe` (HARD gate)

### Enhanced Copyright Protection

#### 1. Expanded Protected Corpus
```python
# core/utils/protected_words.py - enhance

PROTECTED_CORPUS = {
    "bible": load_bible_verses(),           # ~31,000 verses
    "poetry": load_public_domain_poetry(),   # Project Gutenberg
    "lyrics": load_song_lyrics_index(),      # Common lyrics DB
    "quotes": load_famous_quotes_db(),       # 50,000+ famous quotes
    "trademarks": load_trademark_phrases(),  # Brand slogans
}

def check_copyright_risk(text: str, threshold: float = 0.90) -> CopyrightRisk:
    """Check if text matches protected corpus above threshold."""
    matches = []
    for category, corpus in PROTECTED_CORPUS.items():
        for protected_text in corpus:
            sim = similarity(text, protected_text)
            if sim >= threshold:
                matches.append({
                    "category": category,
                    "protected_text": protected_text[:100],
                    "similarity": sim
                })
    
    return CopyrightRisk(
        risk_level="HIGH" if matches else "LOW",
        matches=matches,
        max_similarity=max([m["similarity"] for m in matches], default=0)
    )
```

#### 2. Copyright Gate (NEW Hard Gate G8)
```python
# run.py - add to quality gate checks

checks = {
    # ... existing 7 checks ...
    "copyright_safe": copyright_risk.risk_level == "LOW",  # G8 - NEW HARD GATE
}

hard_gates_passed = all([
    checks["similarity_in_range"],
    checks["risk_acceptable"],
    checks["protected_words_safe"],
    checks["caption_unique"],
    checks["copyright_safe"],  # NEW
])
```

#### 3. Attribution Enforcement
```python
# In distancer_agent.py - ensure attribution preserved

def distance(self, cleaned_text):
    # Detect if original has attribution
    has_author = detect_author_attribution(cleaned_text)
    original_author = extract_author(cleaned_text) if has_author else None
    
    # Generate distanced version
    distanced = self._generate_distanced(cleaned_text)
    
    # Verify attribution preserved (if existed)
    if has_author and original_author:
        distanced_has_author = detect_author_attribution(distanced)
        if not distanced_has_author:
            # Re-inject attribution
            distanced = f"{distanced}\n\n— {original_author}"
    
    return distanced
```

#### 4. Transformativeness Score
```python
# New metric: how transformative is the distanced quote?

def compute_transformativeness(original: str, distanced: str) -> float:
    """
    Measures if distanced version adds new expression/meaning.
    Based on: Campbell v. Acuff-Rose (transformative use test)
    """
    # Semantic difference (not just lexical)
    semantic_sim = sentence_transformer_similarity(original, distanced)
    
    # Structural change
    struct_change = 1 - structural_similarity(original, distanced)
    
    # Length change (expansion = more transformative)
    length_ratio = len(distanced) / max(len(original), 1)
    
    # New insights/phrasing
    novelty = lexical_novelty(original, distanced)
    
    # Weighted composite
    transformativeness = (
        0.4 * (1 - semantic_sim) +      # Semantic distance
        0.3 * struct_change +            # Structural change
        0.2 * min(length_ratio - 1, 0.5) +  # Expansion bonus
        0.1 * novelty                    # Lexical novelty
    )
    
    return min(max(transformativeness, 0), 1)
```

### Integration: Copyright Report
```python
# run.py - add to audit

"copyright": {
    "risk_level": copyright_risk.risk_level,
    "max_similarity": copyright_risk.max_similarity,
    "matches": copyright_risk.matches[:5],  # Top 5
    "transformativeness_score": transformativeness,
    "attribution_preserved": attribution_preserved,
}
```

---

## IMPLEMENTATION ORDER & TIMELINE

| Phase | Component | Files | Est. Lines | Time | Dependencies |
|-------|-----------|-------|------------|------|--------------|
| **3A** | AdaptiveThresholdManager | `adaptive_threshold_manager.py`, `config/thresholds.json` | ~200 | 0.5d | QualityLearner |
| **3B** | PromptOptimizer Live | `v3_integrations.py`, `prompt_optimizer.py` (enhance) | ~300 | 1.0d | PromptOptimizer, LLMClient |
| **3C** | CaptionTrainer | `caption_trainer.py`, `caption_predictor.py` (enhance) | ~400 | 1.5d | Anti-gravity data, CaptionPredictor |
| **3D** | TemplateAutoSwitch | `template_optimizer.py` (enhance), `run.py` | ~150 | 0.5d | TemplateOptimizer |
| **3E** | CopyrightHardening | `protected_words.py`, `run.py`, `distancer_agent.py` | ~350 | 1.0d | ProtectedWordsValidator |

**TOTAL**: ~1400 lines | **4.5 days**

---

## SUCCESS CRITERIA

### Phase 3A: Adaptive Thresholds
- [ ] Thresholds auto-adjust every 50 posts
- [ ] Verification rate stabilizes at 70-80%
- [ ] No hard gate modifications ever
- [ ] Rollback triggers if rate drops >15%

### Phase 3B: Prompt Optimizer Live
- [ ] Distancer/Captioner prompts evolve every 50 posts
- [ ] A/B test runs before promotion
- [ ] Fitness improvement >3% required for promotion
- [ ] Evaluator prompt frozen (human approval only)

### Phase 3C: Caption Predictor Trained
- [ ] Trained on 1000+ FB posts (min 100 engagement)
- [ ] CV MAE < 0.15 on engagement rate prediction
- [ ] Top 10 features interpretable
- [ ] Predictions used in template selection

### Phase 3D: Template Auto-Switch
- [ ] Templates retired if <40% verification after 30 samples
- [ ] Templates promoted if >85% and >15% above average
- [ ] Weighted selection working
- [ ] Manual override available

### Phase 3E: Copyright Hardening
- [ ] Protected corpus loaded (Bible, poetry, lyrics, quotes)
- [ ] Copyright gate (G8) added as HARD gate
- [ ] Attribution preservation verified
- [ ] Transformativeness score in audit
- [ ] Zero false positives on test set

---

## ROLLBACK PLAN

```bash
# Phase 3A
cp config/thresholds.json.bak config/thresholds.json

# Phase 3B
# PromptOptimizer auto-promotion disabled via config
# git checkout prompt_evolution.json

# Phase 3C
# CaptionPredictor falls back to heuristic (no model)

# Phase 3D
# TemplateOptimizer auto_switch() returns [] (disabled)

# Phase 3E
# Copyright gate disabled via config flag
# git checkout protected_words.py
```

---

## INTEGRATION TEST PLAN

```bash
# After each phase, run:
python run.py --limit 10 --parallel 2

# Verify:
# 1. All 7 (+1) quality gates function
# 2. V3Integrations records to all 5 components
# 3. No regression in verification rate
# 4. Stats files update correctly
# 4. Checkpoint resume works

# Full Phase 3 integration test:
python run.py --limit 50 --parallel 3
# Should show: adaptive thresholds, prompt evolution, caption predictions, template weights, copyright checks
```

---

## NEXT: PHASE 4+

After Phase 3 complete:
1. **Phase 4**: Production monitoring (Grafana/Prometheus), alerting, automated rollback
2. **Phase 5**: Scale to 1000+ posts/day, multi-account, scheduling
3. **Phase 6**: Creative AI (image generation, video quotes, multi-language)