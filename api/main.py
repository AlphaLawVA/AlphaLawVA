# main.py
"""
Description: AlphaLawVA FastAPI 애플리케이션과 기능별 API 의존성을 구성한다.
공통 오류 처리를 등록하고 서버 상태 확인 엔드포인트를 제공한다.
Author: choeminju
Date: 2026-10-13
Before:
    - api 패키지는 있지만 실행 가능한 FastAPI 애플리케이션이 없는 상태.
After:
    - api.main:app으로 서버를 실행하고 판례·내용증명 API와 상태를 확인할 수 있음.
"""

# RAG 경로 환경변수를 서비스 import 전에 읽어야 하므로 아래 import 순서는 의도적이다.
# ruff: noqa: E402

import logging
import os
from pathlib import Path

from dotenv import load_dotenv


# RAG retrievers resolve their local data paths during import. Load the
# worktree-local configuration before importing application services.
load_dotenv(Path(__file__).resolve().parents[1] / ".env")

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

from api.error_handlers import register_error_handlers
from api.routers import (
    certified_letters_router,
    contracts_router,
    generation_results_router,
    precedents_router,
)
from api.services.certified_letter_configuration import (
    create_certified_letter_service_from_env,
)
from api.services.certified_letter_service import (
    CertifiedLetterService,
)
from api.services.certified_letter_results import (
    CertifiedLetterResultRepository,
    CertifiedLetterResultService,
    create_certified_letter_result_store_from_env,
)
from api.services.contract_review_service import ContractReviewService
from api.services.contract_ocr_service import (
    ContractOcrService,
    create_contract_ocr_service_from_env,
)
from api.services.registry_ocr_service import (
    RegistryOcrService,
    create_registry_ocr_service_from_env,
)
from api.services.confirmed_snapshot_store import ConfirmedSnapshotRepository
from api.services.confirmed_snapshot_store import ConfirmedSnapshotStore
from api.services.openai_similarity_explainer import create_openai_similarity_explainer_from_env
from api.services.gemini_contract_review_analyzer import (
    create_gemini_contract_review_analyzer_from_env,
)
from api.services.gemini_special_clause_generator import (
    create_gemini_special_clause_generator_from_env,
)
from api.services.gemini_query_scope_guard import (
    create_gemini_query_scope_guard_from_env,
)
from api.services.precedent_favorites import (
    create_precedent_favorite_store_from_env,
)
from api.services.precedent_search_service import (
    PrecedentSearchService,
)
from api.services.precedent_search_eligibility import (
    create_precedent_search_retriever_from_env,
)
from api.services.generation_results import (
    GenerationResultRepository,
    GenerationResultService,
    create_generation_result_store_from_env,
)
from api.services.gemini_special_clause_scope import (
    create_gemini_special_clause_scope_classifier_from_env,
)
from api.services.special_clause_service import SpecialClauseService
from ml.rag.contract_review_retriever import (
    create_contract_review_rag_retriever_from_env,
    create_special_clause_rag_retriever_from_env,
)
from api.services.mysql_snapshot_store import create_mysql_snapshot_store_from_env
from api.services.supabase_auth import (
    AuthVerifier,
    create_auth_verifier_from_env,
)


PRECEDENT_DEMO_PATH = (
    Path(__file__).resolve().parent / "static" / "precedent_search_demo.html"
)
CERTIFIED_LETTER_DEMO_PATH = (
    Path(__file__).resolve().parent / "static" / "certified_letter_demo.html"
)
DEFAULT_CORS_ORIGINS = "http://localhost:3000,http://127.0.0.1:3000"


def _cors_origins() -> list[str]:
    configured = os.environ.get("ALPHALAWVA_CORS_ORIGINS", DEFAULT_CORS_ORIGINS)
    return [origin.strip() for origin in configured.split(",") if origin.strip()]


STAGE_TIMING_LOGGER = "ml.agent.stage_tracking"


def _enable_stage_timing_log() -> None:
    """그래프 단계별 소요 시간 로그(INFO)가 기본 서버 설정에서도 출력되게 한다.

    uvicorn은 앱 로거를 설정하지 않아 INFO 로그가 버려지므로, 이 로거에만 핸들러를 붙인다.
    여러 번 호출해도 핸들러는 한 번만 붙는다.
    """

    logger = logging.getLogger(STAGE_TIMING_LOGGER)
    if any(getattr(h, "_alphalawva_stage_timing", False) for h in logger.handlers):
        return
    handler = logging.StreamHandler()
    handler._alphalawva_stage_timing = True  # type: ignore[attr-defined]
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False


