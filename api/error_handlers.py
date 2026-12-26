# error_handlers.py
"""
Description: 서비스 오류를 공통 API 오류 응답으로 바꾸는 규칙을 한곳에 모은다.
상태 코드와 문구가 정해진 오류는 표로 관리하고, 앱을 만들 때 한 번에 등록한다.
Author: ooheunsu
Date: 2026-12-25
Before:
    - 오류마다 비슷한 처리 함수가 api/main.py에 반복되어 있던 상태.
After:
    - 오류 응답을 추가하거나 바꿀 때 FIXED_ERROR_RESPONSES 표만 고치면 됨.
"""

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from api.models.errors import ApiError, ApiErrorCode, ApiErrorResponse, ApiFieldError
from api.services.certified_letter_jobs import (
    CertifiedLetterIdempotencyConflictError,
    CertifiedLetterJobNotFoundError,
)
from api.services.certified_letter_results import (
    CertifiedLetterResultNotFoundError,
    CertifiedLetterResultNotReadyError,
)
from api.services.certified_letter_service import (
    CertifiedLetterGenerationUnavailableError,
)
from api.services.confirmed_snapshot_store import SnapshotNotFoundError
from api.services.contract_ocr_service import (
    ContractOcrError,
    ContractOcrUnavailableError,
)
from api.services.contract_review_jobs import (
    ContractReviewIdempotencyConflictError,
    ContractReviewJobNotFoundError,
)
from api.services.generation_results import (
    GenerationResultNotFoundError,
    GenerationResultNotReadyError,
    GenerationResultSourceNotFoundError,
)
from api.services.precedent_case_repository import (
    InvalidPrecedentIdError,
    PrecedentCaseDataError,
    PrecedentCaseNotFoundError,
)
from api.services.precedent_favorites import PrecedentFavoriteNotFoundError
from api.services.precedent_search_service import (
    PrecedentSearchBackendUnavailableError,
    SimilarityExplanationUnavailableError,
)
from api.services.precedent_search_sessions import (
    SearchResultNotFoundError,
    SearchSessionNotFoundError,
    SimilarityExplanationInProgressError,
)
from api.services.special_clause_jobs import (
    SpecialClauseIdempotencyConflictError,
    SpecialClauseJobNotFoundError,
)
from api.services.supabase_auth import (
    AuthenticationRequiredError,
    AuthenticationServiceUnavailableError,
)


