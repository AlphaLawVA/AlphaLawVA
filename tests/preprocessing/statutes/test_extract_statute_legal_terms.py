# test_extract_statute_legal_terms.py
"""
Description: 법령 용어 후보의 출처·빈도·공식 정의가 계층형 원문과
일치하고 JSONL로 손실 없이 저장되는지 테스트한다.
Author: ooheunsu
Date: 2026-09-27
Before:
    - 법령 용어 후보 추출기와 출력 스키마가 작성된 상태.

After:
    - 용어 집계와 출처 추적의 주요 규칙을 자동 검증 가능.
"""

import json
import tempfile
import unittest
from dataclasses import dataclass
from pathlib import Path

from jsonschema import Draft202012Validator

from ml.preprocessing.statutes.extract_statute_legal_terms import (
    extract_terms,
    process_directory,
)


@dataclass(frozen=True)
class FakeToken:
    form: str
    tag: str
    start: int
    len: int


class LegalTermTokenizer:
    TERMS = ("임차권등기명령", "보증금반환청구", "대항력")

    def tokenize(self, text: str) -> list[FakeToken]:
        tokens: list[FakeToken] = []
        for term in self.TERMS:
            start = 0
            while True:
                index = text.find(term, start)
                if index < 0:
                    break
                tokens.append(FakeToken(term, "NNG", index, len(term)))
                start = index + len(term)
        return sorted(tokens, key=lambda token: token.start)


class ContextPrefixTokenizer:
    def tokenize(self, text: str) -> list[FakeToken]:
        forms = ("경우", "원심법원")
        return [
            FakeToken(form, "NNG", text.index(form), len(form))
            for form in forms
            if form in text
        ]


class GenericMiddleTokenizer:
    def tokenize(self, text: str) -> list[FakeToken]:
        forms = ("자료", "중", "임대차계약")
        return [
            FakeToken(form, "NNG", text.index(form), len(form))
            for form in forms
            if form in text
        ]


def text(value: str | None) -> dict:
    return {"raw_text": value, "normalized_text": value}


def article(
    law_id: str,
    article_no: str,
    title: str,
    article_text: str,
    paragraphs: list[dict] | None = None,
) -> dict:
    return {
        "node_id": f"law:{law_id}:article:{article_no.zfill(4)}",
        "order": int(article_no),
        "label": f"제{int(article_no)}조",
        "title": title,
        "text": text(article_text),
        "paragraphs": paragraphs or [],
    }


def paragraph(law_id: str, article_no: str, order: int, value: str) -> dict:
    return {
        "node_id": f"law:{law_id}:paragraph:{article_no.zfill(4)}:{order:04d}",
        "order": order,
        "text": text(value),
        "subparagraphs": [],
    }


def document(law_id: str, law_name: str, articles: list[dict]) -> dict:
    return {
        "law": {
            "law_id": law_id,
            "name": {"ko": law_name},
            "articles": articles,
        }
    }


