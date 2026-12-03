"""Lộ trình học tập: lõi tính tiến độ (bước 2) + API giảng viên (bước 3).

Expert = "expert" (có liên kết với "student"), "expert2" không liên kết (tests/chat_fixtures.seed_users).
Chạy: venv\\Scripts\\python -m unittest tests.test_learning_path   (trong thư mục backend)
"""
import unittest

from fastapi import FastAPI, Request
from fastapi.testclient import TestClient

from app.controller.expert_learning_path_controller import expert_learning_path_router
from app.controller.student_learning_path_controller import student_learning_path_router
from app.core.database import get_db
from app.core.security import get_current_user
from app.models.learning_path import LearningPath
from app.models.learning_path_topic import LearningPathTopic
from app.models.lesson import Lesson
from app.models.notification import Notification
from app.models.practice_detail import PracticeDetail
from app.models.practice_session import PracticeSession
from app.models.student_learning_path import StudentLearningPath
from app.models.student_teacher import StudentTeacher
from app.models.student_topic_progress import StudentTopicProgress
from app.models.vocabulary import Vocabulary
from app.service.learning_path_progress_service import (
    ensure_standard_paths,
    learning_path_progress_service as progress,
)
from tests.chat_fixtures import load_user, make_session_factory, seed_users


class LearningPathTestBase(unittest.TestCase):
    def setUp(self):
        self.Session = make_session_factory()
        self.db = self.Session()
        self.addCleanup(self.Session.kw["bind"].dispose)
        self.addCleanup(self.db.close)
        self.ids = seed_users(self.db)
        self.expert, self.student = self.ids["expert"], self.ids["student"]

    # ── dữ liệu mẫu ──────────────────────────────────────────────────────────
    def make_lesson(self, title, words=2, creator="expert", approved=True):
        lesson = Lesson(
            creator_id=self.ids[creator], title=title, level="BEGINNER",
            approval_status="approved" if approved else "pending", is_active=approved,
        )
        self.db.add(lesson)
        self.db.flush()
        vocab = [Vocabulary(lesson_id=lesson.id, word=f"{title}-{i}", approval_status="approved")
                 for i in range(words)]
        self.db.add_all(vocab)
        self.db.commit()
        return lesson.id, [v.id for v in vocab]

    def set_topics(self, path_id, lesson_ids, optional=()):
        path = self.db.get(LearningPath, path_id)
        for index, lesson_id in enumerate(lesson_ids, start=1):
            path.topics.append(LearningPathTopic(lesson_id=lesson_id, order=index,
                                                 is_optional=lesson_id in optional))
        self.db.commit()

    def standard(self, level):
        return next(p for p in ensure_standard_paths(self.db, self.expert) if p.level == level)

    def practice(self, vocab_id, score, student=None):
        student_id = student or self.student
        session = PracticeSession(user_id=student_id)
        self.db.add(session)
        self.db.flush()
        self.db.add(PracticeDetail(session_id=session.id, vocabulary_id=vocab_id, overall_score=score))
        self.db.flush()
        progress.on_practice_saved(self.db, student_id, vocab_id)
        self.db.commit()

    def enrollment(self, path_id, student=None):
        return self.db.query(StudentLearningPath).filter_by(
            student_id=student or self.student, path_id=path_id).one()


