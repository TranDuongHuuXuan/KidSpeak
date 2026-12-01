"""Admin lesson approval controller."""
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import require_roles
from app.repository.vocabulary_repository import VocabularyRepository
from app.schemas.base_schema import DataResponse, PaginationInfo
from app.schemas.lesson_schema import (
    AdminRejectInput,
    LessonDetailResponse,
    LessonResponse,
    VocabularyResponse,
)
from app.service.admin_lesson_service import admin_lesson_service
from app.service.lesson_service import LessonConflictError, LessonNotFoundError
from app.service.vocabulary_service import VocabularyNotFoundError
from app.service.tts_service import tts_service

admin_lesson_router = APIRouter(
    prefix="/admin/lessons",
    tags=["Admin lesson approval"],
    dependencies=[Depends(require_roles("ADMIN"))],
)


def _handle(error: Exception) -> HTTPException:
    if isinstance(error, (LessonNotFoundError, VocabularyNotFoundError)):
        return HTTPException(status_code=404, detail=str(error))
    if isinstance(error, LessonConflictError):
        return HTTPException(status_code=409, detail=str(error))
    if isinstance(error, HTTPException):
        return error
    raise error


@admin_lesson_router.get("", response_model=DataResponse[list[LessonResponse]])
def list_pending(
    request: Request,
    db: Session = Depends(get_db),
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    status: str = Query("pending", pattern="^(pending|approved|rejected|all)$"),
    email: str | None = Query(None, max_length=255),
):
    """Danh sách bài học cho Admin; mặc định chỉ bài chờ duyệt."""
    try:
        data, pagination = admin_lesson_service.list_pending(
            db,
            skip,
            limit,
            status=None if status == "all" else status,
            email=email.strip() if email and email.strip() else None,
        )
        return DataResponse(data=data, pagination=PaginationInfo(**pagination))
    except Exception as error:
        raise _handle(error)


@admin_lesson_router.get("/pending-count", response_model=DataResponse[dict])
def pending_count(db: Session = Depends(get_db)):
    """Số bài học và bài có từ vựng đang chờ duyệt."""
    return DataResponse(data={
        "count": admin_lesson_service.count_pending(db),
        "pending_vocabulary_lessons_count":
            admin_lesson_service.count_lessons_with_pending_vocabularies(db),
    })


@admin_lesson_router.get("/{lesson_id}", response_model=DataResponse[LessonDetailResponse])
def get_detail(lesson_id: int, request: Request, db: Session = Depends(get_db)):
    try:
        return DataResponse(data=admin_lesson_service.get_detail(db, lesson_id))
    except Exception as error:
        raise _handle(error)


