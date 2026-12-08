"""Học sinh luyện phát âm: gửi bản ghi âm để AI chấm, xem thống kê luyện của một từ."""
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.config.config import settings
from app.core.database import get_db
from app.core.security import require_roles
from app.models.user import User
from app.schemas.base_schema import DataResponse
from app.schemas.pronunciation_schema import PronunciationScoreResult, WordPracticeStats
from app.service.pronunciation_scoring_service import PronunciationError, pronunciation_scoring_service

student_pronunciation_router = APIRouter(prefix="/student/pronunciation", tags=["Student pronunciation"])


def _http_error(error: PronunciationError) -> HTTPException:
    return HTTPException(status_code=error.status_code, detail=error.message)


@student_pronunciation_router.post(
    "/{vocabulary_id}/score",
    response_model=DataResponse[PronunciationScoreResult],
    summary="Gửi bản ghi âm để AI chấm phát âm (âm đầu, vần, thanh điệu) và lưu lượt luyện",
)
async def score_pronunciation(
    vocabulary_id: int,
    file: UploadFile = File(..., description="Bản ghi âm từ trình duyệt (webm/ogg/wav…), tối đa 5 MB."),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("STUDENT")),
):
    data = await file.read(settings.practice_recording_max_bytes + 1)
    try:
        result = await pronunciation_scoring_service.score_recording(
            db, current_user, vocabulary_id, file.filename or "recording.webm", file.content_type or "", data,
        )
    except PronunciationError as error:
        raise _http_error(error) from error
    return DataResponse.custom_response(data=result, message="Đã chấm phát âm.")


@student_pronunciation_router.get(
    "/{vocabulary_id}/stats",
    response_model=DataResponse[WordPracticeStats],
    summary="Thống kê các lượt luyện của học sinh trên một từ",
)
def word_stats(
    vocabulary_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("STUDENT")),
):
    try:
        return DataResponse(data=pronunciation_scoring_service.stats_for(db, current_user, vocabulary_id))
    except PronunciationError as error:
        raise _http_error(error) from error
