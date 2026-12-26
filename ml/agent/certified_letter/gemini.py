# gemini.py
"""
Description: Gemini 구조화 출력을 내용증명 범위 분류와 생성 포트에 연결한다.
두 응답 스키마와 사용량을 검증하고 프롬프트 원문 없이 호출 메타데이터만 기록한다.
Author: choeminju
Date: 2026-10-22
Before:
    - 내용증명 그래프에 실제 생성 모델 구현이 연결되지 않은 상태.
After:
    - Gemini Flash-Lite로 요청을 3분기하고 검증 가능한 내용증명 초안을 생성할 수 있음.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

from ml.agent.certified_letter.draft_format import (
    LETTER_DRAFT_SCHEMA,
    parse_letter_draft,
)
from ml.agent.certified_letter.prompts import PromptBundle
from ml.agent.certified_letter.scope import build_scope_prompt
from ml.agent.certified_letter.state import (
    CertifiedLetterScopeDecision,
    ContractPartyRole,
    LetterDraftData,
    ScopeClassification,
)


DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"
DEFAULT_GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta"
DEFAULT_TIMEOUT_SECONDS = 90.0
DEFAULT_MAX_OUTPUT_TOKENS = 4096
SCOPE_MAX_OUTPUT_TOKENS = 64
MODEL_PRICING_USD_PER_MILLION = {
    "gemini-3.5-flash-lite": (0.30, 2.50),
}

SCOPE_CLASSIFICATION_SCHEMA = {
    "type": "object",
    "properties": {
        "decision": {
            "type": "string",
            "enum": [item.value for item in CertifiedLetterScopeDecision],
        },
        "missing_fields": {
            "type": "array",
            "items": {
                "type": "string",
                "enum": ["sender_role", "purpose", "facts"],
            },
            "maxItems": 3,
        },
    },
    "required": ["decision", "missing_fields"],
    "additionalProperties": False,
}

_USAGE_LOCK = Lock()


class GeminiStructuredLetterModel:
    def __init__(
        self,
        *,
        api_key: str,
        model: str = DEFAULT_GEMINI_MODEL,
        base_url: str = DEFAULT_GEMINI_BASE_URL,
        timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
        max_output_tokens: int = DEFAULT_MAX_OUTPUT_TOKENS,
        usage_manifest_path: Path | None = None,
        max_session_cost_usd: float | None = None,
    ) -> None:
        normalized_key = api_key.strip()
        normalized_model = model.strip().removeprefix("models/")
        normalized_base_url = base_url.strip().rstrip("/")
        if not normalized_key:
            raise ValueError("Gemini API 키는 비어 있을 수 없습니다.")
        if not normalized_model:
            raise ValueError("Gemini 모델명은 비어 있을 수 없습니다.")
        if not normalized_base_url.startswith("https://"):
            raise ValueError("Gemini base URL은 HTTPS 주소여야 합니다.")
        if timeout_seconds <= 0:
            raise ValueError("Gemini timeout은 0보다 커야 합니다.")
        if max_output_tokens < 1:
            raise ValueError("Gemini 출력 토큰 수는 1 이상이어야 합니다.")
        if max_session_cost_usd is not None and max_session_cost_usd <= 0:
            raise ValueError("Gemini 세션 비용 상한은 0보다 커야 합니다.")
        if (
            max_session_cost_usd is not None
            and normalized_model not in MODEL_PRICING_USD_PER_MILLION
        ):
            raise ValueError("비용 정보가 없는 Gemini 모델에는 상한을 적용할 수 없습니다.")

        self._api_key = normalized_key
        self.model_name = normalized_model
        self.base_url = normalized_base_url
        self.timeout_seconds = timeout_seconds
        self.max_output_tokens = max_output_tokens
        self.usage_manifest_path = usage_manifest_path
        self.max_session_cost_usd = max_session_cost_usd
        self._session_estimated_cost_usd = 0.0

    @property
    def session_estimated_cost_usd(self) -> float:
        return round(self._session_estimated_cost_usd, 8)

    def invoke(self, prompt: PromptBundle) -> LetterDraftData:
        self._ensure_session_budget(
            prompt,
            max_output_tokens=self.max_output_tokens,
        )
        request_payload = {
            "systemInstruction": {"parts": [{"text": prompt.system}]},
            "contents": [
                {
                    "role": "user",
                    "parts": [{"text": prompt.user}],
                }
            ],
            "generationConfig": {
                "maxOutputTokens": self.max_output_tokens,
                "thinkingConfig": {"thinkingLevel": "minimal"},
                "responseMimeType": "application/json",
                "responseJsonSchema": LETTER_DRAFT_SCHEMA,
            },
        }
        usage = self._empty_usage()
        try:
            response_payload = self._post_json(request_payload)
            usage = self._extract_usage(response_payload)
            parsed = json.loads(self._extract_text(response_payload))
            draft = parse_letter_draft(parsed, provider="Gemini")
        except Exception as error:
            self._record_usage(
                prompt,
                usage,
                request_kind="draft",
                success=False,
                error_type=type(error).__name__,
            )
            raise

        self._record_usage(
            prompt,
            usage,
            request_kind="draft",
            success=True,
        )
        return draft

    def classify_scope(
        self,
        sender_role: ContractPartyRole,
        purpose: str,
        facts: str,
    ) -> ScopeClassification:
        prompt = build_scope_prompt(sender_role, purpose, facts)
        self._ensure_session_budget(
            prompt,
            max_output_tokens=SCOPE_MAX_OUTPUT_TOKENS,
        )
        request_payload = {
            "systemInstruction": {"parts": [{"text": prompt.system}]},
            "contents": [
                {
                    "role": "user",
                    "parts": [{"text": prompt.user}],
                }
            ],
            "generationConfig": {
                "temperature": 0,
                "maxOutputTokens": SCOPE_MAX_OUTPUT_TOKENS,
                "thinkingConfig": {"thinkingLevel": "minimal"},
                "responseMimeType": "application/json",
                "responseJsonSchema": SCOPE_CLASSIFICATION_SCHEMA,
            },
        }
        usage = self._empty_usage()
        try:
            response_payload = self._post_json(request_payload)
            usage = self._extract_usage(response_payload)
            parsed = json.loads(self._extract_text(response_payload))
            classification = self._parse_scope_classification(parsed)
        except Exception as error:
            self._record_usage(
                prompt,
                usage,
                request_kind="scope",
                success=False,
                error_type=type(error).__name__,
            )
            raise

        self._record_usage(
            prompt,
            usage,
            request_kind="scope",
            success=True,
        )
        return classification

    def _post_json(self, payload: dict[str, Any]) -> dict[str, Any]:
        endpoint = (
            f"{self.base_url}/models/{quote(self.model_name, safe='-._')}:"
            "generateContent"
        )
        request = Request(
            endpoint,
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "x-goog-api-key": self._api_key,
            },
            method="POST",
        )
        try:
            with urlopen(request, timeout=self.timeout_seconds) as response:
                body = response.read().decode("utf-8")
        except HTTPError as error:
            raise RuntimeError(
                f"Gemini 내용증명 모델 호출 실패: HTTP {error.code}"
            ) from error
        except (URLError, TimeoutError) as error:
            raise RuntimeError("Gemini 내용증명 모델을 호출할 수 없습니다.") from error

        try:
            parsed = json.loads(body)
        except json.JSONDecodeError as error:
            raise RuntimeError("Gemini 응답을 해석할 수 없습니다.") from error
        if not isinstance(parsed, dict):
            raise RuntimeError("Gemini 응답 객체 형식이 올바르지 않습니다.")
        return parsed

    @staticmethod
    def _extract_text(response_payload: dict[str, Any]) -> str:
        candidates = response_payload.get("candidates") or []
        if not candidates:
            raise RuntimeError("Gemini 응답에 candidates가 없습니다.")
        content = candidates[0].get("content") or {}
        parts = content.get("parts") or []
        texts = [str(part.get("text")) for part in parts if part.get("text")]
        if not texts:
            raise RuntimeError("Gemini 응답에 text part가 없습니다.")
        return "\n".join(texts)

    @staticmethod
    def _extract_usage(response_payload: dict[str, Any]) -> dict[str, int]:
        usage = response_payload.get("usageMetadata") or {}
        input_tokens = int(usage.get("promptTokenCount") or 0)
        output_tokens = int(usage.get("candidatesTokenCount") or 0)
        total_tokens = int(usage.get("totalTokenCount") or 0)
        if not output_tokens and total_tokens >= input_tokens:
            output_tokens = total_tokens - input_tokens
        return {
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "total_tokens": total_tokens,
        }

    @staticmethod
    def _parse_scope_classification(value: Any) -> ScopeClassification:
        if not isinstance(value, dict) or set(value) != {
            "decision",
            "missing_fields",
        }:
            raise ValueError("Gemini 범위 분류 응답 필드가 스키마와 일치하지 않습니다.")
        try:
            decision = CertifiedLetterScopeDecision(value["decision"])
        except (TypeError, ValueError) as error:
            raise ValueError("Gemini 범위 분류 decision이 올바르지 않습니다.") from error
        missing_fields = value["missing_fields"]
        if (
            not isinstance(missing_fields, list)
            or len(missing_fields) > 3
            or len(set(missing_fields)) != len(missing_fields)
            or any(
                item not in {"sender_role", "purpose", "facts"}
                for item in missing_fields
            )
        ):
            raise ValueError("Gemini 범위 분류 missing_fields가 올바르지 않습니다.")
        if decision is CertifiedLetterScopeDecision.NEEDS_INFORMATION:
            if not missing_fields:
                raise ValueError("needs_information에는 누락 필드가 필요합니다.")
        elif missing_fields:
            raise ValueError("범위 판정과 누락 필드가 일치하지 않습니다.")
        return ScopeClassification(
            decision=decision,
            missing_fields=tuple(missing_fields),
        )

    def _record_usage(
        self,
        prompt: PromptBundle,
        usage: dict[str, int],
        *,
        request_kind: str,
        success: bool,
        error_type: str | None = None,
    ) -> None:
        estimated_cost = self._estimated_cost(usage)
        self._session_estimated_cost_usd += estimated_cost
        if self.usage_manifest_path is None:
            return
        record: dict[str, str | int | float | bool] = {
            "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "provider": "gemini",
            "model": self.model_name,
            "prompt_version": prompt.version,
            "request_kind": request_kind,
            "success": success,
            "input_tokens": usage["input_tokens"],
            "output_tokens": usage["output_tokens"],
            "total_tokens": usage["total_tokens"],
            "estimated_cost_usd": round(estimated_cost, 8),
            "retry_count": 0,
        }
        if error_type:
            record["error_type"] = error_type
        with _USAGE_LOCK:
            self.usage_manifest_path.parent.mkdir(parents=True, exist_ok=True)
            with self.usage_manifest_path.open("a", encoding="utf-8") as file:
                file.write(json.dumps(record, ensure_ascii=False) + "\n")

    def _ensure_session_budget(
        self,
        prompt: PromptBundle,
        *,
        max_output_tokens: int,
    ) -> None:
        if self.max_session_cost_usd is None:
            return
        input_price, output_price = MODEL_PRICING_USD_PER_MILLION[self.model_name]
        conservative_input_tokens = len(
            f"{prompt.system}\n{prompt.user}".encode("utf-8")
        ) + 1024
        conservative_next_cost = (
            conservative_input_tokens * input_price
            + max_output_tokens * output_price
        ) / 1_000_000
        if (
            self._session_estimated_cost_usd + conservative_next_cost
            > self.max_session_cost_usd
        ):
            raise RuntimeError("Gemini 내용증명 평가 세션 비용 상한을 초과할 수 있습니다.")

    def _estimated_cost(self, usage: dict[str, int]) -> float:
        input_price, output_price = MODEL_PRICING_USD_PER_MILLION.get(
            self.model_name,
            (0.0, 0.0),
        )
        return (
            usage["input_tokens"] * input_price
            + usage["output_tokens"] * output_price
        ) / 1_000_000

    @staticmethod
    def _empty_usage() -> dict[str, int]:
        return {"input_tokens": 0, "output_tokens": 0, "total_tokens": 0}
