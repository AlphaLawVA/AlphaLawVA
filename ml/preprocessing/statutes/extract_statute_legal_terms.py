# extract_statute_legal_terms.py
"""
Description: 계층형 법령 JSON에서 법률용어 후보와 공식 정의를 규칙 기반으로
추출하고, 용어별 빈도와 원문 출처를 UTF-8 JSONL로 저장한다.
Author: ooheunsu
Date: 2026-09-27
Before:
    - 법령별 JSON에 조·항·호·목 원문과 node_id가 보존된 상태.

After:
    - 법률용어 후보 JSONL과 추출 통계 manifest가 생성.
"""

import argparse
import json
import re
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Protocol

from ml.data_collection.statutes.law_api_common import (
    PROJECT_ROOT,
    read_json,
    write_json,
)


DEFAULT_INPUT_DIR = PROJECT_ROOT / "data/statutes/filtered_hierarchical_jsons"
DEFAULT_OUTPUT = (
    PROJECT_ROOT / "data/statutes/reports/statute_legal_terms_v01.jsonl"
)
DEFAULT_MANIFEST = (
    PROJECT_ROOT / "data/statutes/manifests/statute_legal_terms_v01.json"
)
SCHEMA_VERSION = "0.1"

DEFINITION_PATTERN = re.compile(
    r'["“](?P<term>[가-힣A-Za-z][^"”\n]{0,49})["”]\s*(?:이란|란)'
)
SENTENCE_BOUNDARY_PATTERN = re.compile(r"(?<=[다함됨음임.])\s+(?=[①-⑳0-9가-힣])")
LAW_REFERENCE_PATTERN = re.compile(r"「[^」]+」")
LEADING_LABEL_PATTERN = re.compile(r"^(?:제\d+조(?:의\d+)?(?:제\d+항)?|[①-⑳]|\d+의?\d*\.|[가-힣]\.)\s*")

NOUN_TAG_PREFIXES = ("NN",)
NOUN_TAGS = {"XR", "XSN"}
JOINABLE_GAPS = {"", " ", "ㆍ", "·", "-"}

LEGAL_SUFFIXES = (
    "권",
    "권리",
    "의무",
    "책임",
    "계약",
    "약정",
    "등기",
    "명령",
    "처분",
    "신청",
    "청구",
    "신고",
    "등록",
    "허가",
    "인가",
    "승인",
    "통지",
    "고지",
    "교부",
    "제출",
    "확인",
    "설명",
    "해제",
    "해지",
    "취소",
    "철회",
    "무효",
    "효력",
    "배상",
    "보상",
    "반환",
    "변제",
    "상환",
    "이행",
    "불이행",
    "보증",
    "담보",
    "압류",
    "가압류",
    "가처분",
    "경매",
    "소송",
    "조정",
    "중재",
    "과태료",
    "벌금",
    "위원회",
    "등기소",
    "법원",
)

LEGAL_EXACT_TERMS = {
    "대항력",
    "우선변제권",
    "최우선변제권",
    "임대인",
    "임차인",
    "매도인",
    "매수인",
    "채권자",
    "채무자",
    "소유자",
    "점유자",
    "상속인",
    "피상속인",
    "양도인",
    "양수인",
    "위탁자",
    "수탁자",
    "중개인",
    "중개업자",
}

GENERIC_TITLES = {
    "목적",
    "정의",
    "적용 범위",
    "적용범위",
    "다른 법률과의 관계",
    "벌칙",
    "과태료",
    "시행일",
    "경과조치",
    "위임규정",
}

GENERIC_LEADING_FORMS = {
    "간",
    "각",
    "각급",
    "가운데",
    "개월",
    "경우",
    "금액",
    "기간",
    "등",
    "당시",
    "도",
    "별",
    "비",
    "사실",
    "상",
    "소관",
    "시",
    "이상",
    "이후",
    "이전",
    "자료",
    "전",
    "처음",
    "중",
    "때",
    "해당",
    "호",
    "호의",
    "회",
    "후",
    "년간",
}

FRAGMENT_ENDINGS = (
    "등",
    "경우",
    "내용",
    "사람",
    "사실",
    "사유",
    "사항",
    "요건",
)

TOO_GENERAL_STANDALONE_TERMS = {
    "고지",
    "교부",
    "등록",
    "승인",
    "신고",
    "신청",
    "제출",
    "통지",
    "확인",
    "허가",
}

REGION_NAMES = (
    "서울",
    "부산",
    "대구",
    "인천",
    "광주",
    "대전",
    "울산",
    "세종",
    "수원",
    "의정부",
    "춘천",
    "청주",
    "창원",
    "전주",
    "제주",
)

EXCLUDED_TERMS = {
    "이 법",
    "같은 법",
    "해당 법",
    "대통령령",
    "총리령",
    "부령",
    "국토교통부령",
    "필요한 사항",
    "해당하는 자",
    "어느 하나",
}

