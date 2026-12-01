"""Test REST API chat qua FastAPI TestClient (DB SQLite, user giả lập như AuthMiddleware).

Chạy: venv\\Scripts\\python -m unittest tests.test_chat_api   (trong thư mục backend)
"""
import unittest

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.controller.chat_controller import chat_router
from app.core.database import get_db
from app.core.security import get_current_user
from app.service.chat_service import chat_service
from tests.chat_fixtures import load_user, make_session_factory, seed_users


class ChatApiTests(unittest.TestCase):
    def setUp(self):
        chat_service.limits.reset()
        Session = make_session_factory()
        setup_db = Session()
        self.ids = seed_users(setup_db)
        self.users = {key: load_user(setup_db, user_id) for key, user_id in self.ids.items()}
        setup_db.close()
        self.current = None

        app = FastAPI()
        app.include_router(chat_router, prefix="/api")

        def override_db():
            db = Session()
            try:
                yield db
            finally:
                db.close()

        app.dependency_overrides[get_db] = override_db
        app.dependency_overrides[get_current_user] = lambda: self.current
        self.client = TestClient(app)
        self.addCleanup(Session.kw["bind"].dispose)

    def as_user(self, key):
        self.current = self.users[key]
        return self.client

    def test_student_cannot_create_admin_conversation_via_api(self):
        response = self.as_user("student").post(
            "/api/chat/conversations", json={"recipient_id": self.ids["admin"], "initial_message": "Hi"}
        )
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json()["detail"]["code"], "STUDENT_CANNOT_INITIATE_ADMIN")

    def test_full_flow_admin_student(self):
        created = self.as_user("admin").post(
            "/api/chat/conversations",
            json={"recipient_id": self.ids["student"], "initial_message": "Chào con",
                  "client_message_id": "11111111-aaaa"},
        )
        self.assertEqual(created.status_code, 200)
        body = created.json()
        self.assertEqual(body["code"], "201")
        cid = body["data"]["conversation"]["id"]

        client = self.as_user("student")
        self.assertEqual(client.get("/api/chat/unread-count").json()["data"]["unread_count"], 1)
        listed = client.get("/api/chat/conversations").json()["data"]
        self.assertEqual(listed["items"][0]["peer"]["role"], "ADMIN")
        reply = client.post(f"/api/chat/conversations/{cid}/messages", json={"content": "  Dạ con chào  "})
        self.assertEqual(reply.json()["data"]["content"], "Dạ con chào")
        self.assertEqual(client.post(f"/api/chat/conversations/{cid}/read", json={}).status_code, 200)
        self.assertEqual(client.get("/api/chat/unread-count").json()["data"]["unread_count"], 0)
        history = client.get(f"/api/chat/conversations/{cid}/messages?limit=10").json()["data"]
        self.assertEqual([m["content"] for m in history["items"]], ["Chào con", "Dạ con chào"])

    def test_outsider_gets_404(self):
        cid = self.as_user("admin").post(
            "/api/chat/conversations", json={"recipient_id": self.ids["expert"]}
        ).json()["data"]["conversation"]["id"]
        client = self.as_user("student2")
        self.assertEqual(client.get(f"/api/chat/conversations/{cid}").status_code, 404)
        self.assertEqual(client.get(f"/api/chat/conversations/{cid}/messages").status_code, 404)
        self.assertEqual(
            client.post(f"/api/chat/conversations/{cid}/messages", json={"content": "x"}).status_code, 404
        )

    def test_validation(self):
        client = self.as_user("admin")
        cid = client.post("/api/chat/conversations", json={"recipient_id": self.ids["expert"]}).json()["data"][
            "conversation"]["id"]
        cases = [
            {"content": "   "},
            {"content": "x" * 5001},
            {"content": "ok", "sender_id": self.ids["expert"]},  # không cho phép tự khai người gửi
            {"content": "ok", "client_message_id": "bad id!"},
        ]
        for payload in cases:
            with self.subTest(payload=str(payload)[:40]):
                response = client.post(f"/api/chat/conversations/{cid}/messages", json=payload)
                self.assertEqual(response.status_code, 422)

    def test_recall_and_hide_endpoints(self):
        client = self.as_user("admin")
        created = client.post(
            "/api/chat/conversations", json={"recipient_id": self.ids["expert"], "initial_message": "Thu hồi"}
        ).json()["data"]
        message_id = created["message"]["id"]
        self.assertEqual(self.as_user("expert").post(f"/api/chat/messages/{message_id}/recall").status_code, 403)
        recalled = self.as_user("admin").post(f"/api/chat/messages/{message_id}/recall")
        self.assertTrue(recalled.json()["data"]["is_recalled"])
        self.assertEqual(self.as_user("expert").delete(f"/api/chat/messages/{message_id}").status_code, 200)

    def test_contacts_role_filter(self):
        response = self.as_user("student").get("/api/chat/contacts?role=ADMIN")
        self.assertEqual(response.status_code, 403)
        experts = self.as_user("student").get("/api/chat/contacts").json()["data"]["items"]
        self.assertTrue(all(item["role"] == "EXPERT" for item in experts))
        self.assertNotIn("email", experts[0])


if __name__ == "__main__":
    unittest.main()
