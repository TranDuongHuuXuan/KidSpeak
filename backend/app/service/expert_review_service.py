"""Học viên đánh giá giảng viên (bảng reviews, các dòng có expert_id).

Quy tắc:
- Chỉ học viên ĐÃ THAM GIA lớp của giảng viên (student_teachers) mới được đánh giá — tránh đánh giá ảo.
- Mỗi học viên một đánh giá cho một giảng viên; gửi lại = sửa đánh giá cũ. Học viên tự xóa được.
- Admin ẩn đánh giá không phù hợp: đánh giá ẩn không hiện công khai, không tính vào điểm trung bình,
  học viên viết vẫn thấy của mình kèm ghi chú. Học viên sửa nội dung KHÔNG tự bỏ ẩn — chỉ admin bỏ ẩn.
- Giảng viên chỉ xem (không sửa / xóa) các đánh giá đang hiển thị về mình.
"""
from datetime import datetime
from math import ceil

from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.models.notification import Notification
from app.models.review import Review
from app.models.student_teacher import StudentTeacher
from app.models.user import User
from app.utils.avatar_url import resolve_avatar_url

MAX_COMMENT_LENGTH = 1000


class ExpertReviewError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def _visible():
    return Review.expert_id.isnot(None) & Review.is_hidden.is_(False)


def _pagination(skip: int, limit: int, total: int) -> dict:
    return {
        "skip": skip, "limit": limit, "total": total, "current_page": skip // limit + 1,
        "total_pages": ceil(total / limit) if total else 0,
        "has_next": skip + limit < total, "has_prev": skip > 0,
    }


def _clean_comment(comment: str | None) -> str | None:
    comment = (comment or "").strip()
    if len(comment) > MAX_COMMENT_LENGTH:
        raise ExpertReviewError(f"Nhận xét tối đa {MAX_COMMENT_LENGTH} ký tự.", 422)
    return comment or None


def rating_stats(db: Session, expert_ids: list[int]) -> dict[int, dict]:
    """{expert_id: {rating_average, rating_count}} — chỉ đánh giá đang hiển thị, một truy vấn."""
    stats = {eid: {"rating_average": None, "rating_count": 0} for eid in expert_ids}
    if not expert_ids:
        return stats
    rows = (
        db.query(Review.expert_id, func.avg(Review.rating), func.count(Review.id))
        .filter(_visible(), Review.expert_id.in_(expert_ids))
        .group_by(Review.expert_id)
        .all()
    )
    for expert_id, average, count in rows:
        stats[expert_id] = {"rating_average": round(float(average), 1), "rating_count": count}
    return stats


def experts_with_min_rating(db: Session, min_rating: float):
    """Subquery id giảng viên có điểm trung bình (đánh giá đang hiển thị) >= min_rating."""
    return (
        db.query(Review.expert_id)
        .filter(_visible())
        .group_by(Review.expert_id)
        .having(func.avg(Review.rating) >= min_rating)
    )


