"""Học thử cho khách (không cần đăng nhập) + lưu tiến độ học thử vào tài khoản học sinh + quản trị.

GET  /guest/topics                          chủ đề học thử (mở / khóa) + lượt chấm còn lại
GET  /guest/topics/{lesson_id}              từ vựng học thử của một chủ đề (ảnh, audio đọc thường & đánh vần)
POST /guest/pronunciation/{vocab_id}/score  AI chấm bản ghi âm (không lưu), trả biên nhận đã ký
GET  /guest/listen-choose                   trò «Nghe và chọn»: cặp từ dễ nhầm (n/l, s/x, tr/ch, hỏi/ngã)
GET  /guest/listen-choose/audio/{word_key}  URL audio đọc mẫu của một từ trong trò chơi (tạo 1 lần, lưu MinIO)
POST /student/guest-progress/import         (học sinh) lưu các biên nhận học thử vào tài khoản
GET  /admin/guest-learning/lessons          (Admin) bài học chọn được làm chủ đề học thử
GET  /admin/guest-learning/stats?days=30    (Admin) thống kê học thử & tỉ lệ khách đăng ký

Các API /guest bỏ qua xác thực nên trạng thái chức năng «Học thử» (Hoạt động / Bảo trì / Tắt) và
bảo trì toàn hệ thống được kiểm tra ngay tại đây, với vai trò GUEST.
"""
from fastapi import APIRouter, Depends, File, Header, Path, Query, Request, UploadFile
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.config.config import settings
from app.core.database import get_db
from app.core.security import require_roles
from app.models.user import User
from app.schemas.base_schema import DataResponse
from app.schemas.guest_learning_schema import (
    GuestAdminLesson,
    GuestLearningStats,
    GuestProgressImportResult,
    GuestProgressImportSchema,
    GuestScoreResult,
    GuestTopicDetail,
    GuestTopicList,
)
from app.service.guest_learning_service import GuestLearningError, guest_learning_service
from app.service.listen_choose_service import ListenChooseError, listen_choose_service
from app.service.system_settings_service import ROLE_GUEST, system_settings_service

guest_learning_router = APIRouter(prefix="/guest", tags=["Guest learning"])
guest_progress_router = APIRouter(prefix="/student/guest-progress", tags=["Guest learning"])
admin_guest_learning_router = APIRouter(
    prefix="/admin/guest-learning",
    tags=["Guest learning"],
    dependencies=[Depends(require_roles("ADMIN"))],
)


def _client_key(request: Request) -> str:
    return request.client.host if request.client else ""


def _error(error: GuestLearningError) -> JSONResponse:
    headers = {"Retry-After": str(error.extra["retry_after"])} if "retry_after" in error.extra else None
    return JSONResponse(
        status_code=error.status_code,
        content={"success": False, "code": error.code, "message": error.message, **error.extra},
        headers=headers,
    )


def _blocked(request: Request, db: Session) -> JSONResponse | None:
    """Học thử đang bảo trì / bị tắt, hoặc cả hệ thống đang bảo trì → phản hồi lỗi; ngược lại None."""
    path = request.url.path
    path = path[path.find("/guest"):]  # bỏ tiền tố /api
    blocked = system_settings_service.check_access(
        system_settings_service.safe_config(db), ROLE_GUEST, path, request.method,
    )
    if not blocked:
        return None
    status_code = blocked.pop("status")
    return JSONResponse(status_code=status_code, content={"success": False, **blocked})


@guest_learning_router.get("/topics", response_model=DataResponse[GuestTopicList], summary="Chủ đề học thử")
def guest_topics(request: Request, db: Session = Depends(get_db)):
    if (blocked := _blocked(request, db)) is not None:
        return blocked
    return DataResponse(data=guest_learning_service.list_topics(db, _client_key(request)))


@guest_learning_router.get(
    "/topics/{lesson_id}", response_model=DataResponse[GuestTopicDetail], summary="Từ vựng học thử của một chủ đề",
)
def guest_topic_detail(lesson_id: int, request: Request, db: Session = Depends(get_db)):
    if (blocked := _blocked(request, db)) is not None:
        return blocked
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
    x_guest_id: str | None = Header(None, max_length=64),
    db: Session = Depends(get_db),
):
    if (blocked := _blocked(request, db)) is not None:
        return blocked
    data = await file.read(settings.practice_recording_max_bytes + 1)
    try:
        result = await guest_learning_service.score(
            db, vocabulary_id, file.filename or "recording.webm", file.content_type or "", data,
            _client_key(request), x_guest_id,
        )
    except GuestLearningError as error:
        return _error(error)
    return DataResponse(data=result, message="Đã chấm phát âm.")


@guest_learning_router.get("/listen-choose", summary="Trò «Nghe và chọn»: các cặp từ dễ nhầm")
def guest_listen_choose(request: Request, db: Session = Depends(get_db)):
    if (blocked := _blocked(request, db)) is not None:
        return blocked
    return DataResponse(data=listen_choose_service.game_data())


@guest_learning_router.get("/listen-choose/audio/{word_key}", summary="URL audio đọc mẫu của một từ trong trò chơi")
async def guest_listen_choose_audio(
    request: Request, word_key: str = Path(..., max_length=40), db: Session = Depends(get_db),
):
    if (blocked := _blocked(request, db)) is not None:
        return blocked
    try:
        url = await listen_choose_service.audio_url(word_key)
    except ListenChooseError as error:
        return JSONResponse(
            status_code=error.status_code,
            content={"success": False, "code": error.code, "message": error.message},
        )
    return DataResponse(data={"url": url})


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
    result = guest_learning_service.import_progress(db, current_user, data.receipts, data.guest_id)
    return DataResponse(data=result, message=f"Đã lưu {result['imported']} từ học thử vào tài khoản.")


@admin_guest_learning_router.get(
    "/lessons", response_model=DataResponse[list[GuestAdminLesson]], summary="Bài học chọn được làm chủ đề học thử",
)
def admin_guest_lessons(db: Session = Depends(get_db)):
    return DataResponse(data=guest_learning_service.admin_lessons(db))


@admin_guest_learning_router.get(
    "/stats", response_model=DataResponse[GuestLearningStats], summary="Thống kê học thử và tỉ lệ khách đăng ký",
)
def admin_guest_stats(days: int = Query(30, ge=1, le=365), db: Session = Depends(get_db)):
    return DataResponse(data=guest_learning_service.stats(db, days))