class ProgressCoreTests(LearningPathTestBase):
    """Bước 2."""

    def setUp(self):
        super().setUp()
        self.l1, self.v1 = self.make_lesson("Chào hỏi", 2)
        self.l2, self.v2 = self.make_lesson("Gia đình", 2)
        self.extra, self.vx = self.make_lesson("Bài hát", 1)
        self.basic = self.standard("BASIC")
        self.set_topics(self.basic.id, [self.l1, self.l2, self.extra], optional={self.extra})
        progress.open_level(self.db, self.student, self.expert, "BASIC")
        self.db.commit()

    def test_topic_progress_uses_best_score_and_threshold(self):
        self.practice(self.v1[0], 40)      # < 50: chưa xong
        row = self.db.query(StudentTopicProgress).filter_by(student_id=self.student, lesson_id=self.l1).one()
        self.assertEqual((row.completed_words, row.total_words, row.status), (0, 2, "IN_PROGRESS"))
        self.practice(self.v1[0], 90)      # điểm cao nhất 90 → xong
        self.practice(self.v1[0], 30)      # luyện kém hơn không làm mất
        self.db.refresh(row)
        self.assertEqual(row.completed_words, 1)
        self.assertEqual(row.avg_score, 90)

    def test_path_progress_current_topic_and_optional_ignored(self):
        enrollment = self.enrollment(self.basic.id)
        first_topic = next(t for t in self.basic.topics if t.lesson_id == self.l1)
        self.practice(self.vx[0], 100)     # bài mở rộng: không tính tiến độ
        self.db.refresh(enrollment)
        self.assertEqual(enrollment.progress, 0)
        self.practice(self.v1[0], 80)
        self.practice(self.v1[1], 80)
        self.db.refresh(enrollment)
        self.assertEqual(enrollment.progress, 50)
        self.assertEqual(enrollment.status, "IN_PROGRESS")
        self.assertNotEqual(enrollment.current_topic_id, first_topic.id)
        second = self.db.get(LearningPathTopic, enrollment.current_topic_id)
        self.assertEqual(second.lesson_id, self.l2)

    def test_level_up_opens_next_level_and_notifies(self):
        for vocab_id in self.v1 + self.v2:
            self.practice(vocab_id, 85)
        basic = self.enrollment(self.basic.id)
        self.assertEqual((basic.status, basic.progress), ("COMPLETED", 100))
        intermediate = self.enrollment(self.standard("INTERMEDIATE").id)
        self.assertEqual(intermediate.status, "NOT_STARTED")   # cấp chưa có bài vẫn được mở
        self.assertIsNone(intermediate.current_topic_id)
        notified = {n.user_id for n in self.db.query(Notification).filter_by(type="learning_path")}
        self.assertEqual(notified, {self.student, self.expert})
        # Cấp Nâng cao vẫn còn khóa
        self.assertIsNone(self.db.query(StudentLearningPath).filter_by(
            student_id=self.student, path_id=self.standard("ADVANCED").id).first())

    def test_no_level_up_below_avg_until_student_improves(self):
        for vocab_id in self.v1 + self.v2:
            self.practice(vocab_id, 60)    # xong hết từ (≥ 50) nhưng TB 60 < 70
        basic = self.enrollment(self.basic.id)
        self.assertEqual((basic.progress, basic.status), (100, "IN_PROGRESS"))
        for vocab_id in self.v1 + self.v2:
            self.practice(vocab_id, 90)
        self.db.refresh(basic)
        self.assertEqual(basic.status, "COMPLETED")

    def test_editing_topics_recalculates_all_students(self):
        for vocab_id in self.v1:
            self.practice(vocab_id, 90)
        l3, _ = self.make_lesson("Số đếm", 1)
        self.set_topics(self.basic.id, [l3])
        self.db.expire_all()
        progress.recalculate_path_for_all_students(self.db, self.basic.id)
        self.db.commit()
        self.assertAlmostEqual(self.enrollment(self.basic.id).progress, 33.33, places=2)


class ApiTestBase(LearningPathTestBase):
    """Khung gọi API (không chứa test)."""

    def setUp(self):
        super().setUp()
        self.users = {key: load_user(self.db, uid) for key, uid in self.ids.items()}
        self.current = self.users["expert"]
        app = FastAPI()

        @app.middleware("http")
        async def attach_user(request: Request, call_next):
            request.state.user = self.current
            return await call_next(request)

        app.include_router(expert_learning_path_router, prefix="/api")
        app.include_router(student_learning_path_router, prefix="/api")

        def override_db():
            session = self.Session()
            try:
                yield session
            finally:
                session.close()

        app.dependency_overrides[get_db] = override_db
        app.dependency_overrides[get_current_user] = lambda: self.current
        self.client = TestClient(app)


