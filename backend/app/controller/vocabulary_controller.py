"""Expert vocabulary management controller."""
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import require_roles
from app.schemas.base_schema import DataResponse, PaginationInfo
from app.schemas.lesson_schema import SyllableAnalysisResponse, VocabularyResponse
from app.service.media_storage_service import (
    MediaStorageError,
    MediaTooLargeError,
    MediaValidationError,
)
from app.service.vocabulary_service import (
    VocabularyDuplicateError,
    VocabularyForbiddenError,
    VocabularyLessonNotFoundError,
    VocabularyNotFoundError,
    vocabulary_service,
)
from app.utils.vietnamese_syllable import analysis_warnings, analyze_word

vocabulary_router = APIRouter(
    tags=["Expert vocabulary management"],
    dependencies=[Depends(require_roles("EXPERT", "ADMIN"))],
)


def _handle(error: Exception) -> HTTPException:
    if isinstance(error, (VocabularyNotFoundError, VocabularyLessonNotFoundError)):
        return HTTPException(status_code=404, detail=str(error))
    if isinstance(error, VocabularyForbiddenError):
        return HTTPException(status_code=403, detail=str(error))
    if isinstance(error, VocabularyDuplicateError):
        return HTTPException(status_code=409, detail=str(error))
    if isinstance(error, (MediaTooLargeError, MediaValidationError, ValueError)):
        return HTTPException(status_code=400, detail=str(error))
    if isinstance(error, MediaStorageError):
        return HTTPException(status_code=502, detail=str(error))
    raise error


# ── Syllable preview ────────────────────────────────────────────────────────

@vocabulary_router.get(
    "/vocabularies/syllables",
    response_model=DataResponse[SyllableAnalysisResponse],
)
def analyze_vocabulary_syllables(word: str = Query(..., min_length=1, max_length=200)):
    """Xem trước cách tách tiếng (âm đầu + vần + thanh) khi Expert nhập từ vựng."""
    syllables = analyze_word(word)
    if not syllables:
        raise HTTPException(status_code=400, detail="Từ vựng không được để trống")
    return DataResponse(
        data=SyllableAnalysisResponse(
            word=word.strip(),
            syllables=syllables,
            warnings=analysis_warnings(syllables),
        )
    )


# ── List ─────────────────────────────────────────────────────────────────────

@vocabulary_router.get(
    "/lessons/{lesson_id}/vocabularies",
    response_model=DataResponse[list[VocabularyResponse]],
)
def list_vocabularies(
    lesson_id: int,
    request: Request,
    db: Session = Depends(get_db),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    search: str | None = Query(None, max_length=200),
    audio_status: str | None = Query(None),
    approval_status: str | None = Query(None),
):
    try:
        data, pagination = vocabulary_service.list_vocabularies(
            db,
            lesson_id,
            request.state.user,
            skip=skip,
            limit=limit,
            search=search,
            audio_status=audio_status,
            approval_status=approval_status,
        )
        return DataResponse(data=data, pagination=PaginationInfo(**pagination))
    except Exception as error:
        raise _handle(error)


# ── Create ───────────────────────────────────────────────────────────────────

@vocabulary_router.post(
    "/lessons/{lesson_id}/vocabularies",
    response_model=DataResponse[VocabularyResponse],
    status_code=status.HTTP_201_CREATED,
)
async def create_vocabulary(
    lesson_id: int,
    request: Request,
    word: Annotated[str, Form(min_length=1, max_length=200)],
    pronunciation: Annotated[str | None, Form()] = None,
    order: Annotated[int, Form(ge=0)] = 0,
    image: UploadFile | None = File(default=None),
    db: Session = Depends(get_db),
):
    try:
        result = await vocabulary_service.create_vocabulary(
            db,
            lesson_id,
            request.state.user,
            word=word,
            pronunciation=pronunciation,
            order=order,
            image=image,
        )
        return DataResponse(data=result, code="201", message="Đã thêm từ vựng.")
    except Exception as error:
        raise _handle(error)


# ── Get one ──────────────────────────────────────────────────────────────────

@vocabulary_router.get(
    "/lessons/{lesson_id}/vocabularies/{vocab_id}",
    response_model=DataResponse[VocabularyResponse],
)
def get_vocabulary(
    lesson_id: int,
    vocab_id: int,
    request: Request,
    db: Session = Depends(get_db),
):
    try:
        data = vocabulary_service.get_vocabulary(db, lesson_id, vocab_id, request.state.user)
        return DataResponse(data=data)
    except Exception as error:
        raise _handle(error)


# ── Update ───────────────────────────────────────────────────────────────────

@vocabulary_router.put(
    "/lessons/{lesson_id}/vocabularies/{vocab_id}",
    response_model=DataResponse[VocabularyResponse],
)
async def update_vocabulary(
    lesson_id: int,
    vocab_id: int,
    request: Request,
    word: Annotated[str, Form(min_length=1, max_length=200)],
    pronunciation: Annotated[str | None, Form()] = None,
    order: Annotated[int, Form(ge=0)] = 0,
    remove_image: Annotated[bool, Form()] = False,
    image: UploadFile | None = File(default=None),
    db: Session = Depends(get_db),
):
    try:
        result = await vocabulary_service.update_vocabulary(
            db,
            lesson_id,
            vocab_id,
            request.state.user,
            word=word,
            pronunciation=pronunciation,
            order=order,
            image=image,
            remove_image=remove_image,
        )
        return DataResponse(data=result, message="Đã cập nhật từ vựng.")
    except Exception as error:
        raise _handle(error)


# ── Delete ───────────────────────────────────────────────────────────────────

@vocabulary_router.delete(
    "/lessons/{lesson_id}/vocabularies/{vocab_id}",
    response_model=DataResponse[None],
)
def delete_vocabulary(
    lesson_id: int,
    vocab_id: int,
    request: Request,
    db: Session = Depends(get_db),
):
    try:
        vocabulary_service.delete_vocabulary(db, lesson_id, vocab_id, request.state.user)
        return DataResponse(data=None, message="Đã xóa từ vựng.")
    except Exception as error:
        raise _handle(error)


# ── Retry audio ───────────────────────────────────────────────────────────────

@vocabulary_router.post(
    "/lessons/{lesson_id}/vocabularies/{vocab_id}/retry-audio",
    response_model=DataResponse[VocabularyResponse],
)
async def retry_audio(
    lesson_id: int,
    vocab_id: int,
    request: Request,
    audio_type: str | None = Query(None, description="spelling | normal; bỏ trống = mọi audio chưa ready"),
    db: Session = Depends(get_db),
):
    try:
        result = await vocabulary_service.retry_audio(
            db, lesson_id, vocab_id, request.state.user, audio_type=audio_type
        )
        return DataResponse(data=result, message="Đã tạo lại audio.")
    except Exception as error:
        raise _handle(error)