METHOD_ORDER = {
    "official_definition": 0,
    "article_title": 1,
    "legal_compound_rule": 2,
}


class MorphToken(Protocol):
    form: str
    tag: str
    start: int
    len: int


class Tokenizer(Protocol):
    def tokenize(self, text: str) -> list[MorphToken]: ...


@dataclass(frozen=True)
class SourceNode:
    law_id: str
    law_name: str
    article_id: str
    article_label: str
    article_title: str | None
    source_id: str
    text: str


@dataclass
class Occurrence:
    term: str
    start: int
    end: int
    methods: set[str]


def utc_timestamp() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def ordered_nodes(value: object) -> list[dict]:
    if not isinstance(value, list):
        return []
    return sorted(
        (node for node in value if isinstance(node, dict)),
        key=lambda node: node.get("order", 0),
    )


def raw_text(node: dict) -> str | None:
    text = node.get("text")
    if not isinstance(text, dict):
        return None
    value = text.get("raw_text")
    if not isinstance(value, str):
        return None
    value = value.strip()
    return value or None


def iter_source_nodes(document: dict) -> list[SourceNode]:
    law = document["law"]
    law_id = law["law_id"]
    law_name = law["name"]["ko"]
    result: list[SourceNode] = []

    for article in ordered_nodes(law.get("articles")):
        article_id = article["node_id"]
        article_label = article["label"]
        article_title = article.get("title")

        def append_node(node: dict) -> None:
            value = raw_text(node)
            source_id = node.get("node_id")
            if value and isinstance(source_id, str):
                result.append(
                    SourceNode(
                        law_id=law_id,
                        law_name=law_name,
                        article_id=article_id,
                        article_label=article_label,
                        article_title=(
                            article_title.strip()
                            if isinstance(article_title, str)
                            and article_title.strip()
                            else None
                        ),
                        source_id=source_id,
                        text=value,
                    )
                )

        append_node(article)
        for paragraph in ordered_nodes(article.get("paragraphs")):
            append_node(paragraph)
            for subparagraph in ordered_nodes(paragraph.get("subparagraphs")):
                append_node(subparagraph)
                for item in ordered_nodes(subparagraph.get("items")):
                    append_node(item)

    return result


def clean_candidate(value: str) -> str:
    value = LEADING_LABEL_PATTERN.sub("", value.strip())
    value = value.strip(" \t\r\n,.;:[]{}<>‘’'\"“”")
    return re.sub(r"\s+", " ", value)


def compact_term(value: str) -> str:
    return re.sub(r"[\sㆍ·-]", "", value)


def is_noun_token(token: MorphToken) -> bool:
    return token.tag.startswith(NOUN_TAG_PREFIXES) or token.tag in NOUN_TAGS


def is_term_shape(term: str) -> bool:
    words = term.split()
    compact = compact_term(term)
    if not 2 <= len(compact) <= 30:
        return False
    if len(words) > 4:
        return False
    if any(word in GENERIC_LEADING_FORMS for word in words):
        return False
    if compact.endswith(FRAGMENT_ENDINGS):
        return False
    if words and words[0] in GENERIC_LEADING_FORMS:
        return False
    if re.search(r"(?:은|는|이|가|을|를|에|에서|으로|로|와|과|및|또는)\s", term):
        return False
    return True


def is_legal_candidate(term: str, law_names: set[str]) -> bool:
    if term in EXCLUDED_TERMS or term in law_names:
        return False
    if term in TOO_GENERAL_STANDALONE_TERMS:
        return False
    if LAW_REFERENCE_PATTERN.fullmatch(term):
        return False
    if not is_term_shape(term):
        return False
    if not re.search(r"[가-힣]", term):
        return False
    if re.search(r"\d", term):
        return False
    compact = compact_term(term)
    if compact.startswith(REGION_NAMES) and compact.endswith("법원"):
        return False
    return compact in LEGAL_EXACT_TERMS or compact.endswith(LEGAL_SUFFIXES)


def is_definition_candidate(term: str, law_names: set[str]) -> bool:
    if term in EXCLUDED_TERMS or term in law_names:
        return False
    if LAW_REFERENCE_PATTERN.fullmatch(term):
        return False
    if not is_term_shape(term):
        return False
    if not re.search(r"[가-힣]", term):
        return False
    return not re.search(r"\d", term)


def noun_runs(text: str, tokenizer: Tokenizer) -> list[list[MorphToken]]:
    tokens = tokenizer.tokenize(text)
    runs: list[list[MorphToken]] = []
    current: list[MorphToken] = []

    for token in tokens:
        if not is_noun_token(token):
            if current:
                runs.append(current)
            current = []
            continue

        if not current:
            current = [token]
            continue

        previous = current[-1]
        previous_end = previous.start + previous.len
        gap = text[previous_end:token.start]
        if gap in JOINABLE_GAPS:
            current.append(token)
        else:
            runs.append(current)
            current = [token]

    if current:
        runs.append(current)
    return runs