@admin_lesson_router.post(
    "/{lesson_id}/approve",
    response_model=DataResponse[LessonResponse],
)
async def approve_lesson(
    lesson_id: int,
    request: Request,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    """Duyệt bài học; TTS chạy nền — trả response ngay cho Admin."""
    try:
        # approve_no_tts là hàm đồng bộ (trả dict) → KHÔNG await
        result =  admin_lesson_service.approve_no_tts(
            db, lesson_id, request.state.user
        )
        # Chạy TTS trong BackgroundTask — không block response
        background_tasks.add_task(
            _run_tts_background, lesson_id
        )
        return DataResponse(
            data=result,
            message="Đã phê duyệt bài học. Audio đang được tạo tự động ở nền.",
        )
    except Exception as error:
        raise _handle(error)


async def _run_tts_background(lesson_id: int) -> None:
    """Background task: lấy DB session mới, chạy TTS, đóng session."""
    import logging
    from app.core.database import SessionLocal
    logger = logging.getLogger(__name__)
    db = SessionLocal()
    try:
        await tts_service.generate_for_lesson(db, lesson_id)
    except Exception:
        logger.exception("Background TTS failed for lesson_id=%s", lesson_id)
    finally:
        db.close()


@admin_lesson_router.post(
    "/{lesson_id}/reject",
    response_model=DataResponse[LessonResponse],
)
def reject_lesson(
    lesson_id: int,
    body: AdminRejectInput,
    request: Request,
    db: Session = Depends(get_db),
):
    try:
        result = admin_lesson_service.reject(db, lesson_id, body.reason, request.state.user)
        return DataResponse(data=result, message="Đã từ chối bài học.")
    except Exception as error:
        raise _handle(error)


@admin_lesson_router.post(
    "/{lesson_id}/retry-audio",
    response_model=DataResponse[None],
)
async def retry_audio(
    lesson_id: int,
    request: Request,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    """Tạo lại audio cho các từ vựng chưa đủ 2 file (failed / treo ở generating /
    pending với bài đã duyệt, vd: dữ liệu cũ chưa có audio đánh vần).

    Chạy qua BackgroundTask — trả response ngay, không block Admin.
    """
    lesson = admin_lesson_service.repo.get_lesson(db, lesson_id)
    if not lesson:
        raise HTTPException(status_code=404, detail="Không tìm thấy bài học.")
    retry_statuses = {"failed", "generating"}
    if lesson.approval_status == "approved":
        retry_statuses.add("pending")

    vocabs = VocabularyRepository.list_by_lesson_all(db, lesson_id)
    need_retry = [
        v for v in vocabs
        if v.spelling_audio_status in retry_statuses or v.normal_audio_status in retry_statuses
    ]

    if not need_retry:
        return DataResponse(
            data=None,
            message="Không có từ vựng nào cần tạo lại audio.",
        )

    background_tasks.add_task(_run_tts_background, lesson_id)
    return DataResponse(
        data=None,
        message=f"Đang tạo lại audio cho {len(need_retry)} từ vựng ở nền.",
    )


@admin_lesson_router.post(
    "/{lesson_id}/vocabularies/{vocab_id}/retry-audio",
    response_model=DataResponse[VocabularyResponse],
)
async def retry_vocabulary_audio(
    lesson_id: int,
    vocab_id: int,
    audio_type: str | None = Query(None, description="spelling | normal; bỏ trống = mọi audio chưa ready"),
    db: Session = Depends(get_db),
):
    """Tạo lại riêng audio của một từ (hoặc riêng 1 file). Chờ kết quả rồi trả về."""
    try:
        vocab = admin_lesson_service._get_vocab(db, lesson_id, vocab_id)
        await tts_service.retry_failed(db, vocab.id, audio_type)
        return DataResponse(
            data=admin_lesson_service.vocabulary_data(db, vocab.id),
            message="Đã tạo lại audio.",
        )
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))
    except Exception as error:
        raise _handle(error)


# ── Vocabulary approval endpoints ─────────────────────────────────────────────

@admin_lesson_router.post(
    "/{lesson_id}/vocabularies/{vocab_id}/approve",
    response_model=DataResponse[VocabularyResponse],
)
def approve_vocabulary(
    lesson_id: int,
    vocab_id: int,
    request: Request,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    """Admin approves a single vocabulary word.

    Nếu bài học đã được duyệt (từ vựng thêm/sửa sau khi duyệt) và từ chưa có
    audio → tạo audio nền để bài học có thể được kích hoạt lại.
    """
    try:
        result = admin_lesson_service.approve_vocabulary(db, lesson_id, vocab_id)
        if admin_lesson_service.needs_audio_after_vocab_approval(db, lesson_id, result):
            background_tasks.add_task(_run_tts_background, lesson_id)
        return DataResponse(data=result, message="Đã phê duyệt từ vựng.")
    except Exception as error:
        raise _handle(error)


@admin_lesson_router.post(
    "/{lesson_id}/vocabularies/{vocab_id}/reject",
    response_model=DataResponse[VocabularyResponse],
)
def reject_vocabulary(
    lesson_id: int,
    vocab_id: int,
    body: AdminRejectInput,
    request: Request,
    db: Session = Depends(get_db),
):
    """Admin rejects a vocabulary word with a reason."""
    try:
        result = admin_lesson_service.reject_vocabulary(db, lesson_id, vocab_id, body.reason)
        return DataResponse(data=result, message="Đã từ chối từ vựng.")
    except Exception as error:
        raise _handle(error)
