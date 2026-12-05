"""AI API client for intelligent root cause investigation.

Supports Google Gemini (GEMINI_API_KEY) and OpenAI-compatible APIs
(OPENAI_API_KEY) over HTTPS using requests. Falls back cleanly if no key is
configured or if the external AI API call fails.
"""

import json
import logging
import os

from dotenv import load_dotenv
import requests

load_dotenv()

logger = logging.getLogger("sentinel.ai_client")


def _extract_json_object(raw_text: str) -> dict | None:
    """Parse a JSON object from an LLM response, stripping optional code fences."""
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        lines = cleaned.splitlines()
        if len(lines) >= 3:
            cleaned = "\n".join(lines[1:-1]).strip()
            if cleaned.startswith("json"):
                cleaned = cleaned[4:].strip()
    try:
        parsed = json.loads(cleaned)
        return parsed if isinstance(parsed, dict) else None
    except ValueError:
        return None


class AIInvestigationClient:
    """Queries an external AI API to assist with root cause analysis."""

    def __init__(self, timeout_seconds: float = 15.0) -> None:
        self.timeout_seconds = timeout_seconds

    def _get_provider(self) -> str | None:
        preferred = os.getenv("AI_PROVIDER", "auto").strip().lower()
        has_gemini = bool(os.getenv("GEMINI_API_KEY"))
        has_openai = bool(os.getenv("OPENAI_API_KEY"))

        if preferred == "gemini" and has_gemini:
            return "gemini"
        if preferred == "openai" and has_openai:
            return "openai"
        if preferred == "auto":
            if has_gemini:
                return "gemini"
            if has_openai:
                return "openai"
        return None

    def _build_prompt(
        self,
        evidence: dict,
        deterministic_assessment: dict,
        authorized_actions: list[dict],
    ) -> str:
        payload = {
            "evidence_collected": evidence,
            "deterministic_assessment": deterministic_assessment,
            "authorized_recovery_actions": authorized_actions,
        }
        return (
            "You are SENTINEL, an autonomous operations AI investigator.\n"
            "Investigate the incident using ONLY the monitoring evidence, logs, "
            "health checks, latency, CPU/memory metrics, and previous incident records provided below.\n\n"
            "STRICT RULES:\n"
            "1. Never suggest or execute arbitrary shell commands.\n"
            "2. You MUST choose 'recommended_action_id' ONLY from the 'action_id' values listed in 'authorized_recovery_actions'.\n"
            "3. If the evidence is insufficient or contradictory, set 'is_uncertain' to true, state clearly that the root cause is uncertain, and choose 'manual_investigation'.\n"
            "4. Respond with a single JSON object containing exact keys:\n"
            "   - incident_description (string)\n"
            "   - likely_root_cause (string)\n"
            "   - is_uncertain (boolean)\n"
            "   - impact_on_application (string)\n"
            "   - recommended_action_id (string, one of the authorized action_id values)\n"
            "   - reason_for_selecting_action (string)\n\n"
            f"DATA:\n{json.dumps(payload, indent=2)}"
        )

    def _call_gemini(self, prompt: str) -> dict | None:
        api_key = os.getenv("GEMINI_API_KEY", "")
        model = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{model}:generateContent?key={api_key}"
        )
        body = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {
                "temperature": 0.2,
                "responseMimeType": "application/json",
            },
        }
        response = requests.post(url, json=body, timeout=self.timeout_seconds)
        response.raise_for_status()
        data = response.json()
        text = (
            data.get("candidates", [{}])[0]
            .get("content", {})
            .get("parts", [{}])[0]
            .get("text", "")
        )
        return _extract_json_object(text)

    def _call_openai(self, prompt: str) -> dict | None:
        api_key = os.getenv("OPENAI_API_KEY", "")
        base_url = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
        model = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
        url = f"{base_url}/chat/completions"
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }
        body = {
            "model": model,
            "temperature": 0.2,
            "response_format": {"type": "json_object"},
            "messages": [
                {
                    "role": "system",
                    "content": "Respond only with valid JSON matching the requested schema.",
                },
                {"role": "user", "content": prompt},
            ],
        }
        response = requests.post(
            url, headers=headers, json=body, timeout=self.timeout_seconds
        )
        response.raise_for_status()
        data = response.json()
        text = (
            data.get("choices", [{}])[0]
            .get("message", {})
            .get("content", "")
        )
        return _extract_json_object(text)

    def analyze(
        self,
        evidence: dict,
        deterministic_assessment: dict,
        authorized_actions: list[dict],
    ) -> tuple[dict | None, str]:
        """Ask an AI API for root cause analysis, returning (result, source_label)."""
        provider = self._get_provider()
        if not provider:
            return None, "deterministic_rules (no AI API key configured)"

        prompt = self._build_prompt(evidence, deterministic_assessment, authorized_actions)
        try:
            if provider == "gemini":
                parsed = self._call_gemini(prompt)
            else:
                parsed = self._call_openai(prompt)

            if parsed is None:
                logger.warning("AI API (%s) returned unparseable output; using deterministic fallback.", provider)
                return None, f"deterministic_fallback ({provider} returned invalid JSON)"

            return parsed, f"hybrid_ai ({provider})"
        except requests.RequestException as exc:
            logger.warning("AI API (%s) request failed: %s", provider, exc)
            return None, f"deterministic_fallback ({provider} request failed)"
