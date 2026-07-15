# Engineering Learnings & History

## Defensive Programming (Silent Failures & Null Pointers)
**Date:** July 2026
**Issue:** Silent error swallowing in exception blocks and AttributeError on .get() calls.
**Lesson:** Never use a bare except Exception: without logging the error, even if there is a valid fallback mechanism. Additionally, when extracting deep dictionary keys (dict.get('a').get('b')), always provide an empty dictionary fallback (dict.get('a') or {}).get('b') in case the agent crashed and returned None.