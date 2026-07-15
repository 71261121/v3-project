# Engineering Learnings & History

## Defensive Programming (Silent Failures & Null Pointers)
**Date:** July 2026
**Issue:** Silent error swallowing in exception blocks and `AttributeError` on `.get()` calls.
**Lesson:** Never use a bare `except Exception:` without logging the error, even if there is a valid fallback mechanism. Additionally, when extracting deep dictionary keys (`dict.get('a').get('b')`), always provide an empty dictionary fallback `(dict.get('a') or {}).get('b')` in case the agent crashed and returned `None`.

## Dynamic OCR Bypass
**Date:** July 2026
**Issue:** Running large datasets with pre-extracted OCR text was wasting GPU resources.
**Lesson:** Implement dynamic fallback logic in `run.py`. By checking for `ocr.txt` in the input folder, the orchestrator bypasses the Vision Agent entirely and seamlessly feeds the text to the next pipeline stage. This allows mixed batches to run intelligently without any branching or CLI toggling.