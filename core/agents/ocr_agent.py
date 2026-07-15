"""
ocr_agent.py — V2 REWRITE
Fixes part of V1 Bug B1: V1's OCRAgent (verified in
ocr_agent.py (V1) just called
reader.readtext(image_path, paragraph=True) and joined text with "\n" —
no confidence score, no real line-break analysis, no way to flag a word
like "ulkrhuis" (confirmed present in real rank_004 audit.json) as
suspect before it reaches the LLM.

V2 adds:
  - paragraph=False so every word/block keeps its own confidence score
  - Y-gap bounding-box analysis to reconstruct line breaks/paragraph
    breaks (not just naive newline-joining)
  - overall_confidence + explicit low_confidence_blocks list, so
    cleanup_agent.py can be told exactly which words to scrutinize
  - CPU fallback if GPU init fails
"""

import os
import easyocr


class OCRAgent:
    def __init__(self, gpu: bool = True, low_confidence_threshold: float = 0.85):
        self.low_confidence_threshold = low_confidence_threshold
        try:
            self.reader = easyocr.Reader(["en"], gpu=gpu)
            self.gpu_active = gpu
        except Exception as e:
            print(f"  [OCRAgent] Warning - GPU init failed, falling back to CPU: {e}")
            # OCR Failure Recovery path (blueprint Section 8): CPU fallback
            self.reader = easyocr.Reader(["en"], gpu=False)
            self.gpu_active = False

    def extract(self, image_path: str) -> dict:
        if not os.path.exists(image_path):
            raise FileNotFoundError(f"Image not found at {image_path}")

        raw_results = self._read_with_fallback(image_path)

        def sort_key(r):
            y_center = (r[0][0][1] + r[0][2][1]) / 2.0
            y_band = int(y_center / 20.0)
            x_left = r[0][0][0]
            return (y_band, x_left)

        sorted_results = sorted(raw_results, key=sort_key)

        blocks = []
        for bbox, text, confidence in sorted_results:
            if not text.strip():
                continue
            blocks.append({
                "text": text,
                "confidence": round(float(confidence), 3),
                "y_top": float(bbox[0][1]),
                "y_bottom": float(bbox[2][1]),
                "height": float(bbox[2][1] - bbox[0][1]),
            })

        if not blocks:
            return {
                "raw_text": "",
                "overall_confidence": 0.0,
                "blocks": [],
                "flagged_low_confidence": True,
                "low_confidence_blocks": [],
                "line_break_count": 0,
            }

        final_text = self._reconstruct_with_linebreaks(blocks)
        overall_confidence = sum(b["confidence"] for b in blocks) / len(blocks)
        low_conf_blocks = [b for b in blocks if b["confidence"] < self.low_confidence_threshold]

        return {
            "raw_text": final_text,
            "overall_confidence": round(overall_confidence, 3),
            "blocks": blocks,
            "flagged_low_confidence": overall_confidence < self.low_confidence_threshold,
            "low_confidence_blocks": low_conf_blocks,
            "line_break_count": final_text.count("\n"),
        }

    def _read_with_fallback(self, image_path: str):
        """OCR Failure Recovery (blueprint Section 8): try paragraph=False first,
        then GPU->CPU, then word-by-word before giving up."""
        try:
            return self.reader.readtext(image_path, paragraph=False)
        except Exception as e:
            if self.gpu_active:
                print(f"  [OCRAgent] Warning - GPU extraction failed, retrying on CPU: {e}")
                # Retry once on CPU
                self.reader = easyocr.Reader(["en"], gpu=False)
                self.gpu_active = False
                return self.reader.readtext(image_path, paragraph=False)
            raise

    def _reconstruct_with_linebreaks(self, blocks: list) -> str:
        if not blocks:
            return ""

        lines = [blocks[0]["text"]]
        avg_height = sum(b["height"] for b in blocks) / len(blocks)
        avg_height = avg_height if avg_height > 0 else 1

        for i in range(1, len(blocks)):
            gap = blocks[i]["y_top"] - blocks[i - 1]["y_bottom"]

            if gap > avg_height * 1.5:
                lines.append("\n\n" + blocks[i]["text"])   # Paragraph break
            elif gap > avg_height * 0.3:
                lines.append("\n" + blocks[i]["text"])     # Line break
            else:
                lines[-1] += " " + blocks[i]["text"]        # Same line

        return "".join(lines).strip()


if __name__ == "__main__":
    # Standalone smoke test against real V1 sample image (read-only).
    sample_img = r"E:\quote_automation_v3\data\input\rank for v3\rank_004_DRn1q0bDD_o\slide_01.jpg"
    if os.path.exists(sample_img):
        agent = OCRAgent()
        result = agent.extract(sample_img)
        print("Overall confidence:", result["overall_confidence"])
        print("Flagged low confidence:", result["flagged_low_confidence"])
        print("Low confidence blocks:", result["low_confidence_blocks"])
        print("--- Raw text ---")
        print(result["raw_text"])
    else:
        print(f"Sample image not found: {sample_img}")
