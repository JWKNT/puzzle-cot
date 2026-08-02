"""FILE PURPOSE: normalize heterogeneous model APIs into one traceable call.

The benchmark must compare models rather than client libraries. This module
defines one provider-neutral request boundary and adapters for fixture replay,
OpenAI Responses, Anthropic Messages, Gemini generateContent, and OpenAI-
compatible chat completions. Every adapter receives identical task text plus an
optional locally rendered image, returns untouched response text, normalizes
token counters, and retains the raw provider object for later audit.

Credentials are read only from named environment variables and never copied
into configuration manifests or traces. Network I/O uses a small standard-
library POST helper so provider behavior is visible rather than hidden behind
SDK defaults. Provider-specific parameters remain explicit config. Adding an
adapter requires documenting its image encoding, output extraction, usage
semantics, request ID, and error behavior; it must not perform scoring, repair
model JSON, or choose model/pricing defaults on the researcher's behalf.
"""

from __future__ import annotations

import asyncio
import base64
import json
import os
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from .errors import ProviderError, ValidationError
from .io import read_jsonl
from .prompts import SYSTEM_PROMPT


@dataclass(slots=True)
class Usage:
    """Provider-neutral billable token categories used by traces and pricing."""
    input_tokens: int = 0
    output_tokens: int = 0
    cached_input_tokens: int = 0
    cache_write_input_tokens: int = 0

    def as_dict(self) -> dict[str, int]:
        return asdict(self)


@dataclass(slots=True)
class ModelResult:
    """Lossless provider result: scored text, normalized usage, ID, and raw body."""
    text: str
    usage: Usage = field(default_factory=Usage)
    provider_request_id: str | None = None
    raw: dict[str, Any] = field(default_factory=dict)


# ---------------------------------------------------------------------------
# SHARED TRANSPORT AND CREDENTIAL MECHANISMS
#
# Adapters should differ only where provider protocols genuinely differ. These
# helpers keep secret lookup, HTTP error capture, response JSON decoding, and
# image base64 conversion consistent. Error bodies are bounded so an upstream
# server cannot flood terminal logs or traces with an unbounded response.
# ---------------------------------------------------------------------------


def _api_key(config: dict[str, Any], default_env: str) -> str:
    env_name = config.get("api_key_env", default_env)
    if not isinstance(env_name, str):
        raise ValidationError("api_key_env must be a string")
    value = os.getenv(env_name)
    if not value:
        raise ProviderError(f"required API key environment variable is not set: {env_name}")
    return value


def _ssl_context() -> ssl.SSLContext:
    """Default TLS verification, preferring certifi's CA bundle when present.

    macOS python.org installs do not wire the system certificate store into
    Python's ssl module, which makes every provider call fail with
    CERTIFICATE_VERIFY_FAILED. certifi (installed via the ``tls`` extra)
    provides a portable CA bundle; using it when importable keeps
    verification strict while removing an environment-specific failure mode.
    Verification is never disabled here: an eval harness sending API keys
    over unverified TLS would be its own finding, so a broken store fails
    loudly rather than silently downgrading. SSL_CERT_FILE remains honored
    by ssl.create_default_context when certifi is absent.
    """
    try:
        import certifi

        return ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        return ssl.create_default_context()


