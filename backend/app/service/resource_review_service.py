"""Admin duyệt các yêu cầu đính kèm học liệu (chỉ hình ảnh, âm thanh, video)."""
from datetime import datetime

from sqlalchemy.orm import Session

from app.models.resource_usage import USAGE_APPROVED, USAGE_PENDING, USAGE_REJECTED
from app.repository.learning_resource_repository import learning_resource_repository
from app.service import expert_notification_service as expert_notify
from app.schemas.learning_resource_schema import ResourceReviewItem, ReviewExpertInfo, ReviewResourceInfo
from app.service.learning_resource_service import (
    LearningResourceError,
    describe_usages,
    learning_resource_service,
    pagination_info,
    sync_resource_reject,
)


class ResourceReviewService:
    def __init__(self, repository=learning_resource_repository, resources=learning_resource_service):
        self.repository = repository
        self.resources = resources  # dùng chung cách ký URL xem trước

    def list(self, db: Session, *, expert_name, expert_email, status, resource_type, skip, limit):
        rows, total = self.repository.list_review_requests(
            db,
            expert_name=(expert_name or "").strip() or None,
            expert_email=(expert_email or "").strip() or None,
            status=status,
            resource_type=resource_type,
            skip=skip,
            limit=limit,
        )
        return self._to_items(db, rows), pagination_info(skip, limit, total)

    def pending_count(self, db: Session) -> int:
        return self.repository.count_pending_reviews(db)

    def approve(self, db: Session, admin_id: int, usage_id: int) -> ResourceReviewItem:
        usage, resource, _expert = self._get_pending(db, usage_id)
        usage.status = USAGE_APPROVED
        usage.reject_reason = None
        self._stamp(usage, admin_id)
        sync_resource_reject(db, resource, self.repository)
        expert_notify.resource_reviewed(db, resource.expert_id, resource.name, approved=True)
        db.commit()
        return self._reload(db, usage_id)

    def reject(self, db: Session, admin_id: int, usage_id: int, reason: str) -> ResourceReviewItem:
        clean_reason = (reason or "").strip()
        if not clean_reason:
            raise LearningResourceError("Vui lòng nhập lý do từ chối.")
        usage, resource, _expert = self._get_pending(db, usage_id)
        usage.status = USAGE_REJECTED
        usage.reject_reason = clean_reason
        self._stamp(usage, admin_id)
        sync_resource_reject(db, resource, self.repository)
        expert_notify.resource_reviewed(db, resource.expert_id, resource.name, approved=False, reason=clean_reason)
        db.commit()
        return self._reload(db, usage_id)

    # ── Helpers ──────────────────────────────────────────────────────────────
    def _get_pending(self, db: Session, usage_id: int):
        row = self.repository.get_review_request(db, usage_id, lock=True)
        if row is None:
            raise LearningResourceError("Không tìm thấy yêu cầu duyệt.", 404)
        if row[0].status != USAGE_PENDING:
            raise LearningResourceError("Yêu cầu này đã được xử lý trước đó.", 409)
        return row

    @staticmethod
    def _stamp(usage, admin_id: int) -> None:
        usage.reviewed_by = admin_id
        usage.reviewed_at = datetime.utcnow()

    def _reload(self, db: Session, usage_id: int) -> ResourceReviewItem:
        return self._to_items(db, [self.repository.get_review_request(db, usage_id)])[0]

    def _to_items(self, db: Session, rows) -> list[ResourceReviewItem]:
        described = describe_usages(db, [usage for usage, _r, _u in rows], self.repository)
        reviewers = self.repository.reviewer_names(db, {u.reviewed_by for u, _r, _e in rows if u.reviewed_by})
        items = []
        for usage, resource, expert in rows:
            items.append(ResourceReviewItem(
                **described[usage.id].model_dump(),
                reviewer_name=reviewers.get(usage.reviewed_by),
                resource=ReviewResourceInfo(
                    id=resource.id,
                    name=resource.name,
                    resource_type=resource.resource_type,
                    mime_type=resource.mime_type,
                    file_size=resource.file_size,
                    created_at=resource.created_at,
                    url=self.resources.sign(resource.object_key),
                ),
                expert=ReviewExpertInfo(id=expert.id, full_name=expert.full_name, email=expert.email),
            ))
        return items


resource_review_service = ResourceReviewService()