class ExpertReviewService:
    # ── Dữ liệu trả về ───────────────────────────────────────────────────────
    @staticmethod
    def _summary(db: Session, expert_id: int) -> dict:
        distribution = {str(star): 0 for star in range(1, 6)}
        for rating, count in (
            db.query(Review.rating, func.count(Review.id))
            .filter(_visible(), Review.expert_id == expert_id)
            .group_by(Review.rating)
        ):
            distribution[str(rating)] = count
        total = sum(distribution.values())
        weighted = sum(int(star) * count for star, count in distribution.items())
        return {
            "average": round(weighted / total, 1) if total else None,
            "total": total,
            "distribution": distribution,
        }

    @staticmethod
    def _item(review: Review) -> dict:
        author = review.user
        return {
            "id": review.id,
            "rating": review.rating,
            "comment": review.comment,
            "author_name": author.full_name if author else "Học viên",
            "author_avatar_url": resolve_avatar_url(author.id, author.avatar) if author else None,
            "created_at": review.created_at,
            "updated_at": review.updated_at,
        }

    def _admin_item(self, review: Review) -> dict:
        expert = review.expert
        return {
            **self._item(review),
            "author_id": review.user_id,
            "author_email": review.user.email if review.user else None,
            "expert_id": review.expert_id,
            "expert_name": expert.full_name if expert else None,
            "is_hidden": bool(review.is_hidden),
            "hidden_reason": review.hidden_reason,
        }

    @staticmethod
    def _is_enrolled(db: Session, student_id: int, expert_id: int) -> bool:
        return db.query(StudentTeacher.id).filter(
            StudentTeacher.teacher_id == expert_id, StudentTeacher.student_id == student_id
        ).first() is not None

    @staticmethod
    def _my_review(db: Session, student_id: int, expert_id: int) -> Review | None:
        return db.query(Review).filter(Review.user_id == student_id, Review.expert_id == expert_id).first()

    def _visible_list(self, db: Session, expert_id: int, skip: int, limit: int) -> tuple[list[dict], dict]:
        query = db.query(Review).options(joinedload(Review.user)).filter(_visible(), Review.expert_id == expert_id)
        total = query.count()
        rows = query.order_by(Review.created_at.desc(), Review.id.desc()).offset(skip).limit(limit).all()
        return [self._item(row) for row in rows], _pagination(skip, limit, total)

    # ── Học viên ─────────────────────────────────────────────────────────────
    def student_view(self, db: Session, student: User, expert_id: int, skip: int, limit: int) -> dict:
        """Điểm tổng hợp + đánh giá của chính học viên + danh sách đánh giá đang hiển thị."""
        mine = self._my_review(db, student.id, expert_id)
        items, pagination = self._visible_list(db, expert_id, skip, limit)
        return {
            "summary": self._summary(db, expert_id),
            "can_review": self._is_enrolled(db, student.id, expert_id),
            "my_review": {**self._item(mine), "is_hidden": bool(mine.is_hidden)} if mine else None,
            "items": items,
            "pagination": pagination,
        }

    def save_my_review(self, db: Session, student: User, expert_id: int, rating: int, comment: str | None) -> dict:
        if not self._is_enrolled(db, student.id, expert_id):
            raise ExpertReviewError("Con cần tham gia lớp của giảng viên trước khi đánh giá.", 403)
        comment = _clean_comment(comment)
        review = self._my_review(db, student.id, expert_id)
        created = review is None
        if created:
            review = Review(user_id=student.id, expert_id=expert_id, rating=rating, comment=comment)
            db.add(review)
            db.add(Notification(
                user_id=expert_id,
                title="Có đánh giá mới từ học viên",
                content=f"{student.full_name} vừa đánh giá bạn {rating} sao.",
                type="expert_review",
                url="/expert/reviews",
            ))
        else:
            review.rating = rating
            review.comment = comment
            review.updated_at = datetime.utcnow()
        try:
            db.commit()
        except IntegrityError:
            # Hai lần gửi cùng lúc: lần kia đã tạo → sửa đánh giá đó.
            db.rollback()
            return self.save_my_review(db, student, expert_id, rating, comment)
        db.refresh(review)
        return {"review": {**self._item(review), "is_hidden": bool(review.is_hidden)},
                "created": created, "summary": self._summary(db, expert_id)}

    def delete_my_review(self, db: Session, student: User, expert_id: int) -> dict:
        review = self._my_review(db, student.id, expert_id)
        if review is None:
            raise ExpertReviewError("Con chưa đánh giá giảng viên này.", 404)
        db.delete(review)
        db.commit()
        return {"summary": self._summary(db, expert_id)}

    # ── Giảng viên ───────────────────────────────────────────────────────────
    def expert_view(self, db: Session, expert: User, skip: int, limit: int) -> dict:
        items, pagination = self._visible_list(db, expert.id, skip, limit)
        return {"summary": self._summary(db, expert.id), "items": items, "pagination": pagination}

    # ── Admin ────────────────────────────────────────────────────────────────
    def admin_list(
        self,
        db: Session,
        *,
        status: str = "all",
        expert_id: int | None = None,
        rating: int | None = None,
        search: str | None = None,
        skip: int = 0,
        limit: int = 20,
    ) -> tuple[list[dict], dict, dict]:
        query = (
            db.query(Review)
            .options(joinedload(Review.user), joinedload(Review.expert))
            .filter(Review.expert_id.isnot(None))
        )
        if status == "visible":
            query = query.filter(Review.is_hidden.is_(False))
        elif status == "hidden":
            query = query.filter(Review.is_hidden.is_(True))
        if expert_id:
            query = query.filter(Review.expert_id == expert_id)
        if rating:
            query = query.filter(Review.rating == rating)
        if search and search.strip():
            query = query.filter(Review.comment.ilike(f"%{search.strip()}%"))
        total = query.count()
        rows = query.order_by(Review.created_at.desc(), Review.id.desc()).offset(skip).limit(limit).all()
        counts = dict(
            db.query(Review.is_hidden, func.count(Review.id))
            .filter(Review.expert_id.isnot(None))
            .group_by(Review.is_hidden)
            .all()
        )
        totals = {"all": sum(counts.values()), "visible": counts.get(False, 0), "hidden": counts.get(True, 0)}
        return [self._admin_item(row) for row in rows], _pagination(skip, limit, total), totals

    def _admin_get(self, db: Session, review_id: int) -> Review:
        review = db.query(Review).filter(Review.id == review_id, Review.expert_id.isnot(None)).first()
        if review is None:
            raise ExpertReviewError("Không tìm thấy đánh giá.", 404)
        return review

    def admin_set_hidden(self, db: Session, review_id: int, hidden: bool, reason: str | None) -> dict:
        review = self._admin_get(db, review_id)
        reason = (reason or "").strip() or None
        was_hidden = bool(review.is_hidden)
        review.is_hidden = hidden
        review.hidden_reason = reason if hidden else None
        if hidden and not was_hidden:
            expert_name = review.expert.full_name if review.expert else "giảng viên"
            db.add(Notification(
                user_id=review.user_id,
                title="Nhận xét của con đã bị ẩn",
                content=f"Nhận xét về {expert_name} đã bị quản trị viên ẩn"
                        + (f": {reason}" if reason else ".") + " Con có thể sửa lại nhận xét cho phù hợp.",
                type="expert_review_hidden",
                url="/student/teachers",
            ))
        db.commit()
        db.refresh(review)
        return self._admin_item(review)

    def admin_delete(self, db: Session, review_id: int) -> None:
        db.delete(self._admin_get(db, review_id))
        db.commit()


expert_review_service = ExpertReviewService()
