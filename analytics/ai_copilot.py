"""
AI Data Copilot
---------------
Multi-turn conversational interface over a dataset.
Maintains session-level chat history so follow-up questions work naturally.
"""

import logging
from typing import Dict, List, Optional

from django.core.cache import cache

from .ai_engine import _ai_client, NLQueryEngine, _parse_json

logger = logging.getLogger("analytics")

CHAT_HISTORY_TTL = 60 * 60  # 1 hour per session


class AICopilot:
    """
    Conversational copilot that keeps per-session chat history
    and resolves follow-up questions using prior context.
    """

    SYSTEM = (
        "You are a data analyst copilot. The user is exploring a dataset. "
        "Use prior conversation context to answer follow-up questions naturally. "
        "Keep answers concise, data-driven, and business-focused. "
        "Return JSON only."
    )

    def __init__(self, session_id: str):
        self.session_id = session_id
        self._history_key = f"copilot_history:{session_id}"

    # ── Public API ──────────────────────────────────────────────────────────

    def chat(
        self,
        question: str,
        profile: Dict,
        column_roles: Dict,
        dataset_name: str,
        df=None,
    ) -> Dict:
        history = self._load_history()
        schema_summary = self._build_schema(profile, column_roles, dataset_name)

        messages = self._build_messages(schema_summary, history, question)
        response = self._call_ai(messages)

        if response:
            result = _parse_json(response) or {}
        else:
            result = {}

        if not result.get("answer_text"):
            result = self._fallback_answer(question, profile, column_roles, dataset_name, df)

        # Execute pandas operation if dataframe provided
        if df is not None and result.get("pandas_operation"):
            engine = NLQueryEngine()
            exec_result = engine.execute_operation(result, df)
            result["execution"] = exec_result
            if exec_result.get("chart"):
                result["chart"] = exec_result["chart"]

        self._save_history(history, question, result.get("answer_text", ""))
        result["ai_available"] = _ai_client.is_available
        result["session_id"] = self.session_id
        return result

    def clear_history(self):
        cache.delete(self._history_key)

    def get_history(self) -> List[Dict]:
        return self._load_history()

    # ── Private Helpers ─────────────────────────────────────────────────────

    def _build_schema(self, profile: Dict, column_roles: Dict, dataset_name: str) -> str:
        lines = [f"Dataset: {dataset_name}"]
        for col in profile.get("columns", [])[:15]:
            name, dtype = col.get("name", ""), col.get("dtype", "")
            role = column_roles.get(name, "")
            extra = f" [{role}]" if role else ""
            if col.get("mean") is not None:
                extra += f" mean={col['mean']:.1f}"
            elif col.get("top_values"):
                tops = list(col["top_values"].keys())[:3]
                extra += f" values=[{', '.join(str(t) for t in tops)}]"
            lines.append(f"  {name} ({dtype}){extra}")
        return "\n".join(lines)

    def _build_messages(
        self, schema: str, history: List[Dict], question: str
    ) -> List[Dict]:
        system_content = (
            f"{self.SYSTEM}\n\nDataset schema:\n{schema}\n\n"
            "Return JSON with: answer_text, pandas_operation, chart_suggestion, "
            "chart_title, follow_up_questions, business_context."
        )
        messages = [{"role": "system", "content": system_content}]
        for turn in history[-6:]:  # keep last 6 turns to stay within token budget
            messages.append({"role": "user", "content": turn["question"]})
            messages.append({"role": "assistant", "content": turn["answer"]})
        messages.append({"role": "user", "content": question})
        return messages

    def _call_ai(self, messages: List[Dict]) -> Optional[str]:
        client = _ai_client._get_client()
        if client is None:
            return None
        try:
            resp = client.chat.completions.create(
                model="llama-3.1-8b-instant",
                messages=messages,
                temperature=0.3,
                max_tokens=700,
            )
            return resp.choices[0].message.content
        except Exception as e:
            logger.warning(f"Copilot AI call failed: {e}")
            return None

    def _fallback_answer(self, question, profile, column_roles, dataset_name, df) -> Dict:
        engine = NLQueryEngine()
        return engine.query(
            question=question,
            profile=profile,
            column_roles=column_roles,
            dataset_name=dataset_name,
        )

    def _load_history(self) -> List[Dict]:
        return cache.get(self._history_key) or []

    def _save_history(self, history: List[Dict], question: str, answer: str):
        history.append({"question": question, "answer": answer})
        cache.set(self._history_key, history[-20:], CHAT_HISTORY_TTL)