# 오류 종류: (HTTP 상태 코드, API 오류 코드, 사용자에게 보여줄 문구)
FIXED_ERROR_RESPONSES: dict[type[Exception], tuple[int, ApiErrorCode, str]] = {
    GenerationResultNotFoundError: (
        404,
        ApiErrorCode.GENERATION_RESULT_NOT_FOUND,
        "저장한 결과를 찾을 수 없습니다.",
    ),
    GenerationResultSourceNotFoundError: (
        404,
        ApiErrorCode.GENERATION_RESULT_SOURCE_NOT_FOUND,
        "저장할 결과를 찾을 수 없습니다. 결과를 만든 뒤 일정 시간이 지나면 저장할 수 없으니 다시 생성해 주세요.",
    ),
    GenerationResultNotReadyError: (
        409,
        ApiErrorCode.GENERATION_RESULT_NOT_READY,
        "초안이나 확인 질문이 있는 결과만 저장할 수 있습니다.",
    ),
    InvalidPrecedentIdError: (
        400,
        ApiErrorCode.INVALID_PRECEDENT_ID,
        "판례일련번호 형식이 올바르지 않습니다.",
    ),
    PrecedentCaseNotFoundError: (
        404,
        ApiErrorCode.PRECEDENT_NOT_FOUND,
        "요청한 판례를 찾을 수 없습니다.",
    ),
    SearchSessionNotFoundError: (
        404,
        ApiErrorCode.SEARCH_SESSION_NOT_FOUND,
        "검색 기록이 없거나 만료되었습니다. 다시 검색해 주세요.",
    ),
    SearchResultNotFoundError: (
        404,
        ApiErrorCode.SEARCH_RESULT_NOT_FOUND,
        "해당 검색 결과에 포함되지 않은 판례입니다.",
    ),
    PrecedentFavoriteNotFoundError: (
        404,
        ApiErrorCode.PRECEDENT_FAVORITE_NOT_FOUND,
        "요청한 판례 즐겨찾기를 찾을 수 없습니다.",
    ),
    SimilarityExplanationInProgressError: (
        409,
        ApiErrorCode.SIMILARITY_EXPLANATION_IN_PROGRESS,
        "유사성 설명을 이미 생성하고 있습니다.",
    ),
    SimilarityExplanationUnavailableError: (
        503,
        ApiErrorCode.SIMILARITY_EXPLANATION_UNAVAILABLE,
        "유사성 설명 서비스를 사용할 수 없습니다.",
    ),
    PrecedentCaseDataError: (
        503,
        ApiErrorCode.PRECEDENT_DATA_UNAVAILABLE,
        "판례 원문 데이터를 불러올 수 없습니다.",
    ),
    PrecedentSearchBackendUnavailableError: (
        503,
        ApiErrorCode.SEARCH_BACKEND_UNAVAILABLE,
        "판례 검색 서비스를 사용할 수 없습니다. 잠시 후 다시 시도해 주세요.",
    ),
    CertifiedLetterJobNotFoundError: (
        404,
        ApiErrorCode.CERTIFIED_LETTER_NOT_FOUND,
        "내용증명 생성 작업이 없거나 만료되었습니다.",
    ),
    CertifiedLetterIdempotencyConflictError: (
        409,
        ApiErrorCode.CERTIFIED_LETTER_IDEMPOTENCY_CONFLICT,
        "같은 중복 방지 키를 다른 요청에 사용할 수 없습니다.",
    ),
    CertifiedLetterGenerationUnavailableError: (
        503,
        ApiErrorCode.GENERATION_SERVICE_UNAVAILABLE,
        "내용증명 생성 서비스를 사용할 수 없습니다.",
    ),
    ContractReviewJobNotFoundError: (
        404,
        ApiErrorCode.CONTRACT_REVIEW_JOB_NOT_FOUND,
        "계약서 검토 작업이 없거나 만료되었습니다.",
    ),
    ContractReviewIdempotencyConflictError: (
        409,
        ApiErrorCode.CONTRACT_REVIEW_IDEMPOTENCY_CONFLICT,
        "같은 중복 방지 키를 다른 요청에 사용할 수 없습니다.",
    ),
    SpecialClauseJobNotFoundError: (
        404,
        ApiErrorCode.SPECIAL_CLAUSE_JOB_NOT_FOUND,
        "특약 생성 작업이 없거나 만료되었습니다.",
    ),
    SpecialClauseIdempotencyConflictError: (
        409,
        ApiErrorCode.SPECIAL_CLAUSE_IDEMPOTENCY_CONFLICT,
        "같은 중복 방지 키를 다른 요청에 사용할 수 없습니다.",
    ),
    SnapshotNotFoundError: (
        404,
        ApiErrorCode.SNAPSHOT_NOT_FOUND,
        "확정 계약서 또는 등본 정보를 찾을 수 없습니다.",
    ),
    AuthenticationRequiredError: (
        401,
        ApiErrorCode.AUTHENTICATION_REQUIRED,
        "로그인이 필요합니다.",
    ),
    AuthenticationServiceUnavailableError: (
        503,
        ApiErrorCode.AUTHENTICATION_SERVICE_UNAVAILABLE,
        "로그인 정보를 확인할 수 없습니다. 잠시 후 다시 시도해 주세요.",
    ),
    CertifiedLetterResultNotFoundError: (
        404,
        ApiErrorCode.CERTIFIED_LETTER_RESULT_NOT_FOUND,
        "저장한 내용증명 결과를 찾을 수 없습니다.",
    ),
    CertifiedLetterResultNotReadyError: (
        409,
        ApiErrorCode.CERTIFIED_LETTER_RESULT_NOT_READY,
        "완성된 내용증명 결과만 저장할 수 있습니다.",
    ),
}


def _error_response(
    *,
    status_code: int,
    code: ApiErrorCode,
    message: str,
    field_errors: list[ApiFieldError] | None = None,
) -> JSONResponse:
    response = ApiErrorResponse(
        error=ApiError(
            code=code,
            message=message,
            field_errors=field_errors or [],
        )
    )
    return JSONResponse(
        status_code=status_code,
        content=response.model_dump(mode="json"),
    )


async def request_validation_error_handler(
    _request: Request,
    error: RequestValidationError,
) -> JSONResponse:
    field_errors = [
        ApiFieldError(
            location=list(item["loc"]),
            message=item["msg"],
            type=item["type"],
        )
        for item in error.errors()
    ]
    return _error_response(
        status_code=422,
        code=ApiErrorCode.INVALID_REQUEST,
        message="요청 값이 올바르지 않습니다.",
        field_errors=field_errors,
    )


async def contract_ocr_error_handler(
    _request: Request,
    error: ContractOcrError,
) -> JSONResponse:
    code = (
        ApiErrorCode.CONTRACT_OCR_UNAVAILABLE
        if isinstance(error, ContractOcrUnavailableError)
        else ApiErrorCode.CONTRACT_OCR_INVALID_INPUT
    )
    return _error_response(
        status_code=503 if isinstance(error, ContractOcrUnavailableError) else 400,
        code=code,
        message=str(error),
    )


async def fixed_error_handler(_request: Request, error: Exception) -> JSONResponse:
    """FIXED_ERROR_RESPONSES에 적힌 응답을 돌려준다. 하위 오류는 상위 오류를 따른다."""

    for error_type in type(error).__mro__:
        if error_type in FIXED_ERROR_RESPONSES:
            status_code, code, message = FIXED_ERROR_RESPONSES[error_type]
            return _error_response(
                status_code=status_code,
                code=code,
                message=message,
            )
    raise error


def register_error_handlers(app: FastAPI) -> None:
    """공통 오류 응답을 FastAPI 앱에 등록한다."""

    app.add_exception_handler(
        RequestValidationError,
        request_validation_error_handler,
    )
    app.add_exception_handler(ContractOcrError, contract_ocr_error_handler)
    for error_type in FIXED_ERROR_RESPONSES:
        app.add_exception_handler(error_type, fixed_error_handler)