class ExtractStatuteLegalTermsTests(unittest.TestCase):
    def setUp(self):
        self.tokenizer = LegalTermTokenizer()

    def test_counts_distinct_laws_articles_and_source_nodes(self):
        first = document(
            "001248",
            "주택임대차보호법",
            [
                article(
                    "001248",
                    "3",
                    "임차권등기명령",
                    "제3조(임차권등기명령)",
                    [
                        paragraph(
                            "001248",
                            "3",
                            1,
                            "임차권등기명령을 신청한다.",
                        ),
                        paragraph(
                            "001248",
                            "3",
                            2,
                            "임차권등기명령의 효력이 발생한다.",
                        ),
                    ],
                )
            ],
        )
        second = document(
            "009999",
            "표본법",
            [
                article(
                    "009999",
                    "5",
                    "신청",
                    "제5조(신청) 임차권등기명령을 신청할 수 있다.",
                )
            ],
        )

        terms = extract_terms([first, second], self.tokenizer)
        entry = next(item for item in terms if item["term"] == "임차권등기명령")

        self.assertEqual(entry["document_count"], 2)
        self.assertEqual(entry["article_count"], 2)
        self.assertEqual(entry["occurrence_count"], 4)
        self.assertEqual(len(entry["sources"]), 4)
        self.assertEqual(
            sum(source["occurrence_count"] for source in entry["sources"]),
            4,
        )
        self.assertEqual(
            entry["extraction_method"],
            ["article_title", "legal_compound_rule"],
        )

    def test_preserves_multiple_official_definitions(self):
        documents = [
            document(
                "000001",
                "첫번째법",
                [
                    article(
                        "000001",
                        "2",
                        "정의",
                        '제2조(정의) "대항력"이란 제3자에게 권리를 주장하는 효력이다.',
                    )
                ],
            ),
            document(
                "000002",
                "두번째법",
                [
                    article(
                        "000002",
                        "2",
                        "정의",
                        '제2조(정의) "대항력"이란 거래 상대방에게 주장하는 효력이다.',
                    )
                ],
            ),
        ]

        terms = extract_terms(documents, self.tokenizer)
        entry = next(item for item in terms if item["term"] == "대항력")

        self.assertEqual(entry["document_count"], 2)
        self.assertEqual(len(entry["official_definitions"]), 2)
        self.assertEqual(
            {item["law_name"] for item in entry["official_definitions"]},
            {"첫번째법", "두번째법"},
        )
        self.assertTrue(
            all(
                definition["definition"].startswith("제2조(정의)")
                for definition in entry["official_definitions"]
            )
        )

    def test_preserves_explicit_definition_outside_definition_article(self):
        sample = document(
            "000001",
            "첫번째법",
            [
                article(
                    "000001",
                    "8",
                    "적용 특례",
                    '제8조(적용 특례) "대항력"이란 제3자에게 주장할 수 있는 효력을 말한다.',
                )
            ],
        )

        terms = extract_terms([sample], self.tokenizer)
        entry = next(item for item in terms if item["term"] == "대항력")

        self.assertEqual(len(entry["official_definitions"]), 1)
        self.assertEqual(entry["official_definitions"][0]["article"], "제8조")

    def test_excludes_law_names_and_generic_article_titles(self):
        sample = document(
            "001248",
            "주택임대차보호법",
            [
                article(
                    "001248",
                    "1",
                    "목적",
                    "제1조(목적) 주택임대차보호법의 목적을 정한다.",
                )
            ],
        )

        terms = extract_terms([sample], self.tokenizer)
        values = {item["term"] for item in terms}

        self.assertNotIn("목적", values)
        self.assertNotIn("주택임대차보호법", values)

    def test_removes_context_prefix_from_legal_compound(self):
        sample = document(
            "001248",
            "주택임대차보호법",
            [
                article(
                    "001248",
                    "4",
                    "관할",
                    "제4조 해당하는 경우 원심법원에 신청한다.",
                )
            ],
        )

        terms = extract_terms([sample], ContextPrefixTokenizer())
        values = {item["term"] for item in terms}

        self.assertIn("원심법원", values)
        self.assertNotIn("경우 원심법원", values)

    def test_excludes_sentence_shaped_official_definition_label(self):
        sample = document(
            "001248",
            "주택임대차보호법",
            [
                article(
                    "001248",
                    "2",
                    "정의",
                    '제2조(정의) "임대주택 면적을 증축하는 등 대통령령으로 정하는 사항"이란 별표의 기준을 말한다.',
                )
            ],
        )

        terms = extract_terms([sample], self.tokenizer)
        values = {item["term"] for item in terms}

        self.assertNotIn(
            "임대주택 면적을 증축하는 등 대통령령으로 정하는 사항",
            values,
        )

    def test_trims_generic_word_inside_compound_candidate(self):
        sample = document(
            "001248",
            "주택임대차보호법",
            [
                article(
                    "001248",
                    "5",
                    "자료",
                    "제5조 제출 자료 중 임대차계약을 확인한다.",
                )
            ],
        )

        terms = extract_terms([sample], GenericMiddleTokenizer())
        values = {item["term"] for item in terms}

        self.assertIn("임대차계약", values)
        self.assertNotIn("자료 중 임대차계약", values)

    def test_excludes_general_standalone_action(self):
        sample = document(
            "001248",
            "주택임대차보호법",
            [
                article(
                    "001248",
                    "6",
                    "신청",
                    "제6조(신청) 신청한다.",
                )
            ],
        )

        terms = extract_terms([sample], self.tokenizer)

        self.assertNotIn("신청", {item["term"] for item in terms})

    def test_excludes_named_regional_court_but_keeps_generic_court(self):
        class CourtTokenizer:
            def tokenize(self, value: str) -> list[FakeToken]:
                forms = ("인천지방법원", "가정법원")
                return [
                    FakeToken(form, "NNG", value.index(form), len(form))
                    for form in forms
                    if form in value
                ]

        sample = document(
            "001248",
            "주택임대차보호법",
            [
                article(
                    "001248",
                    "7",
                    "관할",
                    "제7조 인천지방법원과 가정법원이 처리한다.",
                )
            ],
        )

        terms = extract_terms([sample], CourtTokenizer())
        values = {item["term"] for item in terms}

        self.assertNotIn("인천지방법원", values)
        self.assertIn("가정법원", values)

    def test_process_directory_writes_utf8_jsonl_and_manifest(self):
        sample = document(
            "001248",
            "주택임대차보호법",
            [
                article(
                    "001248",
                    "3",
                    "대항력",
                    "제3조(대항력) 임차인은 대항력을 취득한다.",
                )
            ],
        )

        with tempfile.TemporaryDirectory() as temporary_dir:
            root = Path(temporary_dir)
            input_dir = root / "input"
            input_dir.mkdir()
            (input_dir / "001248.json").write_text(
                json.dumps(sample, ensure_ascii=False),
                encoding="utf-8",
            )
            output_path = root / "terms.jsonl"
            manifest_path = root / "manifest.json"

            manifest = process_directory(
                input_dir,
                output_path,
                manifest_path,
                self.tokenizer,
            )

            rows = [
                json.loads(line)
                for line in output_path.read_text(encoding="utf-8").splitlines()
            ]
            saved_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            self.assertEqual(manifest["law_count"], 1)
            self.assertEqual(saved_manifest["term_count"], len(rows))
            self.assertEqual(rows[0]["term"], "대항력")
            self.assertEqual(saved_manifest["validation"]["missing_source_count"], 0)

            schema_path = (
                Path(__file__).parents[3]
                / "ml/preprocessing/statutes/schema/statute_legal_term_schema_v01.json"
            )
            schema = json.loads(schema_path.read_text(encoding="utf-8"))
            Draft202012Validator(schema).validate(rows[0])


if __name__ == "__main__":
    unittest.main()