def legal_compound_occurrences(
    text: str,
    tokenizer: Tokenizer,
    law_names: set[str],
) -> list[Occurrence]:
    occurrences: list[Occurrence] = []
    for run in noun_runs(text, tokenizer):
        last = run[-1]
        last_compact = compact_term(last.form)
        if not (
            last_compact in LEGAL_EXACT_TERMS
            or last_compact.endswith(LEGAL_SUFFIXES)
        ):
            continue

        selected: tuple[str, int, int] | None = None
        for size in range(min(4, len(run)), 0, -1):
            tokens = run[-size:]
            if tokens[0].form in GENERIC_LEADING_FORMS:
                continue
            start = tokens[0].start
            end = tokens[-1].start + tokens[-1].len
            term = clean_candidate(text[start:end])
            if is_legal_candidate(term, law_names):
                selected = (term, start, end)
                break
        if selected:
            term, start, end = selected
            occurrences.append(
                Occurrence(term, start, end, {"legal_compound_rule"})
            )
    return occurrences


def add_occurrence(
    occurrences: dict[tuple[str, int, int], Occurrence],
    term: str,
    start: int,
    end: int,
    method: str,
) -> None:
    key = (term, start, end)
    if key not in occurrences:
        occurrences[key] = Occurrence(term, start, end, set())
    occurrences[key].methods.add(method)


def extract_occurrences(
    source: SourceNode,
    tokenizer: Tokenizer,
    law_names: set[str],
) -> tuple[list[Occurrence], list[dict]]:
    occurrences: dict[tuple[str, int, int], Occurrence] = {}
    definitions: list[dict] = []

    for match in DEFINITION_PATTERN.finditer(source.text):
        term = clean_candidate(match.group("term"))
        if not term or not is_definition_candidate(term, law_names):
            continue
        start, end = match.span("term")
        add_occurrence(
            occurrences,
            term,
            start,
            end,
            "official_definition",
        )
        definitions.append(
            {
                "term": term,
                "definition": source.text,
                "law_name": source.law_name,
                "source_id": source.source_id,
                "article": source.article_label,
            }
        )

    if source.source_id == source.article_id and source.article_title:
        title = clean_candidate(source.article_title)
        if title not in GENERIC_TITLES:
            for title_occurrence in legal_compound_occurrences(
                source.article_title,
                tokenizer,
                law_names,
            ):
                term = title_occurrence.term
                start = source.text.find(term)
                start = max(start, 0)
                add_occurrence(
                    occurrences,
                    term,
                    start,
                    start + len(term),
                    "article_title",
                )

    for occurrence in legal_compound_occurrences(
        source.text,
        tokenizer,
        law_names,
    ):
        add_occurrence(
            occurrences,
            occurrence.term,
            occurrence.start,
            occurrence.end,
            "legal_compound_rule",
        )

    return list(occurrences.values()), definitions


def representative_context(text: str, term: str) -> str:
    sentences = SENTENCE_BOUNDARY_PATTERN.split(text)
    for sentence in sentences:
        if term in sentence:
            return sentence.strip()
    return text.strip()


def sorted_methods(methods: set[str]) -> list[str]:
    return sorted(methods, key=lambda value: METHOD_ORDER.get(value, 99))


def extract_terms(documents: list[dict], tokenizer: Tokenizer) -> list[dict]:
    law_names = {
        document["law"]["name"]["ko"]
        for document in documents
        if isinstance(document.get("law", {}).get("name", {}).get("ko"), str)
    }
    terms: dict[str, dict] = {}

    for document in documents:
        for source in iter_source_nodes(document):
            occurrences, definitions = extract_occurrences(
                source,
                tokenizer,
                law_names,
            )
            for occurrence in occurrences:
                entry = terms.setdefault(
                    occurrence.term,
                    {
                        "law_ids": set(),
                        "article_ids": set(),
                        "occurrence_count": 0,
                        "sources": {},
                        "methods": set(),
                        "official_definitions": [],
                        "definition_keys": set(),
                    },
                )
                entry["law_ids"].add(source.law_id)
                entry["article_ids"].add(source.article_id)
                entry["occurrence_count"] += 1
                entry["methods"].update(occurrence.methods)

                source_entry = entry["sources"].setdefault(
                    source.source_id,
                    {
                        "law_name": source.law_name,
                        "article": source.article_label,
                        "source_id": source.source_id,
                        "occurrence_count": 0,
                        "context": representative_context(
                            source.text,
                            occurrence.term,
                        ),
                    },
                )
                source_entry["occurrence_count"] += 1

            for definition in definitions:
                term = definition.pop("term")
                if term not in terms:
                    continue
                key = (definition["source_id"], definition["definition"])
                if key not in terms[term]["definition_keys"]:
                    terms[term]["definition_keys"].add(key)
                    terms[term]["official_definitions"].append(definition)

    result: list[dict] = []
    for term in sorted(terms):
        entry = terms[term]
        sources = sorted(
            entry["sources"].values(),
            key=lambda item: (item["law_name"], item["article"], item["source_id"]),
        )
        definitions = sorted(
            entry["official_definitions"],
            key=lambda item: (item["law_name"], item["article"], item["source_id"]),
        )
        result.append(
            {
                "term": term,
                "document_count": len(entry["law_ids"]),
                "article_count": len(entry["article_ids"]),
                "occurrence_count": entry["occurrence_count"],
                "sources": sources,
                "extraction_method": sorted_methods(entry["methods"]),
                "official_definitions": definitions,
            }
        )
    return result