class ExpertApiTests(ApiTestBase):
    """Bước 3."""

    def test_list_creates_three_standard_paths(self):
        res = self.client.get("/api/expert/learning-paths")
        self.assertEqual(res.status_code, 200)
        levels = [p["level"] for p in res.json()["data"] if p["path_type"] == "STANDARD"]
        self.assertEqual(levels, ["BASIC", "INTERMEDIATE", "ADVANCED"])
        self.client.get("/api/expert/learning-paths")   # idempotent
        self.assertEqual(self.db.query(LearningPath).filter_by(expert_id=self.expert).count(), 3)

    def test_topics_only_own_approved_lessons(self):
        own, _ = self.make_lesson("Của tôi")
        shared, _ = self.make_lesson("Admin", creator="admin")
        foreign, _ = self.make_lesson("Của B", creator="expert2")
        pending, _ = self.make_lesson("Chưa duyệt", approved=False)
        path_id = self.standard("BASIC").id
        self.db.commit()
        url = f"/api/expert/learning-paths/{path_id}/topics"
        own2, _ = self.make_lesson("Của tôi 2")
        for bad in (foreign, pending, shared):  # bài do Admin tạo cũng không còn dùng chung
            res = self.client.put(url, json={"topics": [{"lesson_id": bad}]})
            self.assertEqual(res.status_code, 400, bad)
        res = self.client.put(url, json={"topics": [
            {"lesson_id": own2}, {"lesson_id": own, "is_optional": True}]})
        self.assertEqual(res.status_code, 200, res.text)
        topics = res.json()["data"]["topics"]
        self.assertEqual([(t["lesson_id"], t["order"], t["is_optional"]) for t in topics],
                         [(own2, 1, False), (own, 2, True)])
        # sắp xếp lại + bỏ bài
        res = self.client.put(url, json={"topics": [{"lesson_id": own}]})
        self.assertEqual([t["lesson_id"] for t in res.json()["data"]["topics"]], [own])
        items = {i["id"]: i for i in self.client.get(
            "/api/expert/learning-paths/selectable-lessons").json()["data"]}
        self.assertEqual({k for k, v in items.items() if v["selectable"]}, {own, own2})
        self.assertNotIn(shared, items)
        # Bài của mình chưa duyệt vẫn hiện (mờ) kèm lý do; bài của giảng viên khác thì không.
        self.assertEqual(items[pending]["unavailable_reason"], "Đang chờ Admin duyệt")
        self.assertNotIn(foreign, items)

    def test_lesson_without_approved_words_or_audio_cannot_be_added(self):
        empty, _ = self.make_lesson("Chưa có từ", words=0)
        broken, vocab = self.make_lesson("Lỗi âm thanh", words=1)
        lesson = self.db.get(Lesson, broken)
        lesson.is_active = False
        self.db.get(Vocabulary, vocab[0]).normal_audio_status = "failed"
        self.db.commit()
        path_id = self.standard("BASIC").id
        self.db.commit()
        for bad in (empty, broken):
            res = self.client.put(f"/api/expert/learning-paths/{path_id}/topics",
                                  json={"topics": [{"lesson_id": bad}]})
            self.assertEqual(res.status_code, 400, bad)
        items = {i["id"]: i for i in self.client.get(
            "/api/expert/learning-paths/selectable-lessons").json()["data"]}
        self.assertEqual(items[empty]["unavailable_reason"], "Chưa có từ vựng được duyệt")
        self.assertEqual(items[broken]["unavailable_reason"], "Lỗi tạo âm thanh — hãy tạo lại âm thanh")
        self.assertFalse(items[empty]["selectable"])

    def test_assign_level_skips_lower_levels(self):
        res = self.client.post(f"/api/expert/students/{self.student}/learning-paths/level",
                               json={"level": "INTERMEDIATE"})
        self.assertEqual(res.status_code, 200, res.text)
        by_level = {p["level"]: p for p in res.json()["data"]}
        self.assertEqual(by_level["BASIC"]["status"], "SKIPPED")
        self.assertEqual(by_level["INTERMEDIATE"]["status"], "NOT_STARTED")
        self.assertFalse(by_level["INTERMEDIATE"]["has_topics"])   # "Cô đang chuẩn bị nội dung"
        self.assertNotIn("ADVANCED", by_level)
        again = self.client.post(f"/api/expert/students/{self.student}/learning-paths/level",
                                 json={"level": "BASIC"})
        self.assertEqual(again.status_code, 409)

    def test_personal_paths_limit_and_ownership(self):
        url = "/api/expert/learning-paths/personal"
        created = [self.client.post(url, json={"student_id": self.student, "title": f"Riêng {i}"})
                   for i in range(3)]
        self.assertTrue(all(r.status_code == 201 for r in created))
        self.assertEqual(self.client.post(url, json={"student_id": self.student, "title": "4"}).status_code, 409)
        first = created[0].json()["data"]["id"]
        self.assertEqual(self.client.post(f"/api/expert/learning-paths/{first}/archive").status_code, 200)
        self.assertEqual(self.client.post(url, json={"student_id": self.student, "title": "4"}).status_code, 201)
        # Học viên không do mình phụ trách
        self.assertEqual(self.client.post(url, json={"student_id": self.ids["student2"], "title": "x"}).status_code, 404)
        # Giảng viên khác không xem / sửa được
        self.current = self.users["expert2"]
        self.assertEqual(self.client.get(f"/api/expert/learning-paths/{first}").status_code, 404)

    def test_unlinking_student_archives_paths(self):
        self.client.post(f"/api/expert/students/{self.student}/learning-paths/level", json={"level": "BASIC"})
        personal = self.client.post("/api/expert/learning-paths/personal",
                                    json={"student_id": self.student, "title": "Riêng"}).json()["data"]["id"]
        link = self.db.query(StudentTeacher).filter_by(teacher_id=self.expert, student_id=self.student).one()
        self.db.delete(link)
        self.db.commit()
        self.db.expire_all()
        self.assertEqual(self.db.get(LearningPath, personal).status, "ARCHIVED")
        statuses = {e.status for e in self.db.query(StudentLearningPath).filter_by(
            expert_id=self.expert, student_id=self.student)}
        self.assertEqual(statuses, {"ARCHIVED"})

    def test_student_progress_shows_locked_topics(self):
        lessons = [self.make_lesson(f"Bài {i}", 1) for i in range(3)]
        basic = self.standard("BASIC")
        self.set_topics(basic.id, [lid for lid, _ in lessons])
        self.client.post(f"/api/expert/students/{self.student}/learning-paths/level", json={"level": "BASIC"})
        self.practice(lessons[0][1][0], 60)
        data = self.client.get(f"/api/expert/students/{self.student}/learning-paths").json()["data"][0]
        self.assertEqual([t["is_locked"] for t in data["topics"]], [False, False, True])
        self.assertEqual([t["status"] for t in data["topics"]], ["COMPLETED", "NOT_STARTED", "NOT_STARTED"])
        self.assertAlmostEqual(data["progress"], 33.33, places=2)


