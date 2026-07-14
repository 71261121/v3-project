"""
llm_client.py — V2 (upgraded with RateLimiter, connection pooling, exponential backoff + jitter)
Talks to LiteLLM proxy (:4007) configured via settings.json. Single interface for all agent calls.

UPGRADES FROM V3:
- RateLimiter class (60 RPM, token bucket)
- Connection pooling (httpx.Client, 10 connections, 30s keepalive)
- Exponential backoff + jitter (1s→2s→4s→8s→16s + 0-10s jitter)
- 429 special handling (30s + attempt*15 + 0-10s jitter)
- Structured error classification
- Call statistics tracking
"""

import json
import time
import threading
import httpx
import base64
import random
from typing import Optional, Dict, Any, List
from pathlib import Path
from collections import deque
from datetime import datetime, timezone


class RateLimiter:
    """Token-bucket rate limiter: 60 RPM (80% of 75 RPM capacity). Thread-safe."""

    def __init__(self, rpm: int = 60):
        self.rpm = rpm
        self.interval = 60.0 / rpm  # seconds between calls
        self.timestamps: deque = deque(maxlen=100)
        self._lock = threading.Lock()

    def wait(self):
        """Block until a token is available."""
        with self._lock:
            now = time.time()
            # Remove timestamps older than 60 seconds
            while self.timestamps and now - self.timestamps[0] > 60.0:
                self.timestamps.popleft()

            if len(self.timestamps) >= self.rpm:
                # Wait until oldest timestamp expires
                oldest = self.timestamps[0]
                wait_time = 60.0 - (now - oldest) + 0.01  # small buffer
                if wait_time > 0:
                    time.sleep(wait_time)
                now = time.time()
                # Clean up again after sleep
                while self.timestamps and now - self.timestamps[0] > 60.0:
                    self.timestamps.popleft()

            self.timestamps.append(now)


