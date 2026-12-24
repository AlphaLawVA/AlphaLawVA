# test_document_ai_extractor.py
"""
Description: Google OCR 좌표 어댑터와 불일치 검증 및 평가의 회귀 테스트.
Author: ooheunsu
Date: 2026-10-05
Before:
    - 외부 호출 없는 추출기와 평가기가 구현됨.
After:
    - 숫자 오류 은폐, 날짜 이동, 특약 연결 회귀를 검사함.
"""

import unittest

from ml.document_processing.contracts.document_ai_extractor import (
    Line,
    dated_groups,
    dates,
    extract_document_ai,
    korean_amount,
    load_lines,
    money,
    lease_disclosures,
    special_terms,
    validate_amounts,
    brokers_from_lines,
    sale_articles,
)
from ml.evaluation.contracts.evaluate_document_ai import distance, evaluate


def _document(rows):
    """(페이지, 텍스트, (x0, y0, x1, y1)) 목록으로 Document AI 응답 모양의 문서를 만든다."""

    text = ""
    pages: dict[int, list] = {}
    for page, content, (x0, y0, x1, y1) in rows:
        start = len(text)
        text += content
        pages.setdefault(page, []).append(
            {
                "layout": {
                    "textAnchor": {
                        "textSegments": [{"startIndex": str(start), "endIndex": str(len(text))}]
                    },
                    "boundingPoly": {
                        "normalizedVertices": [
                            {"x": x0, "y": y0},
                            {"x": x1, "y": y0},
                            {"x": x1, "y": y1},
                            {"x": x0, "y": y1},
                        ]
                    },
                }
            }
        )
        text += "\n"
    return {
        "text": text,
        "pages": [
            {"dimension": {"width": 1, "height": 1}, "lines": pages[number]}
            for number in sorted(pages)
        ],
    }


