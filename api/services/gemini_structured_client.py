# gemini_structured_client.py
"""
Description: Gemini 구조화 출력 호출에 공통으로 필요한 설정 검증, 요청 전송, 응답 해석과
사용량 기록을 제공한다. 프롬프트와 결과 검증은 각 기능 파일이 맡는다.
Author: ooheunsu
Date: 2026-12-25
Before:
    - 계약서 검토, 특약 생성, 특약 범위 분류 파일에 같은 호출 코드가 복사되어 있던 상태.
After:
    - 세 기능이 GeminiStructuredClient를 상속해 같은 호출 코드를 함께 씀.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock
from typing import Any, ClassVar
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen


DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"
DEFAULT_GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta"
# 모델별 100만 토큰당 (입력, 출력) 가격이다.
MODEL_PRICING_USD_PER_MILLION = {
    "gemini-2.5-flash-lite": (0.10, 0.40),
    "gemini-3.5-flash-lite": (0.30, 2.50),
    "gpt-6.1-terra": (1.00, 5.00),
}

_MANIFEST_LOCK = Lock()


class GeminiStructuredClient:
    """기능별 분석기와 생성기가 상속하는 Gemini 호출 공통 부분이다."""

    # 기능마다 다른 값이라 하위 클래스가 정한다.
    _purpose: ClassVar[str]  # 연결 실패 문구에 들어갈 기능 이름
    _prompt_version: ClassVar[str]
    _usage_extra: ClassVar[dict[str, Any]] = {}  # 사용량 기록에 더 남길 항목

    _provider = "gemini"

    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        base_url: str,
        timeout_seconds: float,
        max_output_tokens: int,
        usage_manifest_path: Path | None,
        transport: Any | None = None,
    ) -> None:
        self._api_key = api_key.strip()
        self._model_name = model.strip().removeprefix("models/")
        self._base_url = base_url.strip().rstrip("/")
        self._timeout_seconds = timeout_seconds
        self._max_output_tokens = max_output_tokens
        self._usage_manifest_path = usage_manifest_path
        if not self._api_key:
            raise ValueError("Gemini API 키는 비어 있을 수 없습니다.")
        if not self._model_name:
            raise ValueError("Gemini 모델명은 비어 있을 수 없습니다.")
        if not self._base_url.startswith("https://"):
            raise ValueError("Gemini base URL은 HTTPS 주소여야 합니다.")
        if self._timeout_seconds <= 0 or self._max_output_tokens < 1:
            raise ValueError("Gemini 실행 제한값이 올바르지 않습니다.")
        # 다른 제공자(OpenAI 등) 전송 객체를 받으면 호출만 그쪽으로 보내고 나머지 검증·정규화는 그대로 쓴다.
        if transport is not None:
            self._post_json = transport._post_json
            self._thinking_config = transport._thinking_config
            self._provider = "openai"

    def _build_request(
        self,
        *,
        system_prompt: str,
        payload: dict[str, Any],
        output_schema: dict[str, Any],
    ) -> dict[str, Any]:
        return {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": [
                {
                    "role": "user",
                    "parts": [
                        {"text": json.dumps(payload, ensure_ascii=False, indent=2)}
                    ],
                }
            ],
            "generationConfig": {
                "temperature": 0,
                "maxOutputTokens": self._max_output_tokens,
                "thinkingConfig": self._thinking_config(),
                "responseMimeType": "application/json",
                "responseJsonSchema": output_schema,
            },
        }

    def _post_json(self, payload: dict[str, Any]) -> dict[str, Any]:
        endpoint = (
            f"{self._base_url}/models/{quote(self._model_name, safe='-._')}:"
            "generateContent"
        )
        request = Request(
            endpoint,
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={"Content-Type": "application/json", "x-goog-api-key": self._api_key},
            method="POST",
        )
        try:
            with urlopen(request, timeout=self._timeout_seconds) as response:
                body = response.read().decode("utf-8")
        except HTTPError as error:
            raise RuntimeError(f"Gemini 호출 실패: HTTP {error.code}") from error
        except (URLError, TimeoutError) as error:
            raise RuntimeError(f"Gemini {self._purpose} 모델을 호출할 수 없습니다.") from error
        parsed = json.loads(body)
        if not isinstance(parsed, dict):
            raise RuntimeError("Gemini 응답 객체 형식이 올바르지 않습니다.")
        return parsed

    def _thinking_config(self) -> dict[str, int | str]:
        if self._model_name.startswith("gemini-2.5-"):
            return {"thinkingBudget": 0}
        return {"thinkingLevel": "minimal"}

    @staticmethod
    def _extract_text(response: dict[str, Any]) -> str:
        candidates = response.get("candidates") or []
        parts = (candidates[0].get("content") or {}).get("parts") if candidates else []
        texts = [str(part.get("text")) for part in parts or [] if part.get("text")]
        if not texts:
            raise RuntimeError("Gemini 응답에 text part가 없습니다.")
        return "\n".join(texts)

    @staticmethod
    def _extract_usage(response: dict[str, Any]) -> dict[str, int]:
        usage = response.get("usageMetadata") or {}
        input_tokens = int(usage.get("promptTokenCount") or 0)
        output_tokens = int(usage.get("candidatesTokenCount") or 0)
        total_tokens = int(usage.get("totalTokenCount") or 0)
        return {
            "input_tokens": input_tokens,
            "output_tokens": output_tokens or max(total_tokens - input_tokens, 0),
            "total_tokens": total_tokens,
        }

    def _record_usage(
        self,
        usage: dict[str, int],
        *,
        success: bool,
        error_type: str | None = None,
        error_message: str | None = None,
    ) -> None:
        if self._usage_manifest_path is None:
            return
        input_price, output_price = MODEL_PRICING_USD_PER_MILLION.get(
            self._model_name, (0.0, 0.0)
        )
        record = {
            "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "provider": self._provider,
            "model": self._model_name,
            "prompt_version": self._prompt_version,
            "success": success,
            **usage,
            "estimated_cost_usd": round(
                (usage["input_tokens"] * input_price + usage["output_tokens"] * output_price)
                / 1_000_000,
                8,
            ),
            **self._usage_extra,
        }
        if error_type:
            record["error_type"] = error_type
        if error_message:
            record["error_message"] = error_message
        with _MANIFEST_LOCK:
            self._usage_manifest_path.parent.mkdir(parents=True, exist_ok=True)
            with self._usage_manifest_path.open("a", encoding="utf-8") as file:
                file.write(json.dumps(record, ensure_ascii=False) + "\n")

    @staticmethod
    def _empty_usage() -> dict[str, int]:
        return {"input_tokens": 0, "output_tokens": 0, "total_tokens": 0}
