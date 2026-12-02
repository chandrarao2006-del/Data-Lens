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
_FALLBACK_MODELS: tuple[str, ...] = (
    "gemini-3.5-flash-lite",
    "gemini-2.5-flash-lite",
    "gemini-2.0-flash",
)
_PREFERRED_ROUTE: dict[tuple[str, str], tuple[str, str]] = {}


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


def _normalize_plan_payload(raw_payload: Any) -> dict[str, Any]:
    """Coerce benign LLM JSON type quirks into strict QueryPlan field shapes without inventing columns."""
    if isinstance(raw_payload, list) and raw_payload and isinstance(raw_payload[0], dict):
        payload = dict(raw_payload[0])
    elif isinstance(raw_payload, dict):
        payload = dict(raw_payload)
    else:
        return {}

    payload.pop("sql_override", None)

    gb = payload.get("group_by")
    if isinstance(gb, list):
        payload["group_by"] = str(gb[0]) if gb else None

    agg = str(payload.get("aggregation") or "sum").lower().strip()
    if agg in {"average", "mean"}:
        agg = "avg"
    elif agg not in {"sum", "avg", "count", "min", "max"}:
        agg = "sum"
    payload["aggregation"] = agg

    tg = str(payload.get("time_grain") or "month").lower().strip()
    if tg not in {"day", "week", "month", "quarter", "year"}:
        tg = "month"
    payload["time_grain"] = tg

    sd = str(payload.get("sort_dir") or "desc").lower().strip()
    payload["sort_dir"] = sd if sd in {"asc", "desc"} else "desc"

    lim = payload.get("limit")
    if lim is None:
        payload["limit"] = 10
    elif isinstance(lim, (int, float)):
        payload["limit"] = max(1, min(100, int(lim)))

    ct = str(payload.get("chart_type") or ("bar" if payload.get("group_by") else "table")).lower().strip()
    if ct == "column":
        ct = "bar"
    elif ct not in {"none", "bar", "line", "table"}:
        ct = "table"
    payload["chart_type"] = ct

    if payload.get("filters") is None:
        payload["filters"] = []
    elif isinstance(payload.get("filters"), dict):
        payload["filters"] = [payload["filters"]]

    if payload.get("explanation") is None:
        payload["explanation"] = ""
    if payload.get("required_roles") is None:
        payload["required_roles"] = []
    if payload.get("alternative_columns") is None:
        payload["alternative_columns"] = []

    return payload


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

    def _ordered_routes(self) -> list[tuple[str, str]]:
        """Yield cached (method, model) first, then primary model + methods, then fallback models."""
        routes: list[tuple[str, str]] = []
        cached = _PREFERRED_ROUTE.get(self._cache_key())
        if cached and cached[0] in _AUTH_METHODS:
            routes.append(cached)
        candidate_models = [self.model, *(m for m in _FALLBACK_MODELS if m != self.model)]
        for mdl in candidate_models:
            for method in _AUTH_METHODS:
                pair = (method, mdl)
                if pair not in routes:
                    routes.append(pair)
        return routes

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
        model_name: Optional[str] = None,
    ) -> str:
        target_model = model_name or self.model
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{target_model}:generateContent"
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
        model_name: Optional[str] = None,
    ) -> str:
        target_model = model_name or self.model
        if method == "httpx_rest":
            return self._call_httpx_rest(
                prompt,
                json_mode=json_mode,
                temperature=temperature,
                max_output_tokens=max_output_tokens,
                model_name=target_model,
            )

        client = self._build_vertex_client() if method == "sdk_vertex_express" else self._build_client()
        cfg: dict[str, Any] = {"temperature": temperature}
        if json_mode:
            cfg["response_mime_type"] = "application/json"
        if max_output_tokens is not None:
            cfg["max_output_tokens"] = max_output_tokens

        response = client.models.generate_content(
            model=target_model,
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

    def _probe_model(self, model_name: str) -> tuple[Optional[str], list[AuthMethodAttempt]]:
        attempts: list[AuthMethodAttempt] = []
        for method in _AUTH_METHODS:
            try:
                self._call_via_method(
                    method,
                    "Reply with ok",
                    json_mode=False,
                    temperature=0.0,
                    max_output_tokens=16,
                    model_name=model_name,
                )
                attempts.append(AuthMethodAttempt(method=method, ok=True, reason="ok", http_status=200))
                return method, attempts
            except Exception as exc:
                attempts.append(self._record_failure(exc, "status_probe", method))
        return None, attempts

    def test_connection(self) -> AssistantStatusResponse:
        """Try all 3 native Gemini auth/transport methods in order; fall back if configured model returns 404."""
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
        all_attempts: list[AuthMethodAttempt] = []

        winning_method, primary_attempts = self._probe_model(self.model)
        all_attempts.extend(primary_attempts)
        working_model = self.model

        if winning_method is None and any(a.reason == "model_not_found" for a in primary_attempts):
            for fb_model in _FALLBACK_MODELS:
                if fb_model == self.model:
                    continue
                winning_method, fb_attempts = self._probe_model(fb_model)
                all_attempts.extend(fb_attempts)
                if winning_method is not None:
                    working_model = fb_model
                    break

        if winning_method is not None:
            _PREFERRED_ROUTE[self._cache_key()] = (winning_method, working_model)
            self.last_error_reason = None
            self.last_http_status = 200
            self.last_error_code = None
            self.last_error_message = None
            self.last_auth_method = winning_method
            logger.info(
                "Gemini status_probe ok: method=%s key_prefix_kind=%s model=%s",
                winning_method,
                prefix,
                working_model,
            )
            return AssistantStatusResponse(
                mode="ai",
                model=working_model,
                reason="ok",
                http_status=200,
                error_code=None,
                error_message=None,
                auth_method_tried=winning_method,
                key_prefix_kind=prefix,
                attempts=all_attempts,
            )

        primary_fail = next((a for a in primary_attempts if a.http_status is not None), primary_attempts[-1])
        return AssistantStatusResponse(
            mode="basic",
            model=self.model,
            reason=primary_fail.reason,
            http_status=primary_fail.http_status,
            error_code=primary_fail.error_code,
            error_message=primary_fail.error_message,
            auth_method_tried=", ".join(dict.fromkeys(a.method for a in all_attempts)),
            key_prefix_kind=prefix,
            attempts=all_attempts,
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
            "1. Output ONLY a single JSON object (never a list) with keys:\n"
            '   - "intent": one of "metric_summary", "groupby_aggregate", "top_n", "time_trend", "period_compare", "pareto", "insights", "schema_info", "unsupported"\n'
            '   - "metric_column": exact column name string or null\n'
            '   - "aggregation": one of "sum", "avg", "count", "min", "max" (use string, never null)\n'
            '   - "group_by": single exact column name string or null (NEVER a list)\n'
            '   - "date_column": exact date column name string or null\n'
            '   - "time_grain": one of "day", "week", "month", "quarter", "year" (default "month", NEVER null)\n'
            '   - "filters": array of {"column": str, "operator": "eq"|"neq"|"gt"|"gte"|"lt"|"lte"|"in"|"contains", "value": any} (use [] if none)\n'
            '   - "sort_dir": "asc" or "desc"\n'
            '   - "limit": integer 1..100 (default 10)\n'
            '   - "chart_type": "none", "bar", "line", or "table"\n'
            '   - "explanation": short string\n'
            "2. ONLY reference column names present in the provided schema list. Never invent column names.\n"
            "3. Never output Python code or sql_override.\n"
            f"Schema columns: {json.dumps(schema_desc)}\n"
            f"Follow-up context: {json.dumps(follow_up_context or {})}\n"
            f"Question: {question}\n"
        )
        saw_model_not_found = False
        for method, target_model in self._ordered_routes():
            if target_model != self.model and not saw_model_not_found:
                cached = _PREFERRED_ROUTE.get(self._cache_key())
                if not cached or cached[1] != target_model:
                    break
            try:
                raw_text = _strip_json_fences(
                    self._call_via_method(
                        method,
                        prompt,
                        json_mode=True,
                        temperature=0.0,
                        model_name=target_model,
                    )
                )
                if not raw_text:
                    continue
                payload = _normalize_plan_payload(json.loads(raw_text))
                plan = QueryPlan.model_validate(payload)
                _PREFERRED_ROUTE[self._cache_key()] = (method, target_model)
                self.last_error_reason = None
                self.last_http_status = 200
                self.last_error_code = None
                self.last_error_message = None
                self.last_auth_method = method
                return plan
            except Exception as exc:
                attempt = self._record_failure(exc, "generate_query_plan", method)
                if attempt.reason == "model_not_found":
                    saw_model_not_found = True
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
        saw_model_not_found = False
        for method, target_model in self._ordered_routes():
            if target_model != self.model and not saw_model_not_found:
                cached = _PREFERRED_ROUTE.get(self._cache_key())
                if not cached or cached[1] != target_model:
                    break
            try:
                text = self._call_via_method(
                    method,
                    prompt,
                    json_mode=False,
                    temperature=0.1,
                    model_name=target_model,
                )
                if text:
                    _PREFERRED_ROUTE[self._cache_key()] = (method, target_model)
                    return text
            except Exception as exc:
                attempt = self._record_failure(exc, "narrate_result", method)
                if attempt.reason == "model_not_found":
                    saw_model_not_found = True
        return None