def write_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = path.with_suffix(f"{path.suffix}.tmp")
    with temporary_path.open("w", encoding="utf-8", newline="\n") as file:
        for row in rows:
            file.write(json.dumps(row, ensure_ascii=False, sort_keys=False))
            file.write("\n")
    temporary_path.replace(path)


def validate_terms(terms: list[dict]) -> dict:
    term_values = [entry["term"] for entry in terms]
    duplicate_terms = [
        term for term, count in Counter(term_values).items() if count > 1
    ]
    invalid_counts: list[str] = []
    missing_sources: list[str] = []

    for entry in terms:
        source_total = sum(source["occurrence_count"] for source in entry["sources"])
        if source_total != entry["occurrence_count"]:
            invalid_counts.append(entry["term"])
        if not entry["sources"]:
            missing_sources.append(entry["term"])

    if duplicate_terms:
        raise ValueError(f"중복 용어가 있습니다: {duplicate_terms[:10]}")
    if invalid_counts:
        raise ValueError(f"출현 횟수 합계가 다릅니다: {invalid_counts[:10]}")
    if missing_sources:
        raise ValueError(f"출처가 없는 용어가 있습니다: {missing_sources[:10]}")

    return {
        "duplicate_term_count": 0,
        "invalid_occurrence_count_count": 0,
        "missing_source_count": 0,
    }


def build_manifest(
    input_dir: Path,
    output_path: Path,
    documents: list[dict],
    terms: list[dict],
) -> dict:
    methods = Counter(
        method
        for entry in terms
        for method in entry["extraction_method"]
    )
    return {
        "schema_version": SCHEMA_VERSION,
        "generated_at": utc_timestamp(),
        "input_dir": input_dir.resolve().as_posix(),
        "output_file": output_path.resolve().as_posix(),
        "law_count": len(documents),
        "term_count": len(terms),
        "term_with_official_definition_count": sum(
            bool(entry["official_definitions"]) for entry in terms
        ),
        "extraction_method_term_counts": dict(sorted(methods.items())),
        "validation": validate_terms(terms),
        "review_status": "candidate_list_requires_manual_false_positive_review",
    }


def load_documents(input_dir: Path) -> list[dict]:
    input_files = sorted(input_dir.glob("*.json"))
    if not input_files:
        raise FileNotFoundError(f"정규화 법령 JSON이 없습니다: {input_dir}")
    return [read_json(path) for path in input_files]


def create_kiwi_tokenizer() -> Tokenizer:
    try:
        from kiwipiepy import Kiwi
    except ImportError as error:
        raise RuntimeError(
            "Kiwi 형태소 분석기가 필요합니다. "
            "requirements-preprocessing.txt를 설치하세요."
        ) from error
    return Kiwi()


def process_directory(
    input_dir: Path,
    output_path: Path,
    manifest_path: Path,
    tokenizer: Tokenizer,
) -> dict:
    documents = load_documents(input_dir)
    terms = extract_terms(documents, tokenizer)
    manifest = build_manifest(input_dir, output_path, documents, terms)
    write_jsonl(output_path, terms)
    write_json(manifest_path, manifest)
    return manifest


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="법령 법률용어 후보 추출")
    parser.add_argument("--input-dir", type=Path, default=DEFAULT_INPUT_DIR)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    manifest = process_directory(
        args.input_dir,
        args.output,
        args.manifest,
        create_kiwi_tokenizer(),
    )
    print(
        f"법률용어 후보 추출 완료: 법령 {manifest['law_count']}개, "
        f"용어 {manifest['term_count']}개"
    )
    print(f"JSONL: {args.output.resolve()}")
    print(f"검증 manifest: {args.manifest.resolve()}")


if __name__ == "__main__":
    main()
