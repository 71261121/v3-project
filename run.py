"""
run.py — V3 Master Orchestrator (parallel processing, rate limiting, hard gates fix)

7-stage pipeline per folder:
  VALIDATING -> EXTRACTING (OCR) -> CLEANING -> DISTANCING -> CAPTIONING
  -> RENDERING -> VERIFYING (Quality Gate)

Every stage is checkpointed. Interrupting mid-run and re-running resumes
from the exact stage where it stopped.

CLI flags:
  python run.py                    # Process all posts found
  python run.py --limit 10         # First 10 only (priority order)
  python run.py --tier VIRAL       # Only VIRAL posts
  python run.py --dry-run          # Show the queue without processing
  python run.py --reset            # Clear processing cache and start fresh
  python run.py --parallel 3       # Process with 3 parallel workers (NEW)
  python run.py --parallel 5 --posts-per-worker 2  # Each worker handles 2 posts in sequence (faster)
"""

import os
import sys
import json
import time
import argparse
import traceback
import threading
import shutil
from datetime import datetime, timezone
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed

PROJECT_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(PROJECT_ROOT / "core" / "agents"))
sys.path.insert(0, str(PROJECT_ROOT / "core" / "engine"))
sys.path.insert(0, str(PROJECT_ROOT / "core" / "orchestration"))
sys.path.insert(0, str(PROJECT_ROOT / "core" / "utils"))

from vision_ocr_agent import VisionOCRAgent
from distancer_agent import DistancerAgent
from caption_agent import CaptionAgent
from renderer import render_post
from similarity import SimilarityEngine
from protected_words import ProtectedWordsValidator
from data_loader import DataLoader
from checkpoint import Checkpoint
from job_queue import JobQueue
from llm_client import LLMClient, get_client

# Phase 2 Intelligence Modules
from core.intelligence.quality_predictor import QualityPredictor
from core.intelligence.engagement_db import EngagementDB
from core.intelligence.template_selector import TemplateSelector


def load_json(filepath):
    filepath = Path(filepath)
    if filepath.exists():
        with open(filepath, "r", encoding="utf-8") as f:
            return json.load(f)
    return None


def save_json(data, filepath):
    filepath = Path(filepath)
    filepath.parent.mkdir(parents=True, exist_ok=True)
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False, default=_json_default)


def _json_default(obj):
    """Handle numpy types that json.dump can't serialize."""
    import numpy as np
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, (np.floating,)):
        return float(obj)
    if isinstance(obj, np.ndarray):
        return obj.tolist()
    raise TypeError(f"Object of type {type(obj).__name__} is not JSON serializable")


def load_settings():
    settings_path = PROJECT_ROOT / "config" / "settings.json"
    if not settings_path.exists():
        raise FileNotFoundError("Settings file not found. Please ensure config/settings.json exists.")
    return load_json(settings_path)