class StudentApiTests(ApiTestBase):
    """Bước 4 — dùng lại khung test API, đăng nhập bằng học viên."""

    def setUp(self):
        super().setUp()
        self.lessons = [self.make_lesson(f"Bài {i}", 1) for i in range(3)]
        self.extra, _ = self.make_lesson("Bài hát", 1)
        self.basic = self.standard("BASIC")
        self.set_topics(self.basic.id, [lid for lid, _ in self.lessons] + [self.extra], optional={self.extra})
        self.client.post(f"/api/expert/students/{self.student}/learning-paths/level", json={"level": "BASIC"})
        self.current = self.users["student"]

    def topic_id(self, lesson_id):
        return self.db.query(LearningPathTopic).filter_by(path_id=self.basic.id, lesson_id=lesson_id).one().id

    def test_overview_groups_by_expert_with_level_bar_and_continue_card(self):
        self.practice(self.lessons[0][1][0], 80)
        data = self.client.get("/api/student/learning-paths").json()["data"]
        self.assertEqual(len(data["experts"]), 1)
        group = data["experts"][0]
        self.assertEqual([lv["status"] for lv in group["levels"]], ["IN_PROGRESS", "LOCKED", "LOCKED"])
        self.assertEqual(group["current_level"], "BASIC")
        self.assertEqual(group["current_path"]["completed_topics"], 1)
        card = data["continue_learning"]
        self.assertEqual(card["lesson_id"], self.lessons[1][0])

    def test_detail_marks_locked_and_extra_topics(self):
        data = self.client.get(f"/api/student/learning-paths/{self.basic.id}").json()["data"]
        self.assertEqual([t["status"] for t in data["main_topics"]], ["NOT_STARTED", "LOCKED", "LOCKED"])
        self.assertEqual([t["lesson_id"] for t in data["extra_topics"]], [self.extra])

    def test_backend_blocks_locked_topic_and_level(self):
        base = f"/api/student/learning-paths/{self.basic.id}/topics"
        self.assertEqual(self.client.get(f"{base}/{self.topic_id(self.lessons[0][0])}").status_code, 200)
        self.assertEqual(self.client.get(f"{base}/{self.topic_id(self.lessons[1][0])}").status_code, 403)
        self.assertEqual(self.client.get(f"{base}/{self.topic_id(self.extra)}").status_code, 200)  # bài thêm luôn mở
        locked_level = self.standard("INTERMEDIATE").id
        self.db.commit()
        self.assertEqual(self.client.get(f"/api/student/learning-paths/{locked_level}").status_code, 403)
        # Học xong bài 0 → bài 1 mở
        self.practice(self.lessons[0][1][0], 80)
        self.assertEqual(self.client.get(f"{base}/{self.topic_id(self.lessons[1][0])}").status_code, 200)

    def test_draft_personal_path_hidden_until_active(self):
        self.current = self.users["expert"]
        own, _ = self.make_lesson("Riêng")
        path = self.client.post("/api/expert/learning-paths/personal",
                                json={"student_id": self.student, "title": "Riêng"}).json()["data"]["id"]
        self.client.put(f"/api/expert/learning-paths/{path}/topics", json={"topics": [{"lesson_id": own}]})
        self.current = self.users["student"]
        self.assertEqual(self.client.get(f"/api/student/learning-paths/{path}").status_code, 404)
        self.current = self.users["expert"]
        self.client.patch(f"/api/expert/learning-paths/{path}", json={"status": "ACTIVE"})
        self.current = self.users["student"]
        self.assertEqual(self.client.get(f"/api/student/learning-paths/{path}").status_code, 200)
        personal = self.client.get("/api/student/learning-paths").json()["data"]["experts"][0]["personal_paths"]
        self.assertEqual([p["path_id"] for p in personal], [path])

    def test_other_students_cannot_see_path(self):
        self.current = self.users["student2"]
        self.assertEqual(self.client.get(f"/api/student/learning-paths/{self.basic.id}").status_code, 404)
        self.assertEqual(self.client.get("/api/student/learning-paths").json()["data"]["experts"], [])


if __name__ == "__main__":
    unittest.main()