def create_app(
    precedent_search_service: PrecedentSearchService | None = None,
    certified_letter_service: CertifiedLetterService | None = None,
    *,
    contract_review_service: ContractReviewService | None = None,
    special_clause_service: SpecialClauseService | None = None,
    confirmed_snapshot_store: ConfirmedSnapshotRepository | None = None,
    contract_ocr_service: ContractOcrService | None = None,
    registry_ocr_service: RegistryOcrService | None = None,
    certified_letter_result_store: CertifiedLetterResultRepository | None = None,
    generation_result_store: GenerationResultRepository | None = None,
    auth_verifier: AuthVerifier | None = None,
) -> FastAPI:
    _enable_stage_timing_log()
    app = FastAPI(
        title="AlphaLawVA API",
        description="AlphaLawVA backend API",
        version="0.1.0",
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=_cors_origins(),
        allow_credentials=False,
        allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "Idempotency-Key"],
    )
    app.state.certified_letter_service = (
        certified_letter_service
        if certified_letter_service is not None
        else create_certified_letter_service_from_env()
    )
    app.state.certified_letter_result_service = CertifiedLetterResultService(
        app.state.certified_letter_service,
        certified_letter_result_store
        or create_certified_letter_result_store_from_env(),
    )
    app.state.auth_verifier = auth_verifier or create_auth_verifier_from_env()
    app.state.precedent_search_service = (
        precedent_search_service
        if precedent_search_service is not None
        else PrecedentSearchService(
            favorites=create_precedent_favorite_store_from_env(),
            retriever=create_precedent_search_retriever_from_env(),
            scope_guard=create_gemini_query_scope_guard_from_env(),
            similarity_explainer=create_openai_similarity_explainer_from_env(),
        )
    )
    app.include_router(certified_letters_router)
    app.state.confirmed_snapshot_store = confirmed_snapshot_store or (
        create_mysql_snapshot_store_from_env() or ConfirmedSnapshotStore()
    )
    app.state.contract_ocr_service = (
        contract_ocr_service
        if contract_ocr_service is not None
        else create_contract_ocr_service_from_env()
    )
    app.state.registry_ocr_service = (
        registry_ocr_service
        if registry_ocr_service is not None
        else create_registry_ocr_service_from_env()
    )
    app.state.contract_review_service = (
        contract_review_service
        if contract_review_service is not None
        else ContractReviewService(
            app.state.confirmed_snapshot_store,
            evidence_retriever=create_contract_review_rag_retriever_from_env(),
            analyzer=create_gemini_contract_review_analyzer_from_env(),
        )
    )
    app.state.special_clause_service = (
        special_clause_service
        if special_clause_service is not None
        else SpecialClauseService(
            evidence_retriever=create_special_clause_rag_retriever_from_env(),
            generator=create_gemini_special_clause_generator_from_env(),
            scope_classifier=create_gemini_special_clause_scope_classifier_from_env(),
        )
    )
    app.state.generation_result_service = GenerationResultService(
        generation_result_store or create_generation_result_store_from_env()
    )
    for service in (
        app.state.contract_review_service,
        app.state.special_clause_service,
    ):
        attach = getattr(service, "set_result_recorder", None)
        if attach is not None:
            attach(app.state.generation_result_service.record)
    app.include_router(contracts_router)
    app.include_router(generation_results_router)
    app.include_router(precedents_router)
    register_error_handlers(app)

    @app.get("/health", tags=["health"])
    def health() -> dict[str, str]:
        return {"status": "ok", "service": "AlphaLawVA"}

    @app.get("/demo/precedent-search", include_in_schema=False)
    def precedent_search_demo() -> FileResponse:
        return FileResponse(PRECEDENT_DEMO_PATH)

    @app.get("/demo/certified-letter", include_in_schema=False)
    def certified_letter_demo() -> FileResponse:
        return FileResponse(CERTIFIED_LETTER_DEMO_PATH)

    return app


app = create_app()