class Pipeline:
    def __init__(self, settings: dict):
        self.settings = settings
        self.input_dir = PROJECT_ROOT / settings["directories"]["input_data"]
        self.processing_dir = PROJECT_ROOT / settings["directories"]["processing"]
        self.verified_dir = PROJECT_ROOT / settings["directories"]["verified"]
        self.rejected_dir = PROJECT_ROOT / settings["directories"]["rejected"]
        self.logs_dir = PROJECT_ROOT / settings["directories"]["logs"]

        for d in (self.processing_dir, self.verified_dir, self.rejected_dir, self.logs_dir):
            d.mkdir(parents=True, exist_ok=True)

        # V3 uses checkpoint.json
        self.checkpoint = Checkpoint(str(self.logs_dir / "checkpoint.json"))
        self.data_loader = DataLoader()
        self.vision_ocr_agent = VisionOCRAgent()

        # NEW: LLMClient with rate limiting and connection pooling (singleton)
        self.llm_client = get_client()

        sim_cfg = settings["similarity"]
        sweet_spot = (sim_cfg["sweet_spot_min"], sim_cfg["sweet_spot_max"])
        self.distancer_agent = DistancerAgent(
            max_attempts=settings["pipeline"].get("max_retries", 3),
            sweet_spot=sweet_spot,
            hook_default=settings["rendering"].get("hook_text_default", "A hard truth."),
        )
        self.similarity_engine = SimilarityEngine(sweet_spot=sweet_spot)
        self.protected_validator = ProtectedWordsValidator()

        self.caption_agent = CaptionAgent(
            history_path=str(self.logs_dir / "caption_history.json"),
            dedup_threshold=settings["caption"].get("dedup_threshold", 0.75),
        )

        self.watermark = settings["rendering"]["watermark"]
        self.caption_cfg = settings["caption"]
        self.template_list = settings["rendering"].get("templates", ["noir"])
        self.template_rotation = settings["rendering"].get("rotation", "sequential")

        # V3 uses template_state.json
        self.template_state_path = self.logs_dir / "template_state.json"
        self._template_index = 0  # tracks rotation position
        if self.template_state_path.exists():
            try:
                self._template_index = json.loads(self.template_state_path.read_text()).get("index", 0)
            except Exception:
                pass

        # Thread-safe lock for master dataset writes
        self._master_dataset_lock = threading.Lock()

        self.failed_jobs = []

        # Initialize Phase 2 Intelligence
        self.engagement_db = EngagementDB()
        self.template_selector = TemplateSelector(llm_client=self.llm_client, db=self.engagement_db)
        # Note: ProtectedWordsValidator is slightly different from ProtectedWordsManager, 
        # but predictor uses Manager inside by default. We'll let it use its own or None.
        self.quality_predictor = QualityPredictor()

    def next_template(self, lock=None) -> str:
        """Sequential rotation through template list. Thread-safe when lock provided."""
        if lock:
            with lock:
                template = self.template_list[self._template_index % len(self.template_list)]
                self._template_index += 1
                try:
                    self.template_state_path.write_text(json.dumps({"index": self._template_index}))
                except Exception:
                    pass
                return template
        else:
            template = self.template_list[self._template_index % len(self.template_list)]
            self._template_index += 1
            try:
                self.template_state_path.write_text(json.dumps({"index": self._template_index}))
            except Exception:
                pass
            return template

    def build_queue(self, limit=None, tier_filter=None, resume=True):
        queue = JobQueue().build(
            self.input_dir,
            verified_dir=self.verified_dir,
            rejected_dir=self.rejected_dir,
            tier_filter=tier_filter
        )
        if resume:
            queue = [f for f in queue if not self.checkpoint.is_done(f["folder_name"])]
        if limit:
            queue = queue[:limit]
        return queue

    def run(self, limit: int = None, tier_filter: str = None, rank_filter: str = None, dry_run: bool = False, parallel: int = 1):
        # Clamp parallel to valid range (1-100)
        parallel = max(1, min(parallel, 100))

        print(f"Starting V3 pipeline on {self.input_dir}")
        queue = self.build_queue(limit=limit, tier_filter=tier_filter, resume=True)
        if rank_filter:
            queue = [f for f in queue if str(f.get("rank")) == str(rank_filter)]
        print(f"Queue size: {len(queue)} (tier_filter={tier_filter}, limit={limit}, parallel={parallel})")
        print("=" * 70)

        if dry_run:
            for item in queue:
                print(f"  [{item['priority']}] {item['tier']:>17} rank={item['rank']:<4} {item['folder_name']}")
            print("\nDry run complete. No processing performed.")
            return

        # --- PROGRESS TRACKING ---
        total_posts = len(queue)
        processed = 0
        succeeded = 0
        failed = 0
        total_time = 0.0
        stage_times = {"ocr": 0, "distance": 0, "caption": 0, "render": 0}
        start_time = time.time()

        # Thread-safe counters
        _lock = threading.Lock()
        _template_lock = threading.Lock()

        def _process_chunk(chunk):
            """Process a list of posts sequentially in one worker thread."""
            results = []
            for idx, item in chunk:
                folder_name = item["folder_name"]
                folder_path = item["folder_path"]
                try:
                    result = self.run_folder(folder_name, folder_path, template_lock=_template_lock)
                    results.append({
                        "success": True,
                        "folder": folder_name,
                        "result": result,
                    })
                except Exception as e:
                    import traceback
                    results.append({
                        "success": False,
                        "folder": folder_name,
                        "error": str(e),
                        "traceback": traceback.format_exc(),
                    })
            return results

        if parallel == 1:
            # --- SEQUENTIAL MODE (original behavior) ---
            for idx, item in enumerate(queue):
                folder_name = item["folder_name"]
                folder_path = item["folder_path"]

                # Progress indicator
                pct = ((idx + 1) / total_posts) * 100
                eta_str = ""
                if processed > 0:
                    avg_time = total_time / processed
                    remaining = (total_posts - idx) * avg_time
                    mins = int(remaining // 60)
                    secs = int(remaining % 60)
                    eta_str = f" | ETA: {mins}m {secs}s"

                print(f"\n[{idx+1}/{total_posts}] {pct:.0f}% | {folder_name}{eta_str}")
                print("-" * 70)

                try:
                    result = self.run_folder(folder_name, folder_path)
                    processed += 1
                    if result and result.get("status") == "VERIFIED":
                        succeeded += 1
                    else:
                        failed += 1

                    # Accumulate stage times
                    if result and "timing" in result:
                        t = result["timing"]
                        stage_times["ocr"] += t.get("stage_ocr_seconds", 0)
                        stage_times["distance"] += t.get("stage_llm_seconds", 0)
                        stage_times["render"] += t.get("stage_render_seconds", 0)
                        total_time += t.get("total_seconds", 0)

                    # Template info
                    template = result.get("template_used", "unknown") if result else "unknown"
                    print(f"  [VERIFIED] {folder_name} | template={template}")

                except Exception as e:
                    import traceback
                    print(f"  [{idx+1}/{total_posts}] [FAIL] {folder_name}: {e}")
                    traceback.print_exc()

                    # Move to rejected / Touch a marker
                    reject_path = self.rejected_dir / folder_name
                    reject_path.mkdir(parents=True, exist_ok=True)
                    (reject_path / "error_log.txt").write_text(f"Error: {str(e)}\n\nTraceback:\n{traceback.format_exc()}")

                    self.checkpoint.save(folder_name, "FAILED")
                    self.failed_jobs.append({"folder": folder_name, "error": str(e)})
                    processed += 1
                    failed += 1

        else:
            # --- PARALLEL MODE (ThreadPoolExecutor) ---
            posts_per_worker = getattr(self, '_posts_per_worker', 1)
            print(f"Running with {parallel} parallel workers ({posts_per_worker} post(s)/worker)")
            print("-" * 70)

            # Chunk the queue: each worker gets posts_per_worker posts
            indexed_queue = list(enumerate(queue))
            chunks = [
                indexed_queue[i:i + posts_per_worker]
                for i in range(0, len(indexed_queue), posts_per_worker)
            ]

            with ThreadPoolExecutor(max_workers=parallel) as executor:
                futures = {
                    executor.submit(_process_chunk, chunk): chunk
                    for chunk in chunks
                }

                for future in as_completed(futures):
                    chunk = futures[future]
                    try:
                        res_list = future.result()
                    except Exception as e:
                        # Whole chunk failed unexpectedly
                        import traceback
                        res_list = [
                            {"success": False, "folder": item["folder_name"],
                             "error": str(e), "traceback": traceback.format_exc()}
                            for _, item in chunk
                        ]

                    for res in res_list:
                        folder_name = res["folder"]
                        with _lock:
                            processed += 1

                            if res["success"]:
                                succeeded += 1
                                result = res["result"]

                                if result and "timing" in result:
                                    t = result["timing"]
                                    stage_times["ocr"] += t.get("stage_ocr_seconds", 0)
                                    stage_times["distance"] += t.get("stage_llm_seconds", 0)
                                    stage_times["render"] += t.get("stage_render_seconds", 0)
                                    total_time += t.get("total_seconds", 0)

                                template = result.get("template_used", "unknown") if result else "unknown"
                                pct = (processed / total_posts) * 100
                                print(f"  [{processed}/{total_posts}] {pct:.0f}% [OK] {folder_name} | template={template}")
                            else:
                                failed += 1
                                error = res.get("error", "Unknown")
                                print(f"  [{processed}/{total_posts}] [FAIL] {folder_name}: {error}")

                                reject_path = self.rejected_dir / folder_name
                                reject_path.mkdir(parents=True, exist_ok=True)
                                (reject_path / "error_log.txt").write_text(
                                    f"Error: {error}\n\nTraceback:\n{res.get('traceback', 'N/A')}"
                                )
                                self.checkpoint.save(folder_name, "FAILED")
                                self.failed_jobs.append({"folder": folder_name, "error": error})

        # --- FINAL SUMMARY ---
        elapsed = time.time() - start_time
        mins = int(elapsed // 60)
        secs = int(elapsed % 60)
        speed = processed / (elapsed / 60) if elapsed > 0 else 0

        if self.failed_jobs:
            save_json(self.failed_jobs, self.logs_dir / "failed_jobs.json")

        print("\n" + "=" * 70)
        print("V3 PIPELINE COMPLETE")
        print("=" * 70)
        print(f"  Total:     {total_posts} posts")
        print(f"  Verified:  {succeeded} [OK]")
        print(f"  Rejected:  {failed} [FAIL]")
        print(f"  Workers:   {parallel}")
        print(f"  Time:      {mins}m {secs}s")
        print(f"  Speed:     {speed:.1f} posts/min")
        ppw = getattr(self, '_posts_per_worker', 1)
        print(f"  Posts/worker: {ppw}")
        print(f"  Avg time:  {total_time/processed:.1f}s/post" if processed > 0 else "  Avg time:  N/A")
        print(f"\n  Stage breakdown:")
        print(f"    OCR:      {stage_times['ocr']:.1f}s total")
        print(f"    Distance: {stage_times['distance']:.1f}s total")
        print(f"    Render:   {stage_times['render']:.1f}s total")
        print(f"\n  Checkpoint: {self.checkpoint.get_summary()}")
        print(f"  LLM stats: {self.llm_client.stats()}")
        print("=" * 70)

        # Save stats to file
        from datetime import datetime, timezone
        stats = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "total_posts": total_posts,
            "verified": succeeded,
            "rejected": failed,
            "parallel_workers": parallel,
            "posts_per_worker": getattr(self, '_posts_per_worker', 1),
            "elapsed_seconds": round(elapsed, 1),
            "speed_per_min": round(speed, 1),
            "stage_times": stage_times,
            "llm_stats": self.llm_client.stats(),
        }
        save_json(stats, self.logs_dir / "stats_v3.json")

    def run_folder(self, folder_name: str, folder_path: Path, template_lock=None):
        proc_dir = self.processing_dir / folder_name
        proc_dir.mkdir(parents=True, exist_ok=True)
        start_time = time.time()

        # --- STAGE 1: VALIDATION ---
        self.checkpoint.save(folder_name, "VALIDATING")
        validated_cache = proc_dir / "validated_input.json"
        validated_input = load_json(validated_cache)
        if not validated_input:
            validated_input = self.data_loader.load(folder_path)
            save_json(validated_input, validated_cache)
        self.checkpoint.save(folder_name, "VALIDATING_DONE")

        # --- STAGE 2 & 3: VISION OCR & CLEANUP ---
        self.checkpoint.save(folder_name, "EXTRACTING")
        raw_ocr_cache = proc_dir / "raw_ocr.json"
        cleaned_cache = proc_dir / "cleaned_text.json"

        raw_ocr = load_json(raw_ocr_cache)
        cleaned_text = load_json(cleaned_cache)

        if not raw_ocr or not cleaned_text:
            ocr_txt_path = folder_path / "ocr.txt"
            if ocr_txt_path.exists():
                print(f"  [OCR] Found pre-supplied ocr.txt, skipping vision extraction...")
                with open(ocr_txt_path, "r", encoding="utf-8") as f:
                    pre_text = f.read().strip()
                vision_res = {"raw_ocr": pre_text, "cleaned_text": pre_text}
            else:
                if not validated_input.get("slide_paths"):
                    raise ValueError("Corrupted data: No .jpg images found in folder.")
                primary_image = validated_input["slide_paths"][0]
                vision_res = self.vision_ocr_agent.extract(primary_image)

            raw_ocr = {"extracted_text": vision_res["raw_ocr"]}
            cleaned_text = {"cleaned_text": vision_res["cleaned_text"]}

            if not vision_res["cleaned_text"].strip():
                raise ValueError("Vision Agent found no valid quote text in the image. Aborting early.")
                
            # NEW: Pre-flight Intelligence Check
            pre_flight = self.quality_predictor.will_pass(vision_res["cleaned_text"])
            if not pre_flight["pass"]:
                raise ValueError(f"Quality Predictor rejected quote: {pre_flight['reason']} (conf: {pre_flight['confidence']})")

            save_json(raw_ocr, raw_ocr_cache)
            save_json(cleaned_text, cleaned_cache)

        self.checkpoint.save(folder_name, "EXTRACTING_DONE")
        self.checkpoint.save(folder_name, "CLEANING_DONE")
        stage_ocr_seconds = round(time.time() - start_time, 1)

        # --- STAGE 4: DISTANCING ---
        llm_start = time.time()
        self.checkpoint.save(folder_name, "DISTANCING")
        distanced_cache = proc_dir / "distanced_text.json"
        distanced_text = load_json(distanced_cache)
        if not distanced_text:
            distanced_text = self.distancer_agent.distance(cleaned_text)
            save_json(distanced_text, distanced_cache)
        self.checkpoint.save(folder_name, "DISTANCING_DONE")

        # --- STAGE 5: CAPTION GEN ---
        self.checkpoint.save(folder_name, "CAPTIONING")
        caption_cache = proc_dir / "caption_data.json"
        caption_data = load_json(caption_cache)
        if not caption_data:
            caption_data = self.caption_agent.generate(validated_input, distanced_text)
            save_json(caption_data, caption_cache)
        self.checkpoint.save(folder_name, "CAPTIONING_DONE")
        stage_llm_seconds = round(time.time() - llm_start, 1)

        # --- STAGE 6: RENDERING (cached — skip if output already exists) ---
        render_start = time.time()
        self.checkpoint.save(folder_name, "RENDERING")
        render_cache = proc_dir / "render_result.json"
        render_result = load_json(render_cache)
        if not render_result:
            if not distanced_text.get("distanced_text"):
                raise ValueError("Distanced text is empty. Aborting render.")
                
            # Phase 2: Intelligent Template Selection
            if "template" in distanced_text and distanced_text["template"]:
                selected_template = distanced_text["template"]
                emotion = distanced_text.get("emotion_tag", "unknown")
            else:
                selection = self.template_selector.select(cleaned_text.get("cleaned_text", ""))
                selected_template = selection["template"]
                emotion = selection["emotion_tag"]
                # Save it back so we don't re-select on retry
                distanced_text["template"] = selected_template
                distanced_text["emotion_tag"] = emotion
                save_json(distanced_text, distanced_cache)
                
            render_result = render_post(
                validated_input, distanced_text, self.watermark, proc_dir,
                template=selected_template
            )
            save_json(render_result, render_cache)
        self.checkpoint.save(folder_name, "RENDERING_DONE")
        stage_render_seconds = round(time.time() - render_start, 1)

        # --- STAGE 7: QUALITY GATE (cached — skip if audit already exists) ---
        self.checkpoint.save(folder_name, "VERIFYING")
        audit_cache = proc_dir / "audit.json"
        audit = load_json(audit_cache)
        if not audit:
            audit = self.build_audit(
                folder_name, validated_input, raw_ocr, cleaned_text,
                distanced_text, caption_data, render_result,
                {
                    "total_seconds": round(time.time() - start_time, 1),
                    "stage_ocr_seconds": stage_ocr_seconds,
                    "stage_llm_seconds": stage_llm_seconds,
                    "stage_render_seconds": stage_render_seconds,
                },
            )
            save_json(audit, audit_cache)

        self.checkpoint.save(folder_name, "VERIFYING_DONE")

        # Move to verified/ or rejected/ based on gate outcome
        dest_dir = self.verified_dir if audit["status"] == "VERIFIED" else self.rejected_dir
        dest_path = dest_dir / folder_name
        dest_path.mkdir(parents=True, exist_ok=True)

        for src in render_result["output_paths"]:
            src_path = Path(src)
            if src_path.exists():
                dest_path.joinpath(src_path.name).write_bytes(src_path.read_bytes())

        # Save all intermediate processing JSON files to the destination folder for future reuse
        for json_file in ["validated_input.json", "raw_ocr.json", "cleaned_text.json", "distanced_text.json", "caption_data.json"]:
            src_json = proc_dir / json_file
            if src_json.exists():
                dest_path.joinpath(json_file).write_bytes(src_json.read_bytes())

        dest_path.joinpath("caption.txt").write_text(caption_data.get("full_caption", ""), encoding="utf-8")
        audit["output_path"] = str(dest_path)
        save_json(audit, dest_path / "audit.json")

        if audit["status"] == "VERIFIED":
            self._update_master_dataset(audit, validated_input, raw_ocr, cleaned_text, distanced_text, caption_data, render_result)
            # Record successful post to EngagementDB
            self.engagement_db.record_post(
                shortcode=validated_input.get("shortcode", folder_name),
                template=render_result.get("template", "unknown"),
                emotion_tag=distanced_text.get("emotion_tag", "unknown"),
                word_count=caption_data.get("word_count", 0)
            )

        self.checkpoint.save(folder_name, "DONE")
        template_info = render_result.get("template", "unknown")
        print(f"  [{audit['status']}] {folder_name} -> {dest_path} (template={template_info})")

        # Return result for progress tracking
        return {
            "status": audit["status"],
            "template_used": template_info,
            "timing": audit.get("timing", {}),
        }

    def build_audit(self, folder_name, validated_input, raw_ocr, cleaned_text,
                     distanced_text, caption_data, render_result, timing) -> dict:
        sim = distanced_text.get("similarity", {})
        pw = distanced_text.get("protected_words", {})

        checks = {
            "similarity_in_range": bool(sim.get("in_sweet_spot", False)),
            "risk_acceptable": sim.get("risk_level") in ("LOW", "MEDIUM"),
            "caption_unique": bool(caption_data.get("is_unique", False)),
            "caption_length_ok": self.caption_cfg["min_words"] <= caption_data.get("word_count", 0) <= self.caption_cfg["max_words"],
            "hashtag_count_ok": self.caption_cfg["min_hashtags"] <= caption_data.get("hashtag_count", 0) <= self.caption_cfg["max_hashtags"],
            "no_overflow": not render_result.get("overflow_detected", False),
            "protected_words_safe": bool(pw.get("passed", False)),
        }

        # V3 FIX: Hard gates (G1, G2, G3, G6) are ABSOLUTE — no dynamic_min override, no rank exceptions
        hard_gates_passed = (
            checks["similarity_in_range"]      # G1: similarity in sweet spot
            and checks["risk_acceptable"]       # G2: risk level LOW or MEDIUM
            and checks["protected_words_safe"]  # G3: protected words not violated
            and checks["caption_unique"]        # G6: caption is unique
        )

        status = "VERIFIED" if hard_gates_passed else "REJECTED"

        return {
            "version": 2,
            "rank": validated_input.get("rank"),
            "shortcode": validated_input.get("shortcode"),
            "tier": validated_input.get("tier"),
            "engagement": validated_input.get("engagement"),
            "status": status,
            "output_path": None,  # filled in by caller after move
            "stages": {
                "validation": {
                    "passed": True,
                    "slides_found": validated_input.get("slide_count", 0),
                    "info_json_valid": True,
                },
                "ocr": {
                    "overall_confidence": raw_ocr.get("overall_confidence"),
                    "flagged_low_confidence": raw_ocr.get("flagged_low_confidence"),
                    "line_breaks_detected": raw_ocr.get("line_break_count"),
                },
                "cleanup": {
                    "changes_count": cleaned_text.get("changes_count", 0),
                    "line_count_preserved": cleaned_text.get("line_count_preserved"),
                    "truncation_detected": cleaned_text.get("truncation_detected"),
                },
                "distancing": {
                    "char_similarity": sim.get("char_similarity"),
                    "word_similarity": sim.get("word_similarity"),
                    "ngram_similarity": sim.get("ngram_similarity"),
                    "combined_score": sim.get("combined_score"),
                    "risk_level": sim.get("risk_level"),
                    "in_sweet_spot": sim.get("in_sweet_spot"),
                    "protected_words_violations": len(pw.get("violations", [])),
                    "attempts_needed": distanced_text.get("attempts"),
                },
                "caption": {
                    "word_count": caption_data.get("word_count"),
                    "hashtag_count": caption_data.get("hashtag_count"),
                    "is_unique": caption_data.get("is_unique"),
                    "cta_present": caption_data.get("cta_present"),
                },
                "render": {
                    "slides_rendered": render_result.get("slides_rendered"),
                    "font_size_used": render_result.get("font_size_used"),
                    "lines_rendered": render_result.get("lines_rendered"),
                    "overflow_detected": render_result.get("overflow_detected"),
                    "template_used": render_result.get("template", "unknown"),
                },
                "quality_gate": {
                    "passed": hard_gates_passed,
                    "checks": checks,
                },
            },
            "content": {
                "original_quote_preview": cleaned_text.get("cleaned_text", "")[:80],
                "distanced_quote_preview": distanced_text.get("distanced_text", "")[:80],
            },
            "timing": timing,
        }

    def _update_master_dataset(self, audit, validated_input, raw_ocr, cleaned_text, distanced_text, caption_data, render_result):
        master_file = self.verified_dir / "master_dataset.jsonl"
        # If it doesn't exist, it will be created by the open("a") call below

        target_rank = validated_input.get("rank")
        if target_rank is None:
            return

        # Thread-safe master dataset update
        with self._master_dataset_lock:
            records = []
            if master_file.exists():
                with open(master_file, "r", encoding="utf-8") as f:
                    for line in f:
                        if line.strip():
                            records.append(json.loads(line))

            updated = False
            for rec in records:
                rec_rank = rec.get("post_metadata", {}).get("rank")
                if rec_rank == target_rank:
                    # FIX: datetime.utcnow() -> datetime.now(timezone.utc)
                    rec["post_metadata"]["timestamp"] = datetime.now(timezone.utc).isoformat()
                    if "original_input" not in rec:
                        rec["original_input"] = {}
                    rec["original_input"]["ocr_raw"] = (raw_ocr or {}).get("extracted_text", "")

                    if "processing_stage" not in rec:
                        rec["processing_stage"] = {}
                    rec["processing_stage"]["ocr_cleaned"] = (cleaned_text or {}).get("cleaned_text", "")

                    if "verified_output" not in rec:
                        rec["verified_output"] = {}
                    rec["verified_output"]["distanced_quote"] = (distanced_text or {}).get("distanced_text", "")
                    rec["verified_output"]["hook"] = (distanced_text or {}).get("hook", "")
                    rec["verified_output"]["final_caption"] = (caption_data or {}).get("full_caption", "")
                    rec["verified_output"]["final_hashtags"] = (caption_data or {}).get("hashtags", [])
                    rec["verified_output"]["template_used"] = (render_result or {}).get("template", "unknown")

                    if "quality_metrics" not in rec:
                        rec["quality_metrics"] = {}
                    rec["quality_metrics"]["similarity_score"] = (distanced_text or {}).get("similarity", {}).get("combined_score")
                    rec["quality_metrics"]["risk_level"] = (distanced_text or {}).get("similarity", {}).get("risk_level")
                    updated = True
                    break

            if not updated:
                # Fallback if rank not found for some reason (append blank first then update)
                record = {
                    "post_metadata": {
                        "rank": target_rank,
                        "shortcode": validated_input.get("shortcode"),
                        "tier": validated_input.get("tier"),
                        "timestamp": datetime.now(timezone.utc).isoformat()
                    },
                    "original_input": {
                        "ocr_raw": (raw_ocr or {}).get("extracted_text", ""),
                        "original_caption": (validated_input or {}).get("original_caption", ""),
                        "original_hashtags": (validated_input or {}).get("original_hashtags", [])
                    },
                    "processing_stage": {
                        "ocr_cleaned": (cleaned_text or {}).get("cleaned_text", "")
                    },
                    "verified_output": {
                        "distanced_quote": (distanced_text or {}).get("distanced_text", ""),
                        "hook": (distanced_text or {}).get("hook", ""),
                        "final_caption": (caption_data or {}).get("full_caption", ""),
                        "final_hashtags": (caption_data or {}).get("hashtags", []),
                        "template_used": (render_result or {}).get("template", "unknown")
                    },
                    "quality_metrics": {
                        "similarity_score": (distanced_text or {}).get("similarity", {}).get("combined_score"),
                        "risk_level": (distanced_text or {}).get("similarity", {}).get("risk_level")
                    }
                }
                records.append(record)

            # Atomic write (cross-process safe temp file)
            import threading
            import os
            temp_file = master_file.with_name(f"{master_file.name}.{os.getpid()}.{threading.get_ident()}.tmp")
            with open(temp_file, "w", encoding="utf-8") as f:
                for rec in records:
                    f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            temp_file.replace(master_file)


def parse_args():
    parser = argparse.ArgumentParser(description="Quote Automation V3 Pipeline")
    parser.add_argument("--limit", type=int, default=None, help="Process only the first N posts")
    parser.add_argument("--tier", type=str, default=None, help="Only process a specific tier (e.g. VIRAL)")
    parser.add_argument("--rank", type=str, default=None, help="Only process a specific rank folder (e.g. rank_631)")
    parser.add_argument("--dry-run", action="store_true", help="Show the queue without processing")
    parser.add_argument("--reset", action="store_true", help="Clear the processing cache and start fresh")
    parser.add_argument("--parallel", type=int, default=1, help="Number of parallel workers (default: 1)")
    parser.add_argument("--posts-per-worker", type=int, default=1, help="Posts each worker processes sequentially per job (default: 1, max: 5)")
    return parser.parse_args()


def run_pipeline(limit=None, tier=None, rank=None, dry_run=False, reset=False, parallel=1, posts_per_worker=1):
    settings = load_settings()
    pipeline = Pipeline(settings)
    pipeline._posts_per_worker = max(1, min(posts_per_worker, 5))  # clamp 1-5
    if reset:
        import shutil

        # Backup template state
        template_state_backup = None
        state_file = pipeline.logs_dir / "template_state.json"
        if state_file.exists():
            template_state_backup = state_file.read_text()

        for d in [pipeline.processing_dir, pipeline.logs_dir]:
            if d.exists():
                shutil.rmtree(d)
                d.mkdir(parents=True, exist_ok=True)

        # Restore template state
        if template_state_backup:
            state_file.write_text(template_state_backup)

        # Re-initialize checkpoint since the file was deleted
        pipeline.checkpoint = Checkpoint(str(pipeline.logs_dir / "checkpoint.json"))

    pipeline.run(limit=limit, tier_filter=tier, rank_filter=rank, dry_run=dry_run, parallel=parallel)

    if not dry_run:
        try:
            import subprocess
            subprocess.run(["python", str(Path(__file__).parent / "tools" / "ghost_backup.py")], check=False)
        except Exception as e:
            print(f"[WARNING] Ghost backup trigger failed: {e}")


if __name__ == "__main__":
    args = parse_args()
    run_pipeline(limit=args.limit, tier=args.tier, rank=args.rank, dry_run=args.dry_run, reset=args.reset, parallel=args.parallel, posts_per_worker=args.posts_per_worker)