class LLMClient:
    """Unified LLM client for the V2 pipeline with rate limiting, pooling, and retries."""

    def __init__(
        self,
        base_url: str = None,
        max_retries: int = 6,
        rpm: int = 60
    ):
        if base_url is None:
            try:
                settings_path = Path(__file__).resolve().parent.parent.parent / "config" / "settings.json"
                with open(settings_path, "r") as f:
                    settings = json.load(f)
                    base_url = settings["system"]["llm_proxy_url"].rstrip("/") + "/v1"
            except Exception:
                base_url = "http://localhost:4007/v1"

        self.base_url = base_url

        # Load API key for direct provider access
        self.api_key = None
        try:
            key_path = Path(__file__).resolve().parent.parent.parent / "config" / ".opencode_key"
            if key_path.exists():
                self.api_key = key_path.read_text().strip()
        except Exception:
            pass

        self.models = {
            "strong": "google-gemini-fast",
            "fast": "google-gemini-fast",
        }
        self.temperature = {"generation": 0.1, "evaluation": 0.0, "evolution": 0.3}
        self.max_tokens = 8192

        # Statistics
        self.total_tokens_used = 0
        self.total_cost_usd = 0.0
        self.call_count = 0
        self.error_count = 0
        self.rate_limit_hits = 0
        self.connection_errors = 0

        # Rate limiter and connection pool
        self.rate_limiter = RateLimiter(rpm=rpm)
        self.max_retries = max_retries
        self._client: Optional[httpx.Client] = None
        self._client_lock = threading.Lock()

    def _get_client(self) -> httpx.Client:
        """Get or create the pooled httpx client (thread-safe)."""
        with self._client_lock:
            if self._client is None or self._client.is_closed:
                self._client = httpx.Client(
                    timeout=httpx.Timeout(120.0, connect=30.0),
                    limits=httpx.Limits(max_connections=10, max_keepalive_connections=10, keepalive_expiry=30.0),
                    follow_redirects=True,
                )
            return self._client

    def close(self):
        """Close the pooled client."""
        with self._client_lock:
            if self._client and not self._client.is_closed:
                self._client.close()
                self._client = None

    def _classify_error(self, error: Exception) -> str:
        """Classify error for structured handling."""
        if isinstance(error, httpx.HTTPStatusError):
            status = error.response.status_code
            if status == 429:
                return "RATE_LIMIT"
            elif status >= 500:
                return "SERVER_ERROR"
            elif status >= 400:
                return "CLIENT_ERROR"
            return "HTTP_ERROR"
        elif isinstance(error, httpx.ConnectError):
            return "CONNECTION_ERROR"
        elif isinstance(error, httpx.TimeoutException):
            return "TIMEOUT"
        elif isinstance(error, httpx.RequestError):
            return "REQUEST_ERROR"
        return "UNKNOWN_ERROR"

    def _backoff_delay(self, attempt: int, error_type: str = None) -> float:
        """Calculate exponential backoff with jitter."""
        if error_type == "RATE_LIMIT":
            # Special handling for 429: longer base wait + progressive increase
            base_delay = 30.0 + (attempt * 15.0)
        else:
            # Standard exponential backoff: 1s, 2s, 4s, 8s, 16s
            base_delay = 1.0 * (2 ** (attempt - 1))

        # Add jitter (0-10 seconds)
        jitter = random.uniform(0, 10.0)
        return base_delay + jitter

    def call(
        self,
        prompt: str,
        system: str = "",
        model_tier: str = "strong",
        temperature_key: str = "generation",
        max_tokens: Optional[int] = None,
        json_mode: bool = False,
        image_path: Optional[str] = None,
        image_base64: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Make an LLM call with rate limiting, connection pooling, and retries.
        Returns: {"content": str, "tokens": int, "time_ms": int, "model": str, "success": bool, "attempts": int, "error": str}
        """
        model = self.models.get(model_tier, self.models["strong"])
        temp = self.temperature.get(temperature_key, 0.7)
        tokens = max_tokens or self.max_tokens

        messages = []
        if system:
            messages.append({"role": "system", "content": system})

        if image_path or image_base64:
            if image_base64:
                base64_image = image_base64
            else:
                with open(image_path, "rb") as image_file:
                    base64_image = base64.b64encode(image_file.read()).decode('utf-8')
            ext = Path(image_path).suffix.lower().strip('.') if image_path else 'jpeg'
            if ext == 'jpg':
                ext = 'jpeg'

            content_list = [
                {"type": "text", "text": prompt},
                {
                    "type": "image_url",
                    "image_url": {"url": f"data:image/{ext};base64,{base64_image}"}
                }
            ]
            messages.append({"role": "user", "content": content_list})
        else:
            messages.append({"role": "user", "content": prompt})

        body = {
            "model": model,
            "messages": messages,
            "temperature": temp,
            "max_tokens": tokens,
        }
        if json_mode:
            body["response_format"] = {"type": "json_object"}

        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"

        last_error = None
        last_error_type = None

        for attempt in range(1, self.max_retries + 1):
            # Rate limit BEFORE making the call
            self.rate_limiter.wait()

            start = time.time()
            try:
                client = self._get_client()
                resp = client.post(
                    f"{self.base_url}/chat/completions",
                    json=body,
                    headers=headers,
                )
                resp.raise_for_status()
                data = resp.json()
                msg = data["choices"][0]["message"]
                content = msg.get("content", "") or ""

                # MiMo/Nemotron reasoning models: content may be null, check reasoning fields
                if not content or not content.strip():
                    content = msg.get("reasoning_content", "") or msg.get("reasoning", "") or ""

                usage = data.get("usage", {})
                in_tok = usage.get("prompt_tokens", 0)
                out_tok = usage.get("completion_tokens", 0)
                total = in_tok + out_tok
                elapsed = int((time.time() - start) * 1000)

                self.total_tokens_used += total
                self.call_count += 1
                # Approximate cost: input ~$0.003/1K, output ~$0.015/1K
                self.total_cost_usd += (in_tok * 0.003 + out_tok * 0.015) / 1000

                print(f"  [LLMClient SUCCESS] Model: {model} | Time: {elapsed}ms | Tokens: {total} | Attempt: {attempt}")

                return {
                    "content": content,
                    "tokens": total,
                    "time_ms": elapsed,
                    "model": model,
                    "success": True,
                    "attempts": attempt,
                }

            except httpx.HTTPStatusError as e:
                last_error = f"Client error '{e.response.status_code} {e.response.reason_phrase}' for url '{e.request.url}'"
                last_error_type = self._classify_error(e)
                print(f"  [LLMClient ERROR] attempt {attempt}: {last_error}")
                self.error_count += 1
                if last_error_type == "RATE_LIMIT":
                    self.rate_limit_hits += 1

                if attempt < self.max_retries:
                    delay = self._backoff_delay(attempt, last_error_type)
                    print(f"  [RETRY] Waiting {delay:.1f}s before attempt {attempt + 1}...")
                    time.sleep(delay)
                    continue
                else:
                    break

            except httpx.ConnectError as e:
                last_error = f"Connection error: {e}"
                last_error_type = "CONNECTION_ERROR"
                print(f"  [LLMClient ERROR] attempt {attempt}: {last_error}")
                self.error_count += 1
                self.connection_errors += 1

                if attempt < self.max_retries:
                    delay = self._backoff_delay(attempt, last_error_type)
                    print(f"  [RETRY] Waiting {delay:.1f}s before attempt {attempt + 1}...")
                    time.sleep(delay)
                    continue
                else:
                    break

            except httpx.TimeoutException as e:
                last_error = f"Timeout: {e}"
                last_error_type = "TIMEOUT"
                print(f"  [LLMClient ERROR] attempt {attempt}: {last_error}")
                self.error_count += 1

                if attempt < self.max_retries:
                    delay = self._backoff_delay(attempt, last_error_type)
                    print(f"  [RETRY] Waiting {delay:.1f}s before attempt {attempt + 1}...")
                    time.sleep(delay)
                    continue
                else:
                    break

            except Exception as e:
                last_error = str(e)
                last_error_type = self._classify_error(e)
                print(f"  [LLMClient ERROR] attempt {attempt}: {last_error}")
                self.error_count += 1

                if attempt < self.max_retries:
                    delay = self._backoff_delay(attempt, last_error_type)
                    print(f"  [RETRY] Waiting {delay:.1f}s before attempt {attempt + 1}...")
                    time.sleep(delay)
                    continue
                else:
                    break

        # All retries exhausted
        return {
            "content": "",
            "tokens": 0,
            "time_ms": 0,
            "model": model,
            "success": False,
            "error": last_error,
            "error_type": last_error_type,
            "attempts": self.max_retries,
        }

    def call_json(
        self,
        prompt: str,
        system: str = "",
        model_tier: str = "strong",
        temperature_key: str = "generation",
        image_path: Optional[str] = None,
        image_base64: Optional[str] = None,
    ) -> dict:
        """Call LLM and parse JSON response, tolerant of markdown code-fence wrapping."""
        result = self.call(
            prompt, system=system, model_tier=model_tier,
            temperature_key=temperature_key, json_mode=True,
            image_path=image_path, image_base64=image_base64
        )
        if not result["success"]:
            return {"error": result.get("error", "LLM call failed")}
        try:
            return json.loads(result["content"])
        except json.JSONDecodeError:
            text = result["content"]
            if "```json" in text:
                text = text.split("```json")[1].split("```")[0]
            elif "```" in text:
                text = text.split("```")[1].split("```")[0]
            try:
                return json.loads(text.strip())
            except json.JSONDecodeError:
                return {"error": "JSON parse failed", "raw": result["content"][:500]}

    def stats(self) -> dict:
        return {
            "calls": self.call_count,
            "total_tokens": self.total_tokens_used,
            "total_cost_usd": round(self.total_cost_usd, 4),
            "errors": self.error_count,
            "rate_limit_hits": self.rate_limit_hits,
            "connection_errors": self.connection_errors,
        }


# Singleton (thread-safe double-checked locking)
_client = None
_client_lock = threading.Lock()


def get_client() -> LLMClient:
    global _client
    if _client is None:
        with _client_lock:
            if _client is None:
                _client = LLMClient()
    return _client