class DocumentAiExtractorTests(unittest.TestCase):
    def test_anchor_segments_and_pixel_fallback(self):
        doc = {
            "text": "abcDEF",
            "pages": [
                {
                    "dimension": {"width": 100, "height": 200},
                    "lines": [
                        {
                            "layout": {
                                "textAnchor": {
                                    "textSegments": [
                                        {"endIndex": "3"},
                                        {"startIndex": "3", "endIndex": "6"},
                                    ]
                                },
                                "boundingPoly": {
                                    "vertices": [{"x": 10, "y": 20}, {"x": 50, "y": 40}]
                                },
                            }
                        }
                    ],
                }
            ],
        }
        line = load_lines(doc)[0]
        assert line.text == "abcDEF"
        assert line.box == (0.1, 0.1, 0.5, 0.2)

    def test_amount_conflict_not_corrected(self):
        warnings = []
        lines = [Line("보증금 금 이억2천만 원정(₩250,000,000)", 1, (0, 0, 1, 0.1))]
        result = money(lines, "보증금", warnings)
        assert result["value"] == 250000000
        assert result["status"] == "low_confidence"
        assert warnings[0].startswith("money_conflict")
        assert korean_amount("삼억팔천") == 300008000
        assert korean_amount("이안") is None

    def test_sum_warns_without_repair(self):
        result = {
            "warnings": [],
            "payment": {
                "sale_price": {"value": 100},
                "down_payment": {"value": 10},
                "remaining_balance": {"value": 20},
                "intermediate_payments": [],
            },
        }
        validate_amounts(result)
        assert result["warnings"]
        assert result["payment"]["remaining_balance"]["value"] == 20

    def test_dates_join_horizontal_fragments_and_reject_invalid(self):
        lines = [
            Line("2026년", 1, (0.1, 0.1, 0.2, 0.12)),
            Line("10월 20일", 1, (0.3, 0.102, 0.5, 0.122)),
        ]
        assert dates(lines) == ["2026-10-20"]
        assert dates([Line("2026년 2월 31일", 1, (0, 0, 1, 0.1))]) == []

    def test_dated_groups_keep_only_the_row_that_holds_each_date(self):
        lines = [
            Line("123456", 3, (0.1, 0.30, 0.5, 0.32)),
            Line("2026년", 3, (0.1, 0.50, 0.2, 0.52)),
            Line("11월 3일", 3, (0.3, 0.502, 0.5, 0.522)),
            Line("1234567", 3, (0.1, 0.70, 0.5, 0.72)),
            Line("2026년 12월 1일", 3, (0.1, 0.80, 0.5, 0.82)),
        ]

        groups = dated_groups(lines)

        assert [value for value, _ in groups] == ["2026-11-03", "2026-12-01"]
        assert [line.text for line in groups[0][1]] == ["2026년", "11월 3일"]
        assert [line.text for line in groups[1][1]] == ["2026년 12월 1일"]

    def test_contract_date_evidence_is_the_date_row_not_the_whole_page(self):
        # 서로 다른 줄의 숫자 6자리와 7자리가 한 문자열로 이어 붙으면 주민등록번호 모양이 되어
        # 추출 결과 전체가 거부되던 문제(전세 계약서 3페이지)의 회귀 테스트다.
        extraction = extract_document_ai(
            _document(
                [
                    (1, "서울특별시 강남구 테헤란로 1", (0.1, 0.1, 0.6, 0.12)),
                    (2, "특약사항", (0.1, 0.1, 0.4, 0.12)),
                    (3, "123456", (0.1, 0.30, 0.5, 0.32)),
                    (3, "1234567", (0.1, 0.40, 0.5, 0.42)),
                    (3, "2026년 11월 3일", (0.1, 0.50, 0.4, 0.52)),
                ]
            ),
            "jeonse",
        ).model_dump(mode="json")

        contract_date = extraction["contract_date"]
        assert contract_date["value"] == "2026-11-03"
        assert contract_date["raw_text"] == "2026년 11월 3일"
        assert contract_date["source"]["bounding_box"]["y_min"] == 0.5
        assert "123456" not in str(extraction)

    def test_unread_monthly_rent_row_stays_missing_instead_of_failing(self):
        document = _document(
            [
                (1, "제1조 보증금과 차임", (0.1, 0.30, 0.5, 0.32)),
                (1, "보증금 금 일천만원정(₩10,000,000)", (0.1, 0.35, 0.7, 0.37)),
                (1, "제2조 임대차기간", (0.1, 0.50, 0.5, 0.52)),
            ]
        )

        payment = extract_document_ai(document, "monthly_rent").payment

        self.assertEqual(payment.deposit.value, 10_000_000)
        for name in ("monthly_rent", "monthly_rent_payment_day", "payment_timing"):
            with self.subTest(name=name):
                self.assertIsNone(getattr(payment, name).value)
                self.assertEqual(getattr(payment, name).status, "missing")

    def test_read_monthly_rent_row_keeps_unspecified_payment_timing(self):
        document = _document(
            [
                (1, "제1조 보증금과 차임", (0.1, 0.30, 0.5, 0.32)),
                (1, "차임(월세) 금 오십만원정(₩500,000) 매월 5일", (0.1, 0.40, 0.8, 0.42)),
                (1, "제2조 임대차기간", (0.1, 0.50, 0.5, 0.52)),
            ]
        )

        payment = extract_document_ai(document, "monthly_rent").payment

        self.assertEqual(payment.monthly_rent.value, 500_000)
        self.assertEqual(payment.monthly_rent_payment_day.value, "매월 5일")
        self.assertEqual(payment.payment_timing.value, "unspecified")

    def test_sale_number_and_body_share_row(self):
        lines = [
            Line("제7조", 3, (0, 0.1, 0.5, 0.12)),
            Line("내용이다.", 3, (0.2, 0.2, 0.8, 0.22)),
            Line("①", 3, (0.1, 0.205, 0.15, 0.225)),
            Line("2026년 10월 10일", 3, (0.1, 0.3, 0.8, 0.32)),
        ]
        result = special_terms(lines, True, [])
        assert len(result) == 1
        assert result[0]["original_text"] == "내용이다."

    def test_scalar_decimal_never_normalized_away(self):
        gold = {
            "property": {
                "building_area_m2": {"value": 58.32, "status": "user_confirmed"}
            },
            "special_terms": [],
        }
        pred = {
            "property": {
                "building_area_m2": {"value": 5832, "status": "low_confidence"}
            },
            "special_terms": [],
        }
        result = evaluate(gold, pred)
        assert result["exact_count"] == 0
        assert distance("abc", "ac") == 1

    def test_missing_clause_stays_missing(self):
        gold = {"special_terms": [{"item_order": 1, "original_text": "원문"}]}
        result = evaluate(gold, {"special_terms": []})
        assert result["special_terms"][0]["cer"] == 1

    def test_two_column_clause_uses_tokens_without_rewriting(self):
        lines = [
            Line("1. 왼쪽.", 3, (0.1, 0.1, 0.4, 0.12)),
            Line("2. 오른쪽", 3, (0.7, 0.1, 0.9, 0.12)),
            Line("마침. 계속.", 3, (0.1, 0.13, 0.9, 0.15)),
            Line("본 계약을 증명", 3, (0.1, 0.2, 0.9, 0.22)),
        ]
        tokens = [
            Line("마침.", 3, (0.1, 0.13, 0.4, 0.15)),
            Line("계속.", 3, (0.7, 0.13, 0.9, 0.15)),
        ]
        result = special_terms(lines, False, [], tokens)
        assert [item["original_text"] for item in result] == [
            "왼쪽. 마침.",
            "오른쪽 계속.",
        ]

    def test_unreadable_number_between_neighbors_is_preserved_as_candidate(self):
        warnings = []
        lines = [
            Line("4. 앞 문장.", 3, (0.1, 0.1, 0.4, 0.12)),
            Line("동. 판독불가 문장.", 3, (0.1, 0.13, 0.4, 0.15)),
            Line("6. 뒤 문장.", 3, (0.1, 0.16, 0.4, 0.18)),
            Line("본 계약을 증명", 3, (0.1, 0.2, 0.9, 0.22)),
        ]
        result = special_terms(lines, False, warnings)
        assert [item["item_order"] for item in result] == [4, 5, 6]
        assert result[1]["original_text"] == "동. 판독불가 문장."
        assert result[1]["confidence"] == 0.0
        assert any("5번 후보" in text for text in warnings)

    def test_broker_registration_preserves_missing_digit(self):
        lines = [
            Line("테스트 공인중개사사무소", 3, (0.2, 0.3, 0.4, 0.32)),
            Line("가상-지역-2026-00전화", 3, (0.2, 0.35, 0.4, 0.37)),
        ]
        result = brokers_from_lines(lines)
        assert result[0]["office_registration_number"]["value"] == "가상-지역-2026-00"
        assert "signature_present" not in result[0]

    def test_duplicate_broker_registration_uses_complete_matching_copy(self):
        lines = [
            Line("테스트 공인중개사사무소", 3, (0.1, 0.3, 0.4, 0.32)),
            Line("가상-지역-2026-00전화", 3, (0.1, 0.35, 0.4, 0.37)),
            Line("테스트 공인중개사사무소", 3, (0.6, 0.3, 0.9, 0.32)),
            Line("가상-지역-2026-001", 3, (0.6, 0.35, 0.9, 0.37)),
        ]
        result = brokers_from_lines(lines)
        assert [
            item["office_registration_number"]["value"] for item in result
        ] == ["가상-지역-2026-001", "가상-지역-2026-001"]
        assert result[0]["office_registration_number"]["status"] == "ambiguous"

    def test_broker_registration_restores_only_expected_separator(self):
        lines = [
            Line("테스트 공인중개사사무소", 3, (0.2, 0.3, 0.4, 0.32)),
            Line("가상관악-2026-002", 3, (0.2, 0.35, 0.4, 0.37)),
        ]
        result = brokers_from_lines(lines)
        registration = result[0]["office_registration_number"]
        assert registration["value"] == "가상-관악-2026-002"
        assert registration["status"] == "ambiguous"

    def test_lease_disclosures_require_visible_selection(self):
        lines = [
            Line("미납 국세·지방세", 1, (0.1, 0.3, 0.3, 0.32)),
            Line("✔없음", 1, (0.05, 0.335, 0.11, 0.35)),
            Line("선순위 확정일자 현황", 1, (0.4, 0.3, 0.62, 0.32)),
            Line("해당 없음", 1, (0.4, 0.335, 0.47, 0.35)),
        ]
        result = lease_disclosures(lines)
        assert result["tax_arrears"]["value"] == "없음"
        assert result["senior_deposit_status"]["value"] == "해당 없음"

        lines[1] = Line("없음", 1, (0.05, 0.335, 0.11, 0.35))
        ambiguous = lease_disclosures(lines)["tax_arrears"]
        assert ambiguous["value"] is None
        assert ambiguous["status"] == "ambiguous"

    def test_signature_is_excluded_from_ocr_accuracy(self):
        gold = {
            "contract_type": {"value": "jeonse", "status": "user_confirmed"},
            "brokers": [
                {
                    "signature_present": {
                        "value": False,
                        "status": "user_confirmed",
                    }
                }
            ],
            "special_terms": [],
        }
        result = evaluate(gold, {"brokers": [{}], "special_terms": []})
        assert result["field_count"] == 0
        signature = next(
            item for item in result["fields"] if item["path"].endswith("signature_present")
        )
        assert signature["evaluated"] is False

    def test_articles_preserve_verbatim_text(self):
        lines = [
            Line("제4조(하자)", 2, (0.1, 0.1, 0.4, 0.12)),
            Line("[따로 정하는 기간] 6개월 분견", 2, (0.1, 0.2, 0.8, 0.22)),
        ]
        assert sale_articles(lines)[0]["original_text"] == "6개월 분견"

    def test_full_width_clause_above_columns_is_not_split(self):
        lines = [
            Line("1. 전체 폭 문장.", 3, (0.1, 0.04, 0.9, 0.06)),
            Line("2. 왼쪽", 3, (0.1, 0.1, 0.4, 0.12)),
            Line("3. 오른쪽", 3, (0.7, 0.1, 0.9, 0.12)),
            Line("본 계약을 증명", 3, (0.1, 0.2, 0.9, 0.22)),
        ]
        tokens = [
            Line("1. 전체 폭", 3, (0.1, 0.04, 0.6, 0.06)),
            Line("문장.", 3, (0.7, 0.04, 0.9, 0.06)),
        ]
        result = special_terms(lines, False, [], tokens)
        assert result[0]["original_text"] == "전체 폭 문장."