def _post_json(url: str, headers: dict[str, str], body: dict[str, Any], timeout: float) -> dict[str, Any]:
    request = urllib.request.Request(
        url,
        data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json", **headers},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout, context=_ssl_context()) as response:
            data = response.read()
    except urllib.error.HTTPError as exc:
        detail = exc.read(8192).decode("utf-8", errors="replace")
        retry_after = None
        header = exc.headers.get("Retry-After") if exc.headers else None
        if header:
            try:
                retry_after = float(header)
            except ValueError:
                retry_after = None
        raise ProviderError(
            f"HTTP {exc.code} from {url}: {detail}",
            status_code=exc.code,
            retry_after=retry_after,
        ) from exc
    except urllib.error.URLError as exc:
        raise ProviderError(f"request to {url} failed: {exc.reason}") from exc
    except (TimeoutError, OSError) as exc:
        # Socket read timeouts surface as bare TimeoutError, not URLError; an
        # uncaught one escapes the runner retry loop and aborts the entire
        # run instead of failing one case. Normalize every remaining socket-
        # level failure into ProviderError so it is retried and, at worst,
        # recorded as a per-case provider_error trace.
        raise ProviderError(f"request to {url} failed: {exc}") from exc
    try:
        value = json.loads(data)
    except json.JSONDecodeError as exc:
        raise ProviderError(f"provider returned invalid JSON: {exc}") from exc
    if not isinstance(value, dict):
        raise ProviderError("provider returned a non-object JSON response")
    return value


def _image_b64(path: str | Path) -> str:
    return base64.b64encode(Path(path).read_bytes()).decode("ascii")


class BaseClient:
    """Common async facade; blocking standard-library HTTP runs in a worker thread."""
    def __init__(self, config: dict[str, Any]):
        self.config = config
        self.model_id = str(config["id"])
        self.provider = str(config["provider"])
        self.model = str(config.get("model", self.model_id))
        self.timeout = float(config.get("timeout_seconds", 900))
        self.parameters = dict(config.get("parameters", {}))

    async def generate(self, prompt: str, *, image_path: Path | None, context: dict[str, Any]) -> ModelResult:
        return await asyncio.to_thread(self._generate, prompt, image_path=image_path, context=context)

    def _generate(self, prompt: str, *, image_path: Path | None, context: dict[str, Any]) -> ModelResult:
        raise NotImplementedError


# ---------------------------------------------------------------------------
# PROVIDER ADAPTERS
#
# Fixture replay is a first-class provider because it makes CI deterministic and
# lets scoring changes be tested without cost. Live adapters preserve equivalent
# semantics across different message/content envelopes. None of them interpret
# the response as an LPB artifact; runner.py records it first, then responses.py
# performs the shared parse and validation step.
# ---------------------------------------------------------------------------


class FixtureClient(BaseClient):
    def __init__(self, config: dict[str, Any]):
        super().__init__(config)
        responses_path = Path(config["responses"])
        self.rows = read_jsonl(responses_path)

    def _generate(self, prompt: str, *, image_path: Path | None, context: dict[str, Any]) -> ModelResult:
        for row in self.rows:
            if (
                row.get("item_id") == context["item_id"]
                and int(row.get("sample", 0)) == context["sample"]
                and row.get("modality", "text") == context["modality"]
                and int(row.get("turn", 0)) == int(context.get("turn", 0))
            ):
                return ModelResult(
                    text=row["response"],
                    usage=Usage(**row.get("usage", {})),
                    provider_request_id=row.get("provider_request_id", "fixture"),
                    raw={"fixture": True},
                )
        raise ProviderError(
            f"no fixture response for {context['item_id']} sample={context['sample']} modality={context['modality']}"
        )


class OpenAIResponsesClient(BaseClient):
    """OpenAI Responses API adapter with text and base64 image input."""

    def _generate(self, prompt: str, *, image_path: Path | None, context: dict[str, Any]) -> ModelResult:
        key = _api_key(self.config, "OPENAI_API_KEY")
        content: list[dict[str, Any]] = [{"type": "input_text", "text": prompt}]
        if image_path:
            content.append(
                {
                    "type": "input_image",
                    "image_url": f"data:image/png;base64,{_image_b64(image_path)}",
                    # "detail" accepts low|high|auto; "auto" is the safe default and stays
                    # config-overridable for cost-controlled runs.
                    "detail": self.config.get("image_detail", "auto"),
                }
            )
        body: dict[str, Any] = {
            "model": self.model,
            "instructions": SYSTEM_PROMPT,
            "input": [{"role": "user", "content": content}],
            "store": False,
            **self.parameters,
        }
        base_url = str(self.config.get("base_url", "https://api.openai.com/v1")).rstrip("/")
        raw = _post_json(
            f"{base_url}/responses",
            {"Authorization": f"Bearer {key}"},
            body,
            self.timeout,
        )
        texts: list[str] = []
        for output in raw.get("output", []):
            if output.get("type") == "message":
                texts.extend(
                    part.get("text", "")
                    for part in output.get("content", [])
                    if part.get("type") in {"output_text", "text"}
                )
        text = raw.get("output_text") or "".join(texts)
        usage = raw.get("usage") or {}
        input_details = usage.get("input_tokens_details") or {}
        return ModelResult(
            text=text,
            usage=Usage(
                input_tokens=int(usage.get("input_tokens", 0)),
                output_tokens=int(usage.get("output_tokens", 0)),
                cached_input_tokens=int(input_details.get("cached_tokens", 0)),
                cache_write_input_tokens=int(input_details.get("cache_write_tokens", 0)),
            ),
            provider_request_id=raw.get("id"),
            raw=raw,
        )


class AnthropicClient(BaseClient):
    def _generate(self, prompt: str, *, image_path: Path | None, context: dict[str, Any]) -> ModelResult:
        key = _api_key(self.config, "ANTHROPIC_API_KEY")
        content: list[dict[str, Any]] = []
        if image_path:
            content.append(
                {
                    "type": "image",
                    "source": {"type": "base64", "media_type": "image/png", "data": _image_b64(image_path)},
                }
            )
        content.append({"type": "text", "text": prompt})
        body: dict[str, Any] = {
            "model": self.model,
            "max_tokens": int(self.config.get("max_tokens", 8192)),
            "system": SYSTEM_PROMPT,
            "messages": [{"role": "user", "content": content}],
            **self.parameters,
        }
        base_url = str(self.config.get("base_url", "https://api.anthropic.com")).rstrip("/")
        raw = _post_json(
            f"{base_url}/v1/messages",
            {"x-api-key": key, "anthropic-version": str(self.config.get("anthropic_version", "2023-06-01"))},
            body,
            self.timeout,
        )
        text = "".join(part.get("text", "") for part in raw.get("content", []) if part.get("type") == "text")
        usage = raw.get("usage") or {}
        return ModelResult(
            text=text,
            usage=Usage(
                input_tokens=int(usage.get("input_tokens", 0)),
                output_tokens=int(usage.get("output_tokens", 0)),
                cached_input_tokens=int(usage.get("cache_read_input_tokens", 0)),
                cache_write_input_tokens=int(usage.get("cache_creation_input_tokens", 0)),
            ),
            provider_request_id=raw.get("id"),
            raw=raw,
        )


class GeminiClient(BaseClient):
    def _generate(self, prompt: str, *, image_path: Path | None, context: dict[str, Any]) -> ModelResult:
        key = _api_key(self.config, "GEMINI_API_KEY")
        parts: list[dict[str, Any]] = [{"text": prompt}]
        if image_path:
            parts.insert(0, {"inline_data": {"mime_type": "image/png", "data": _image_b64(image_path)}})
        body: dict[str, Any] = {
            "system_instruction": {"parts": [{"text": SYSTEM_PROMPT}]},
            "contents": [{"role": "user", "parts": parts}],
            "generationConfig": {"responseMimeType": "application/json"},
        }
        # Merge parameters so a caller-supplied generationConfig (temperature,
        # thinking budget, ...) augments rather than silently discards the JSON
        # response constraint above; explicit caller keys still win.
        parameters = dict(self.parameters)
        body["generationConfig"] = {**body["generationConfig"], **parameters.pop("generationConfig", {})}
        body.update(parameters)
        base_url = str(
            self.config.get("base_url", "https://generativelanguage.googleapis.com/v1beta")
        ).rstrip("/")
        model = urllib.parse.quote(self.model, safe="-._")
        raw = _post_json(
            f"{base_url}/models/{model}:generateContent",
            {"x-goog-api-key": key},
            body,
            self.timeout,
        )
        candidates = raw.get("candidates") or []
        if not candidates:
            raise ProviderError(f"Gemini returned no candidates: {raw.get('promptFeedback', {})}")
        text = "".join(
            part.get("text", "") for part in candidates[0].get("content", {}).get("parts", []) if "text" in part
        )
        usage = raw.get("usageMetadata") or {}
        return ModelResult(
            text=text,
            usage=Usage(
                input_tokens=int(usage.get("promptTokenCount", 0)),
                output_tokens=int(usage.get("candidatesTokenCount", 0)),
                cached_input_tokens=int(usage.get("cachedContentTokenCount", 0)),
            ),
            provider_request_id=raw.get("responseId"),
            raw=raw,
        )


class OpenAICompatibleClient(BaseClient):
    def _generate(self, prompt: str, *, image_path: Path | None, context: dict[str, Any]) -> ModelResult:
        content: Any = prompt
        if image_path:
            content = [
                {"type": "text", "text": prompt},
                {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{_image_b64(image_path)}"}},
            ]
        body: dict[str, Any] = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": content},
            ],
            **self.parameters,
        }
        headers: dict[str, str] = {}
        env_name = self.config.get("api_key_env")
        if env_name:
            headers["Authorization"] = f"Bearer {_api_key(self.config, str(env_name))}"
        base_url = str(self.config["base_url"]).rstrip("/")
        raw = _post_json(f"{base_url}/chat/completions", headers, body, self.timeout)
        choices = raw.get("choices") or []
        if not choices:
            raise ProviderError("OpenAI-compatible endpoint returned no choices")
        text = choices[0].get("message", {}).get("content", "")
        usage = raw.get("usage") or {}
        details = usage.get("prompt_tokens_details") or {}
        return ModelResult(
            text=text,
            usage=Usage(
                input_tokens=int(usage.get("prompt_tokens", 0)),
                output_tokens=int(usage.get("completion_tokens", 0)),
                cached_input_tokens=int(details.get("cached_tokens", 0)),
            ),
            provider_request_id=raw.get("id"),
            raw=raw,
        )


CLIENTS = {
    "fixture": FixtureClient,
    "openai": OpenAIResponsesClient,
    "anthropic": AnthropicClient,
    "gemini": GeminiClient,
    "openai-compatible": OpenAICompatibleClient,
}


# The registry is intentionally explicit: accepting arbitrary provider strings
# would make configuration typos look like dynamic extension points. A new
# built-in adapter must be reviewed and registered here; local OpenAI-compatible
# endpoints use the existing configurable adapter.


def make_client(config: dict[str, Any]) -> BaseClient:
    if not isinstance(config, dict) or "id" not in config or "provider" not in config:
        raise ValidationError("each model config needs id and provider")
    provider = config["provider"]
    try:
        cls = CLIENTS[provider]
    except KeyError as exc:
        raise ValidationError(f"unsupported provider {provider!r}; choose {', '.join(CLIENTS)}") from exc
    return cls(config)
