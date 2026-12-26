# draft_format.py
"""
Description: 내용증명 초안의 출력 형식과 그 형식을 검사하는 코드를 한곳에 둔다.
초안 형식이 바뀌면 이 파일만 고치면 된다.
Author: ooheunsu
Date: 2026-12-26
Before:
    - Gemini와 OpenAI 모델 파일이 같은 응답 검사 코드를 따로 갖고 있는 상태.
After:
    - 세 모델(Gemini, OpenAI, Claude)이 같은 형식과 검사 함수를 함께 사용함.
"""

from __future__ import annotations

from typing import Any

from ml.agent.certified_letter.state import DraftPartyData, LetterDraftData


PARTY_SCHEMA = {
    "type": "object",
    "properties": {
        "name": {"type": "string", "description": "계약 입력에 있는 당사자 이름"},
        "address": {
            "type": ["string", "null"],
            "description": "계약 입력에 있는 송달 주소 또는 null",
        },
        "detail_address": {
            "type": ["string", "null"],
            "description": "계약 입력에 있는 상세 주소 또는 null",
        },
    },
    "required": ["name", "address", "detail_address"],
    "additionalProperties": False,
}

LETTER_DRAFT_SCHEMA = {
    "type": "object",
    "properties": {
        "title": {
            "type": "string",
            "description": "내용증명 문서 제목",
        },
        "sender": PARTY_SCHEMA,
        "recipient": PARTY_SCHEMA,
        "body": {
            "type": "string",
            "description": "문단 구분을 보존한 내용증명 본문",
        },
        "strategy_summary": {
            "type": "string",
            "description": "사용자의 목적과 확인된 사실을 초안에 어떻게 반영했는지 설명하는 2~3문장의 작성 방향",
        },
        "follow_up_actions": {
            "type": "array",
            "items": {"type": "string"},
            "minItems": 3,
            "maxItems": 3,
            "description": "발송 전 확인, 발송 및 기록 보관, 기한 경과 후 대응 순서의 내용 3개",
        },
        "used_statute_source_ids": {
            "type": "array",
            "items": {"type": "string"},
            "minItems": 0,
            "maxItems": 3,
            "description": "내용증명 본문 작성에 실제로 사용한 statute_evidence의 source_id",
        },
    },
    "required": [
        "title",
        "sender",
        "recipient",
        "body",
        "strategy_summary",
        "follow_up_actions",
        "used_statute_source_ids",
    ],
    "additionalProperties": False,
}


def parse_letter_draft(value: Any, *, provider: str) -> LetterDraftData:
    """모델 응답을 검사해 초안으로 바꾼다. 형식이 틀리면 provider 이름을 붙여 알린다."""

    try:
        return _parse_draft(value)
    except ValueError as error:
        raise ValueError(f"{provider} {error}") from error


def _parse_draft(value: Any) -> LetterDraftData:
    if not isinstance(value, dict):
        raise ValueError("내용증명 응답은 객체여야 합니다.")
    expected_keys = {
        "title",
        "sender",
        "recipient",
        "body",
        "strategy_summary",
        "follow_up_actions",
        "used_statute_source_ids",
    }
    if set(value) != expected_keys:
        raise ValueError("내용증명 응답 필드가 스키마와 일치하지 않습니다.")
    return LetterDraftData(
        title=_required_text(value["title"], "title", maximum=200),
        sender=_parse_party(value["sender"], "sender"),
        recipient=_parse_party(value["recipient"], "recipient"),
        body=_required_text(value["body"], "body", maximum=12_000),
        strategy_summary=_required_text(
            value["strategy_summary"],
            "strategy_summary",
            maximum=2_000,
        ),
        follow_up_actions=_string_tuple(
            value["follow_up_actions"],
            "follow_up_actions",
        ),
        used_statute_source_ids=_source_id_tuple(value["used_statute_source_ids"]),
    )


def _source_id_tuple(value: Any) -> tuple[str, ...]:
    source_ids = _string_tuple(value, "used_statute_source_ids")
    if len(source_ids) > 3 or len(set(source_ids)) != len(source_ids):
        raise ValueError("used_statute_source_ids가 올바르지 않습니다.")
    return source_ids


def _parse_party(value: Any, field: str) -> DraftPartyData:
    if not isinstance(value, dict) or set(value) != {
        "name",
        "address",
        "detail_address",
    }:
        raise ValueError(f"{field} 필드가 올바르지 않습니다.")
    detail_address = value["detail_address"]
    if detail_address is not None:
        detail_address = _required_text(
            detail_address,
            f"{field}.detail_address",
            maximum=300,
        )
    address = value["address"]
    if address is not None:
        address = _required_text(address, f"{field}.address", maximum=300)
    return DraftPartyData(
        name=_required_text(value["name"], f"{field}.name", maximum=100),
        address=address,
        detail_address=detail_address,
    )


def _string_tuple(value: Any, field: str) -> tuple[str, ...]:
    if not isinstance(value, list) or len(value) > 8:
        raise ValueError(f"{field} 필드가 올바르지 않습니다.")
    return tuple(_required_text(item, field, maximum=500) for item in value)


def _required_text(value: Any, field: str, *, maximum: int) -> str:
    if not isinstance(value, str):
        raise ValueError(f"{field} 필드는 문자열이어야 합니다.")
    normalized = value.strip()
    if not normalized or len(normalized) > maximum:
        raise ValueError(f"{field} 필드 길이가 올바르지 않습니다.")
    return normalized
