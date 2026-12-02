from abc import ABC, abstractmethod
import json
import logging
import re
from typing import Any, Literal, Optional

from app.core.config import Settings
from app.models.assistant import QueryPlan
from app.models.schema import TableProfileResponse

logger = logging.getLogger("datalens.gemini")

_CODE_FENCE_RE = re.compile(r"^```(?:json)?\s*(.*?)\s*```$", re.DOTALL | re.IGNORECASE)


def _extract_status_and_reason(exc: Exception) -> tuple[Optional[int], str]:
    """Map an upstream Gemini SDK / HTTP exception into (http_status, safe_short_reason)."""
    status_code: Optional[int] = None
    raw_code = getattr(exc, "code", None)
    if isinstance(raw_code, int):
        status_code = raw_code
    else:
        resp = getattr(exc, "response", None)
        resp_status = getattr(resp, "status_code", None)
        if isinstance(resp_status, int):
            status_code = resp_status

    exc_name = type(exc).__name__.lower()
    err_status = str(getattr(exc, "status", "") or "").upper()
    msg_lower = str(exc).lower()

    if isinstance(exc, TimeoutError) or "timeout" in exc_name or "timed out" in msg_lower or status_code in {408, 504}:
        return status_code, "timeout"
    if status_code in {401, 403} or err_status in {"UNAUTHENTICATED", "PERMISSION_DENIED"} or "api_key_invalid" in msg_lower or "api key not valid" in msg_lower or "api key" in msg_lower and status_code == 400:
        return status_code, "invalid_key"
    if status_code == 404 or err_status == "NOT_FOUND" or ("model" in msg_lower and ("not found" in msg_lower or "not supported" in msg_lower)):
        return status_code, "model_not_found"
    if status_code == 429 or err_status == "RESOURCE_EXHAUSTED" or "quota" in msg_lower or "rate limit" in msg_lower:
        return status_code, "quota"
    if status_code == 400 or err_status == "INVALID_ARGUMENT":
        return status_code, "bad_request"
    if "connect" in exc_name or "network" in exc_name or "dns" in msg_lower or (status_code is not None and status_code >= 500):
        return status_code, "unreachable"
    return status_code, "error"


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
    """Backend-only Google Gemini provider calling generativelanguage.googleapis.com natively."""

    def __init__(self, settings: Settings) -> None:
        self.api_key = settings.cleaned_gemini_api_key
        self.model = settings.cleaned_gemini_model
        self.last_error_reason: Optional[str] = None
        self.last_http_status: Optional[int] = None

    def is_configured(self) -> bool:
        # Accept any non-empty key format (AIza..., AQ...., etc.).
        return bool(self.api_key)

    def _build_client(self) -> Any:
        from google import genai
        from google.genai import types

        return genai.Client(
            api_key=self.api_key,
            vertexai=False,
            http_options=types.HttpOptions(timeout=15_000),
        )

    def _record_failure(self, exc: Exception, operation: str) -> str:
        status_code, reason = _extract_status_and_reason(exc)
        self.last_http_status = status_code
        self.last_error_reason = reason
        logger.warning(
            "Gemini %s failed: http_status=%s error_type=%s model=%s reason=%s",
            operation,
            status_code if status_code is not None else "none",
            type(exc).__name__,
            self.model,
            reason,
        )
        return reason

    def test_connection(self) -> tuple[Literal["ai", "basic"], str, str]:
        """Run one tiny native generateContent probe returning (mode, model, reason)."""
        if not self.is_configured():
            return "basic", self.model, "no_key"
        try:
            client = self._build_client()
            client.models.generate_content(
                model=self.model,
                contents="Reply with ok",
                config={"max_output_tokens": 1, "temperature": 0.0},
            )
            self.last_error_reason = None
            self.last_http_status = None
            return "ai", self.model, "ok"
        except Exception as exc:
            reason = self._record_failure(exc, "status_probe")
            return "basic", self.model, reason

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
        try:
            client = self._build_client()
            response = client.models.generate_content(
                model=self.model,
                contents=prompt,
                config={"response_mime_type": "application/json", "temperature": 0.0},
            )
            raw_text = _strip_json_fences(getattr(response, "text", None) or "")
            if not raw_text:
                return None
            payload = json.loads(raw_text)
            payload.pop("sql_override", None)
            self.last_error_reason = None
            self.last_http_status = None
            return QueryPlan.model_validate(payload)
        except Exception as exc:
            self._record_failure(exc, "generate_query_plan")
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
        try:
            client = self._build_client()
            response = client.models.generate_content(
                model=self.model,
                contents=prompt,
                config={"temperature": 0.1},
            )
            text = (getattr(response, "text", None) or "").strip()
            return text or None
        except Exception as exc:
            self._record_failure(exc, "narrate_result")
            return None
