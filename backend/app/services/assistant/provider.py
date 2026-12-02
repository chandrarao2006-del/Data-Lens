from abc import ABC, abstractmethod
import hashlib
import json
import logging
import re
from typing import Any, Literal, Optional

import httpx

from app.core.config import Settings
from app.models.assistant import AssistantStatusResponse, AuthMethodAttempt, QueryPlan
from app.models.schema import TableProfileResponse

logger = logging.getLogger("datalens.gemini")

_CODE_FENCE_RE = re.compile(r"^```(?:json)?\s*(.*?)\s*```$", re.DOTALL | re.IGNORECASE)
_AUTH_METHODS: tuple[str, ...] = ("sdk_developer", "httpx_rest", "sdk_vertex_express")
_PREFERRED_METHOD: dict[tuple[str, str], str] = {}


class _GeminiRestError(Exception):
    """Structured error raised when native REST returns HTTP >= 400."""

    def __init__(
        self,
        status_code: int,
        error_code: Optional[str],
        message: Optional[str],
    ) -> None:
        super().__init__(message or f"HTTP {status_code}")
        self.code = status_code
        self.status = error_code
        self.message = message


def key_prefix_kind(api_key: str) -> Literal["AQ.", "AIza", "other"]:
    """Return only a safe non-secret prefix bucket for diagnostics."""
    if api_key.startswith("AQ."):
        return "AQ."
    if api_key.startswith("AIza"):
        return "AIza"
    return "other"


def sanitize_error_message(message: Optional[str], api_key: str = "") -> Optional[str]:
    """Remove any API key tokens or query secrets from upstream error messages."""
    if not message:
        return None
    cleaned = str(message)
    if api_key:
        cleaned = cleaned.replace(api_key, "[REDACTED]")
    cleaned = re.sub(r"\b(AQ\.[A-Za-z0-9_\-.]+|AIza[A-Za-z0-9_\-]{8,})\b", "[REDACTED]", cleaned)
    cleaned = re.sub(r"([?&]key=)[^&\s\"']+", r"\1[REDACTED]", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"(x-goog-api-key\s*[:=]\s*)\S+", r"\1[REDACTED]", cleaned, flags=re.IGNORECASE)
    cleaned = " ".join(cleaned.split())
    if len(cleaned) > 300:
        cleaned = cleaned[:297] + "..."
    return cleaned or None


def _extract_error_details(
    exc: Exception,
    api_key: str = "",
) -> tuple[Optional[int], Optional[str], Optional[str], str]:
    """Map an upstream Gemini SDK / HTTP exception into (http_status, error_code, error_message, reason)."""
    status_code: Optional[int] = None
    raw_code = getattr(exc, "code", None)
    if isinstance(raw_code, int):
        status_code = raw_code
    else:
        resp = getattr(exc, "response", None)
        resp_status = getattr(resp, "status_code", None)
        if isinstance(resp_status, int):
            status_code = resp_status

    details = getattr(exc, "details", None)
    detail_err = details.get("error") if isinstance(details, dict) else None
    raw_error_code = (
        getattr(exc, "status", None)
        or (detail_err.get("status") if isinstance(detail_err, dict) else None)
        or type(exc).__name__
    )
    error_code = str(raw_error_code) if raw_error_code else type(exc).__name__

    raw_msg = (
        getattr(exc, "message", None)
        or (detail_err.get("message") if isinstance(detail_err, dict) else None)
        or str(exc)
    )
    error_message = sanitize_error_message(raw_msg, api_key)

    exc_name = type(exc).__name__.lower()
    err_upper = error_code.upper()
    msg_lower = (error_message or "").lower()

    if isinstance(exc, TimeoutError) or "timeout" in exc_name or "timed out" in msg_lower or status_code in {408, 504}:
        reason = "timeout"
    elif (
        status_code in {401, 403}
        or err_upper in {"UNAUTHENTICATED", "PERMISSION_DENIED"}
        or "api_key_invalid" in msg_lower
        or "api key not valid" in msg_lower
        or ("api key" in msg_lower and status_code == 400)
    ):
        reason = "invalid_key"
    elif status_code == 404 or err_upper == "NOT_FOUND" or ("model" in msg_lower and ("not found" in msg_lower or "not supported" in msg_lower)):
        reason = "model_not_found"
    elif status_code == 429 or err_upper == "RESOURCE_EXHAUSTED" or "quota" in msg_lower or "rate limit" in msg_lower:
        reason = "quota"
    elif status_code == 400 or err_upper == "INVALID_ARGUMENT":
        reason = "bad_request"
    elif "connect" in exc_name or "network" in exc_name or "dns" in msg_lower or (status_code is not None and status_code >= 500):
        reason = "unreachable"
    else:
        reason = "error"

    return status_code, error_code, error_message, reason


def _strip_json_fences(raw_text: str) -> str:
    cleaned = raw_text.strip()
    m = _CODE_FENCE_RE.match(cleaned)
    if m:
        return m.group(1).strip()
    return cleaned


