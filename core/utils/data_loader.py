"""
data_loader.py — V2 FIXED
Now correctly maps V2 info.json structure from the fb_data_warehouse.

V1 expected: tier, total_engagement, likes, caption, shortcode, top_comments
V2 actually has: content, post_id, metrics.{engagement_score, likes, comments, shares, views}
"""

import json
import os
from pathlib import Path


class DataLoader:
    def load(self, folder_path: Path) -> dict:
        folder_path = Path(folder_path)
        info_path = folder_path / "info.json"
        if not info_path.exists():
            raise FileNotFoundError(f"info.json not found in {folder_path}")

        with open(info_path, "r", encoding="utf-8") as f:
            info = json.load(f)

        # Find all slide images, sorted so slide_01, slide_02, slide_03 stay in order.
        slides = sorted(
            str(folder_path / f)
            for f in os.listdir(folder_path)
            if f.lower().endswith((".jpg", ".jpeg", ".png")) and not f.startswith(".")
        )

        # --- V2 field mapping ---
        metrics = info.get("metrics", {})
        engagement = metrics.get("engagement_score", 0)
        likes = metrics.get("likes", 0)
        comments_count = metrics.get("comments", 0)
        shares = metrics.get("shares", 0)
        views = metrics.get("views", 0)

        # Tier: compute from engagement if not present in info.json
        tier = info.get("tier", self._compute_tier(engagement))

        # Caption/content: V2 uses "content" instead of "caption"
        caption = info.get("caption") or info.get("content") or ""
        original_caption = caption

        # Shortcode: V2 uses "post_id"
        shortcode = info.get("shortcode") or info.get("post_id", "unknown")

        hashtags = info.get("hashtags", [])

        # Top comments: V2 might not have them in info.json
        top_comments_raw = info.get("top_comments", [])[:3]
        comment_texts = [c.get("text", "") for c in top_comments_raw if c.get("text", "").strip()]

        llm_context = (
            f"TIER: {tier} | ENGAGEMENT: {engagement:,} | LIKES: {likes:,}"
            + (f" | COMMENTS: {comments_count:,}" if comments_count else "")
            + (f" | SHARES: {shares:,}" if shares else "")
            + (f" | TOP COMMENTS: {' / '.join(repr(c) for c in comment_texts[:2])}" if comment_texts else "")
            + (f" | ORIGINAL HASHTAGS: {', '.join(hashtags)}" if hashtags else "")
        )

        return {
            "rank": info.get("rank"),
            "shortcode": shortcode,
            "tier": tier,
            "engagement": engagement,
            "likes": likes,
            "comments_count": comments_count,
            "shares": shares,
            "views": views,
            "type": info.get("content_type", info.get("type", "Image")),
            "slide_paths": slides,
            "slide_count": len(slides),
            "original_caption": original_caption,
            "original_hashtags": hashtags,
            "top_comments": [
                {"author": c.get("author", ""), "text": c.get("text", "")}
                for c in top_comments_raw
            ],
            "llm_context": llm_context,
        }

    @staticmethod
    def _compute_tier(engagement: int) -> str:
        """Assign tier based on engagement score."""
        if engagement >= 100000:
            return "VIRAL"
        elif engagement >= 50000:
            return "HIGH_PERFORMANCE"
        else:
            return "STANDARD"


if __name__ == "__main__":
    # Standalone smoke test
    sample = Path(r"C:\Users\mdsal\.gemini\antigravity\scratch\fb_data_warehouse\03_exports\ranking\rank_001_1121334846762321")
    if sample.exists():
        loader = DataLoader()
        result = loader.load(sample)
        print(json.dumps(result, indent=2, ensure_ascii=False))
    else:
        print(f"Sample folder not found: {sample}", file=sys.stderr)
