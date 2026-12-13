"""Schema cho chức năng "Đăng ký giáo viên học tập" (role STUDENT).

Hình dạng dữ liệu khớp hợp đồng trong frontend/src/services/studentExpertService.js.
"""
from typing import Literal, Optional

from pydantic import BaseModel

EnrollmentStatus = Literal["NONE", "ENROLLED", "CANCELLED"]


class StudentExpertItem(BaseModel):
    id: int
    full_name: str
    email: str
    avatar_url: Optional[str] = None
    # Chuyên môn / giới thiệu do giảng viên tự nhập ở trang hồ sơ; chưa nhập → None, giao diện tự ẩn.
    specialty: Optional[str] = None
    bio: Optional[str] = None
    is_active: bool
    category_count: int
    lesson_count: int
    student_count: int
    # Điểm trung bình đánh giá đang hiển thị; None khi chưa có đánh giá.
    rating_average: Optional[float] = None
    rating_count: int = 0
    enrollment_status: EnrollmentStatus
    # Chưa có chức năng hủy tham gia nên chưa có trạng thái CANCELLED; giữ trường cho tương lai.
    can_reenroll: Optional[bool] = None


class StudentExpertCategory(BaseModel):
    id: int
    name: str
    description: Optional[str] = None
    image: Optional[str] = None
    lesson_count: int


class StudentExpertDetail(StudentExpertItem):
    categories: list[StudentExpertCategory]


class StudentExpertLesson(BaseModel):
    id: int
    title: str
    description: Optional[str] = None
    image: Optional[str] = None
    level: Optional[str] = None
    vocabulary_count: int


class StudentExpertVocabulary(BaseModel):
    id: int
    word: str
    pronunciation: Optional[str] = None
    image_url: Optional[str] = None


class StudentExpertLessonPreview(StudentExpertLesson):
    vocabularies: list[StudentExpertVocabulary]


class EnrollmentResult(BaseModel):
    expert_id: int
    enrollment_status: EnrollmentStatus
    created: bool