class LLMProvider(ABC):
    """Abstract LLM interface so Gemini or alternative providers can be swapped cleanly."""

    @abstractmethod
    def generate_query_plan(
        self,
        question: str,
        profile: TableProfileResponse,
        follow_up_context: Optional[dict[str, Any]] = None,
    ) -> Optional[QueryPlan]:
        """Translate natural language into a structured QueryPlan without generating numbers."""

    @abstractmethod
    def narrate_result(
        self,
        question: str,
        plan: QueryPlan,
        rows: list[dict[str, Any]],
        calculation_description: str,
    ) -> Optional[str]:
        """Optionally produce a concise explanation strictly grounded in verified rows."""


class GeminiProvider(LLMProvider):
    """Backend-only Google Gemini provider trying native Developer API + Vertex Express Mode."""

    def __init__(self, settings: Settings) -> None:
        self.api_key = settings.cleaned_gemini_api_key
        self.model = settings.cleaned_gemini_model
        self.last_error_reason: Optional[str] = None
        self.last_http_status: Optional[int] = None
        self.last_error_code: Optional[str] = None
        self.last_error_message: Optional[str] = None
        self.last_auth_method: Optional[str] = None

    def is_configured(self) -> bool:
        return bool(self.api_key)

    def _cache_key(self) -> tuple[str, str]:
        sig = hashlib.sha256(self.api_key.encode("utf-8")).hexdigest()[:16]
        return sig, self.model

    def _ordered_methods(self) -> list[str]:
        preferred = _PREFERRED_METHOD.get(self._cache_key())
        if preferred and preferred in _AUTH_METHODS:
            return [preferred, *[m for m in _AUTH_METHODS if m != preferred]]
        return list(_AUTH_METHODS)

    def _build_client(self) -> Any:
        from google import genai
        from google.genai import types

        return genai.Client(
            api_key=self.api_key,
            vertexai=False,
            http_options=types.HttpOptions(timeout=15_000),
        )

    def _build_vertex_client(self) -> Any:
        from google import genai
        from google.genai import types

        return genai.Client(
            api_key=self.api_key,
            vertexai=True,
            http_options=types.HttpOptions(timeout=15_000),
        )

    def _call_httpx_rest(
        self,
        prompt: str,
        *,
        json_mode: bool,
        temperature: float = 0.0,
        max_output_tokens: Optional[int] = None,
    ) -> str:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent"
        gen_cfg: dict[str, Any] = {"temperature": temperature}
        if json_mode:
            gen_cfg["responseMimeType"] = "application/json"
        if max_output_tokens is not None:
            gen_cfg["maxOutputTokens"] = max_output_tokens

        resp = httpx.post(
            url,
            headers={"x-goog-api-key": self.api_key, "Content-Type": "application/json"},
            json={
                "contents": [{"parts": [{"text": prompt}]}],
                "generationConfig": gen_cfg,
            },
            timeout=15.0,
        )
        if resp.status_code >= 400:
            err_code: Optional[str] = None
            err_msg: Optional[str] = None
            try:
                body = resp.json()
                err_obj = body.get("error") if isinstance(body, dict) else None
                if isinstance(err_obj, dict):
                    err_code = str(err_obj.get("status") or "") or None
                    err_msg = str(err_obj.get("message") or "") or None
            except Exception:
                err_msg = resp.text[:250] if resp.text else None
            raise _GeminiRestError(resp.status_code, err_code, err_msg)

        data = resp.json()
        candidates = data.get("candidates") or []
        if not candidates:
            return ""
        parts = (candidates[0].get("content") or {}).get("parts") or []
        return "".join(str(p.get("text", "")) for p in parts if isinstance(p, dict)).strip()

    def _call_via_method(
        self,
        method: str,
        prompt: str,
        *,
        json_mode: bool,
        temperature: float = 0.0,
        max_output_tokens: Optional[int] = None,
    ) -> str:
        if method == "httpx_rest":
            return self._call_httpx_rest(
                prompt,
                json_mode=json_mode,
                temperature=temperature,
                max_output_tokens=max_output_tokens,
            )

        client = self._build_vertex_client() if method == "sdk_vertex_express" else self._build_client()
        cfg: dict[str, Any] = {"temperature": temperature}
        if json_mode:
            cfg["response_mime_type"] = "application/json"
        if max_output_tokens is not None:
            cfg["max_output_tokens"] = max_output_tokens

        response = client.models.generate_content(
            model=self.model,
            contents=prompt,
            config=cfg,
        )
        return (getattr(response, "text", None) or "").strip()

    def _record_failure(self, exc: Exception, operation: str, method: str) -> AuthMethodAttempt:
        status_code, error_code, error_message, reason = _extract_error_details(exc, self.api_key)
        self.last_http_status = status_code
        self.last_error_code = error_code
        self.last_error_message = error_message
        self.last_error_reason = reason
        self.last_auth_method = method
        prefix = key_prefix_kind(self.api_key)
        logger.warning(
            "Gemini %s failed: method=%s key_prefix_kind=%s http_status=%s error_code=%s reason=%s error_message=%s",
            operation,
            method,
            prefix,
            status_code if status_code is not None else "none",
            error_code or "none",
            reason,
            error_message or "none",
        )
        return AuthMethodAttempt(
            method=method,
            ok=False,
            reason=reason,
            http_status=status_code,
            error_code=error_code,
            error_message=error_message,
        )

    def test_connection(self) -> AssistantStatusResponse:
        """Try all 3 native Gemini auth/transport methods in order and stop on first success."""
        if not self.is_configured():
            return AssistantStatusResponse(
                mode="basic",
                model=self.model,
                reason="no_key",
                http_status=None,
                error_code="NO_KEY",
                error_message="No Gemini API key is configured on the server.",
                auth_method_tried="none",
                key_prefix_kind="other",
                attempts=[],
            )

        prefix = key_prefix_kind(self.api_key)
        attempts: list[AuthMethodAttempt] = []

        for method in _AUTH_METHODS:
            try:
                self._call_via_method(
                    method,
                    "Reply with ok",
                    json_mode=False,
                    temperature=0.0,
                    max_output_tokens=1,
                )
                attempts.append(AuthMethodAttempt(method=method, ok=True, reason="ok", http_status=200))
                _PREFERRED_METHOD[self._cache_key()] = method
                self.last_error_reason = None
                self.last_http_status = 200
                self.last_error_code = None
                self.last_error_message = None
                self.last_auth_method = method
                logger.info(
                    "Gemini status_probe ok: method=%s key_prefix_kind=%s model=%s",
                    method,
                    prefix,
                    self.model,
                )
                return AssistantStatusResponse(
                    mode="ai",
                    model=self.model,
                    reason="ok",
                    http_status=200,
                    error_code=None,
                    error_message=None,
                    auth_method_tried=method,
                    key_prefix_kind=prefix,
                    attempts=attempts,
                )
            except Exception as exc:
                attempts.append(self._record_failure(exc, "status_probe", method))

        primary_fail = next((a for a in attempts if a.http_status is not None), attempts[-1])
        return AssistantStatusResponse(
            mode="basic",
            model=self.model,
            reason=primary_fail.reason,
            http_status=primary_fail.http_status,
            error_code=primary_fail.error_code,
            error_message=primary_fail.error_message,
            auth_method_tried=", ".join(a.method for a in attempts),
            key_prefix_kind=prefix,
            attempts=attempts,
        )

    def generate_query_plan(
        self,
        question: str,
        profile: TableProfileResponse,
        follow_up_context: Optional[dict[str, Any]] = None,
    ) -> Optional[QueryPlan]:
        if not self.is_configured():
            return None

        schema_desc = [
            {
                "name": col.name,
                "physical_type": col.physical_type,
                "semantic_role": col.semantic_role,
                "top_values": [tv.value for tv in col.top_values[:5]],
            }
            for col in profile.columns
        ]
        prompt = (
            "You translate analytics questions into a strict JSON QueryPlan.\n"
            "Rules:\n"
            "1. Output ONLY valid JSON matching QueryPlan fields: intent, metric_column, "
            "aggregation, group_by, date_column, time_grain, filters, sort_dir, limit, chart_type, explanation.\n"
            "2. Allowed intents: metric_summary, groupby_aggregate, top_n, time_trend, "
            "period_compare, pareto, insights, schema_info, unsupported.\n"
            "3. ONLY reference column names present in the provided schema list. Never invent column names.\n"
            "4. Never output Python code or sql_override.\n"
            f"Schema columns: {json.dumps(schema_desc)}\n"
            f"Follow-up context: {json.dumps(follow_up_context or {})}\n"
            f"Question: {question}\n"
        )
        for method in self._ordered_methods():
            try:
                raw_text = _strip_json_fences(
                    self._call_via_method(method, prompt, json_mode=True, temperature=0.0)
                )
                if not raw_text:
                    continue
                payload = json.loads(raw_text)
                payload.pop("sql_override", None)
                _PREFERRED_METHOD[self._cache_key()] = method
                self.last_error_reason = None
                self.last_http_status = 200
                self.last_error_code = None
                self.last_error_message = None
                self.last_auth_method = method
                return QueryPlan.model_validate(payload)
            except Exception as exc:
                self._record_failure(exc, "generate_query_plan", method)
        return None

    def narrate_result(
        self,
        question: str,
        plan: QueryPlan,
        rows: list[dict[str, Any]],
        calculation_description: str,
    ) -> Optional[str]:
        if not self.is_configured():
            return None

        prompt = (
            "Write a concise 1-2 sentence executive answer strictly using ONLY numbers present in the JSON rows below. "
            "Do not invent, extrapolate, or alter any number. If causal correlation appears, say 'associated with'.\n"
            f"Question: {question}\n"
            f"Intent: {plan.intent}\n"
            f"Calculation: {calculation_description}\n"
            f"Verified rows (first 10): {json.dumps(rows[:10], default=str)}\n"
        )
        for method in self._ordered_methods():
            try:
                text = self._call_via_method(method, prompt, json_mode=False, temperature=0.1)
                if text:
                    _PREFERRED_METHOD[self._cache_key()] = method
                    return text
            except Exception as exc:
                self._record_failure(exc, "narrate_result", method)
        return None
