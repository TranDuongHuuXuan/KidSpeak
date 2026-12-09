"""Học thử cho khách (không cần đăng nhập) + lưu tiến độ học thử vào tài khoản học sinh.

GET  /guest/topics                          chủ đề học thử (mở / khóa) + lượt chấm còn lại
GET  /guest/topics/{lesson_id}              từ vựng học thử của một chủ đề (ảnh, audio đọc thường & đánh vần)
POST /guest/pronunciation/{vocab_id}/score  AI chấm bản ghi âm (không lưu), trả biên nhận đã ký
POST /student/guest-progress/import         (học sinh) lưu các biên nhận học thử vào tài khoản
"""
from fastapi import APIRouter, Depends, File, Request, UploadFile
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.config.config import settings
from app.core.database import get_db
from app.core.security import require_roles
from app.models.user import User
from app.schemas.base_schema import DataResponse
from app.schemas.guest_learning_schema import (
    GuestProgressImportResult,
    GuestProgressImportSchema,
    GuestScoreResult,
    GuestTopicDetail,
    GuestTopicList,
)
from app.service.guest_learning_service import GuestLearningError, guest_learning_service

guest_learning_router = APIRouter(prefix="/guest", tags=["Guest learning"])
guest_progress_router = APIRouter(prefix="/student/guest-progress", tags=["Guest learning"])


def _client_key(request: Request) -> str:
    return request.client.host if request.client else ""


def _error(error: GuestLearningError) -> JSONResponse:
    headers = {"Retry-After": str(error.extra["retry_after"])} if "retry_after" in error.extra else None
    return JSONResponse(
        status_code=error.status_code,
        content={"success": False, "code": error.code, "message": error.message, **error.extra},
        headers=headers,
    )


@guest_learning_router.get("/topics", response_model=DataResponse[GuestTopicList], summary="Chủ đề học thử")
def guest_topics(request: Request, db: Session = Depends(get_db)):
    return DataResponse(data=guest_learning_service.list_topics(db, _client_key(request)))


@guest_learning_router.get(
    "/topics/{lesson_id}", response_model=DataResponse[GuestTopicDetail], summary="Từ vựng học thử của một chủ đề",
)
def guest_topic_detail(lesson_id: int, request: Request, db: Session = Depends(get_db)):
    try:
        return DataResponse(data=guest_learning_service.topic_detail(db, lesson_id, _client_key(request)))
    except GuestLearningError as error:
        return _error(error)


@guest_learning_router.post(
    "/pronunciation/{vocabulary_id}/score",
    response_model=DataResponse[GuestScoreResult],
    summary="AI chấm phát âm cho khách (không lưu, giới hạn lượt mỗi ngày)",
)
async def guest_score(
    vocabulary_id: int,
    request: Request,
    file: UploadFile = File(..., description="Bản ghi âm từ trình duyệt, tối đa 5 MB."),
    db: Session = Depends(get_db),
):
    data = await file.read(settings.practice_recording_max_bytes + 1)
    try:
        result = await guest_learning_service.score(
            db, vocabulary_id, file.filename or "recording.webm", file.content_type or "", data,
            _client_key(request),
        )
    except GuestLearningError as error:
        return _error(error)
    return DataResponse(data=result, message="Đã chấm phát âm.")


@guest_progress_router.post(
    "/import",
    response_model=DataResponse[GuestProgressImportResult],
    summary="Lưu kết quả học thử (biên nhận đã ký) vào tài khoản học sinh",
)
def import_guest_progress(
    data: GuestProgressImportSchema,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("STUDENT")),
):
    result = guest_learning_service.import_progress(db, current_user, data.receipts)
    return DataResponse(data=result, message=f"Đã lưu {result['imported']} từ học thử vào tài khoản.")
