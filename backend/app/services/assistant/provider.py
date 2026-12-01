from abc import ABC, abstractmethod
import json
from typing import Any, Optional

from app.core.config import Settings
from app.models.assistant import QueryPlan
from app.models.schema import TableProfileResponse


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
    """Backend-only Google Gemini provider reading API key and model name from Settings."""

    def __init__(self, settings: Settings) -> None:
        self.api_key = settings.gemini_api_key.strip()
        self.model = settings.gemini_model.strip() or "gemini-2.5-flash"

    def is_configured(self) -> bool:
        return bool(self.api_key)

    def generate_query_plan(
        self,
        question: str,
        profile: TableProfileResponse,
        follow_up_context: Optional[dict[str, Any]] = None,
    ) -> Optional[QueryPlan]:
        if not self.is_configured():
            return None
        try:
            from google import genai
        except Exception:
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
            client = genai.Client(api_key=self.api_key)
            response = client.models.generate_content(
                model=self.model,
                contents=prompt,
                config={"response_mime_type": "application/json", "temperature": 0.0},
            )
            raw_text = (getattr(response, "text", None) or "").strip()
            if not raw_text:
                return None
            payload = json.loads(raw_text)
            payload.pop("sql_override", None)
            return QueryPlan.model_validate(payload)
        except Exception:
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
        try:
            from google import genai
        except Exception:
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
            client = genai.Client(api_key=self.api_key)
            response = client.models.generate_content(
                model=self.model,
                contents=prompt,
                config={"temperature": 0.1},
            )
            text = (getattr(response, "text", None) or "").strip()
            return text or None
        except Exception:
            return None
