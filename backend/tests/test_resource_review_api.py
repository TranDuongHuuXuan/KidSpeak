"""Test API Admin duyệt yêu cầu đính kèm học liệu.

Chạy: venv\\Scripts\\python -m unittest tests.test_resource_review_api   (trong thư mục backend)
"""
import unittest

from tests.learning_resource_fixtures import ResourceApiTestMixin

BASE = "/api/admin/resource-requests"


class ResourceReviewApiTests(ResourceApiTestMixin, unittest.TestCase):
    def list(self, **params):
        return self.as_user("admin").get(BASE, params=params).json()

    def test_pending_first_then_newest(self):
        body = self.list()
        statuses = [item["status"] for item in body["data"]]
        self.assertEqual(statuses, ["PENDING", "PENDING", "PENDING", "REJECTED", "APPROVED"])
        pending_names = [item["resource"]["name"] for item in body["data"][:3]]
        self.assertEqual(pending_names, ["Bài hát", "Ảnh mèo", "Ảnh của expert khác"])
        first = body["data"][0]
        self.assertEqual(first["expert"]["email"], "expert@kidspeak.test")
        self.assertTrue(first["resource"]["url"].startswith("https://minio.test/"))

    def test_filters(self):
        self.assertEqual(self.list(status="PENDING")["pagination"]["total"], 3)
        self.assertEqual({i["resource"]["name"] for i in self.list(resource_type="AUDIO")["data"]}, {"Bài hát"})
        self.assertEqual({i["resource"]["name"] for i in self.list(expert_name="Minh")["data"]}, {"Ảnh của expert khác"})
        self.assertEqual(self.list(expert_email="expert@")["pagination"]["total"], 4)
        self.assertEqual(self.as_user("admin").get(BASE, params={"resource_type": "DOCUMENT"}).status_code, 422)

    def test_pending_count(self):
        body = self.as_user("admin").get(f"{BASE}/pending-count").json()
        self.assertEqual(body["data"]["count"], 3)

    def test_approve(self):
        usage_id = self.data["usages"]["cat_pending"]
        response = self.as_user("admin").post(f"{BASE}/{usage_id}/approve")
        self.assertEqual(response.status_code, 200, response.text)
        item = response.json()["data"]
        self.assertEqual(item["status"], "APPROVED")
        self.assertEqual(item["reviewer_name"], "Quản trị viên")
        self.assertIsNotNone(item["reviewed_at"])
        self.assertEqual(self.as_user("admin").post(f"{BASE}/{usage_id}/approve").status_code, 409)
        self.assertEqual(self.as_user("admin").get(f"{BASE}/pending-count").json()["data"]["count"], 2)

    def test_reject_requires_reason_and_is_visible_to_expert(self):
        usage_id = self.data["usages"]["cat_pending"]
        admin = self.as_user("admin")
        self.assertEqual(admin.post(f"{BASE}/{usage_id}/reject", json={"reason": ""}).status_code, 422)
        self.assertEqual(admin.post(f"{BASE}/{usage_id}/reject", json={"reason": "   "}).status_code, 400)
        response = admin.post(f"{BASE}/{usage_id}/reject", json={"reason": " Ảnh bị mờ "})
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["data"]["reject_reason"], "Ảnh bị mờ")

        expert_view = self.as_user("expert").get(
            "/api/expert/learning-resources", params={"status": "REJECTED", "resource_type": "IMAGE"}
        ).json()["data"]
        cat = next(item for item in expert_view if item["name"] == "Ảnh mèo")
        self.assertTrue(cat["reject_status"])
        self.assertEqual(cat["reject_reason"], "Ảnh bị mờ")

    def test_only_admin(self):
        self.assertEqual(self.as_user("expert").get(BASE).status_code, 403)
        usage_id = self.data["usages"]["cat_pending"]
        self.assertEqual(self.as_user("expert").post(f"{BASE}/{usage_id}/approve").status_code, 403)

    def test_unknown_request(self):
        self.assertEqual(self.as_user("admin").post(f"{BASE}/99999/approve").status_code, 404)


if __name__ == "__main__":
    unittest.main()
