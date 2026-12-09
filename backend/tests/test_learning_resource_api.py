"""Test API Kho học liệu của Expert: danh sách, tạo, đính kèm, gửi duyệt lại.

Chạy: venv\\Scripts\\python -m unittest tests.test_learning_resource_api   (trong thư mục backend)
"""
import unittest

from tests.learning_resource_fixtures import ResourceApiTestMixin, png_bytes, zip_bytes

BASE = "/api/expert/learning-resources"


class LearningResourceListTests(ResourceApiTestMixin, unittest.TestCase):
    def names(self, **params):
        body = self.as_user("expert").get(BASE, params=params).json()
        return {item["name"] for item in body["data"]}, body

    def test_list_by_type_only_returns_own_resources(self):
        names, body = self.names(resource_type="IMAGE")
        self.assertEqual(names, {"Ảnh mèo", "Ảnh cầu vồng", "Ảnh chưa dùng", "Ảnh bị từ chối"})
        self.assertEqual(body["pagination"]["total"], 4)
        self.assertTrue(all(item["url"].startswith("https://minio.test/") for item in body["data"]))

    def test_filter_by_status_of_latest_request(self):
        self.assertEqual(self.names(resource_type="IMAGE", status="UNUSED")[0], {"Ảnh chưa dùng"})
        self.assertEqual(self.names(resource_type="IMAGE", status="PENDING")[0], {"Ảnh mèo"})
        self.assertEqual(self.names(resource_type="IMAGE", status="APPROVED")[0], {"Ảnh cầu vồng"})
        rejected = self.names(resource_type="IMAGE", status="REJECTED")[1]["data"]
        self.assertEqual([item["reject_reason"] for item in rejected], ["Mờ"])

    def test_filter_by_category_and_lesson(self):
        cats, lessons = self.data["categories"], self.data["lessons"]
        self.assertEqual(self.names(category_id=cats["animals"])[0], {"Ảnh mèo"})
        # chủ đề Màu sắc: đính kèm qua bài học + đính kèm thẳng vào chủ đề
        self.assertEqual(self.names(category_id=cats["colors"])[0], {"Ảnh cầu vồng", "Ảnh bị từ chối"})
        self.assertEqual(self.names(lesson_id=lessons["pets"])[0], {"Ảnh mèo"})
        self.assertEqual(self.names(lesson_id=lessons["rainbow"])[0], {"Ảnh cầu vồng"})

    def test_usage_details_include_names_and_status(self):
        data = self.names(lesson_id=self.data["lessons"]["pets"])[1]["data"]
        usage = data[0]["usages"][0]
        self.assertEqual(usage["target_type"], "VOCABULARY")
        self.assertEqual(usage["target_name"], "Cat")
        self.assertEqual(usage["lesson_title"], "Thú cưng")
        self.assertEqual(usage["category_name"], "Động vật")
        self.assertEqual(usage["status"], "PENDING")
        self.assertIn("submitted_at", usage)

    def test_pagination(self):
        body = self.names(resource_type="IMAGE", skip=3, limit=2)[1]
        self.assertEqual(len(body["data"]), 1)
        self.assertTrue(body["pagination"]["has_prev"])
        self.assertFalse(body["pagination"]["has_next"])

    def test_summary_counts_per_type(self):
        body = self.as_user("expert").get(f"{BASE}/summary").json()
        counts = {item["resource_type"]: item["count"] for item in body["data"]}
        self.assertEqual(counts["IMAGE"], 4)
        self.assertEqual(counts["DOCUMENT"], 1)
        self.assertEqual(counts["VIDEO"], 0)
        self.assertEqual(len(counts), 6)

    def test_non_expert_is_forbidden(self):
        self.assertEqual(self.as_user("student").get(BASE).status_code, 403)


class LearningResourceCreateTests(ResourceApiTestMixin, unittest.TestCase):
    def create(self, name, resource_type, filename, data, content_type="application/octet-stream"):
        return self.as_user("expert").post(
            BASE,
            data={"name": name, "resource_type": resource_type},
            files={"file": (filename, data, content_type)},
        )

    def test_create_image_uploads_and_saves(self):
        response = self.create("  Ảnh con chó ", "IMAGE", "dog.png", png_bytes(), "image/png")
        self.assertEqual(response.status_code, 201, response.text)
        item = response.json()["data"]
        self.assertEqual(item["name"], "Ảnh con chó")
        self.assertEqual(item["mime_type"], "image/png")
        self.assertEqual(item["status"], "UNUSED")
        [object_key] = self.storage.objects
        self.assertTrue(object_key.startswith(f"learning-resources/{self.ids['expert']}/image/"))
        self.assertNotIn("dog", object_key)

    def test_create_archive(self):
        response = self.create("Bộ học liệu", "ARCHIVE", "bo.zip", zip_bytes())
        self.assertEqual(response.status_code, 201, response.text)
        self.assertEqual(response.json()["data"]["mime_type"], "application/zip")

    def test_create_rejects_extension_of_other_type(self):
        self.assertEqual(self.create("Sai loại", "IMAGE", "file.zip", zip_bytes()).status_code, 415)
        self.assertEqual(self.storage.objects, {})

    def test_create_rejects_fake_content(self):
        self.assertEqual(self.create("Giả mạo", "ARCHIVE", "fake.zip", b"not a zip").status_code, 400)
        self.assertEqual(self.storage.objects, {})

    def test_create_reports_storage_outage(self):
        self.storage.fail_put = True
        self.assertEqual(self.create("Ảnh", "IMAGE", "a.png", png_bytes(), "image/png").status_code, 502)


class LearningResourceUpdateTests(ResourceApiTestMixin, unittest.TestCase):
    def update(self, resource_key, name=None, file=None, user="expert"):
        resource_id = self.data["resources"][resource_key]
        data = {"name": name} if name is not None else {}
        files = {"file": file} if file is not None else None
        return self.as_user(user).patch(f"{BASE}/{resource_id}", data=data, files=files)

    def test_rename_only_keeps_file(self):
        response = self.update("unused_image", name="  Ảnh mới  ")
        self.assertEqual(response.status_code, 200, response.text)
        item = response.json()["data"]
        self.assertEqual(item["name"], "Ảnh mới")
        self.assertEqual(item["url"], "https://minio.test/k/3.png")
        self.assertEqual(self.storage.objects, {})

    def test_replace_file_uploads_new_object_and_deletes_old(self):
        response = self.update("unused_image", file=("new.png", png_bytes(), "image/png"))
        self.assertEqual(response.status_code, 200, response.text)
        item = response.json()["data"]
        [new_key] = self.storage.objects
        self.assertEqual(item["url"], f"https://minio.test/{new_key}")
        self.assertEqual(item["file_size"], len(png_bytes()))
        self.assertEqual(self.storage.deleted, ["k/3.png"])

    def test_approved_resource_is_locked_for_update(self):
        replaced = self.update("rainbow_image", file=("new.png", png_bytes(), "image/png"))
        self.assertEqual(replaced.status_code, 409)
        self.assertIn("chỉ có thể xóa", replaced.json()["detail"])
        self.assertEqual(self.update("rainbow_image", name="Tên khác").status_code, 409)
        self.assertEqual(self.storage.objects, {})

    def test_rejected_resource_stays_rejected_after_new_file(self):
        response = self.update("rejected_image", file=("new.png", png_bytes(), "image/png"))
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["data"]["status"], "REJECTED")

    def test_update_rules(self):
        self.assertEqual(self.update("cat_image", name="X").status_code, 409)  # đang chờ duyệt
        self.assertEqual(self.update("other", name="X").status_code, 404)
        self.assertEqual(self.update("unused_image").status_code, 400)  # không có gì để đổi
        bad = self.update("unused_image", file=("a.zip", zip_bytes(), "application/zip"))
        self.assertEqual(bad.status_code, 415)
        self.assertEqual(self.storage.objects, {})
        self.assertEqual(self.storage.deleted, [])

    def test_storage_failure_keeps_old_file(self):
        self.storage.fail_put = True
        response = self.update("unused_image", file=("new.png", png_bytes(), "image/png"))
        self.assertEqual(response.status_code, 502)
        item = self.as_user("expert").get(BASE, params={"status": "UNUSED", "resource_type": "IMAGE"}).json()["data"][0]
        self.assertEqual(item["url"], "https://minio.test/k/3.png")


class LearningResourceDeleteTests(ResourceApiTestMixin, unittest.TestCase):
    def delete(self, resource_key, user="expert"):
        return self.as_user(user).delete(f"{BASE}/{self.data['resources'][resource_key]}")

    def test_delete_approved_resource_removes_record_usages_and_file(self):
        response = self.delete("rainbow_image")
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(self.storage.deleted, ["k/2.png"])
        names = {i["name"] for i in self.as_user("expert").get(BASE, params={"resource_type": "IMAGE"}).json()["data"]}
        self.assertNotIn("Ảnh cầu vồng", names)
        # lần đính kèm của học liệu cũng biến mất khỏi danh sách duyệt của Admin
        admin_names = {
            i["resource"]["name"] for i in self.as_user("admin").get("/api/admin/resource-requests").json()["data"]
        }
        self.assertNotIn("Ảnh cầu vồng", admin_names)
        counts = {i["resource_type"]: i["count"] for i in self.as_user("expert").get(f"{BASE}/summary").json()["data"]}
        self.assertEqual(counts["IMAGE"], 3)

    def test_delete_rules(self):
        self.assertEqual(self.delete("cat_image").status_code, 409)  # đang chờ duyệt
        self.assertEqual(self.delete("other").status_code, 404)  # của expert khác
        self.assertEqual(self.delete("unused_image").status_code, 200)
        self.assertEqual(self.delete("unused_image").status_code, 404)  # đã xóa
        self.assertEqual(self.as_user("student").delete(f"{BASE}/{self.data['resources']['document']}").status_code, 403)


class LearningResourceAttachTests(ResourceApiTestMixin, unittest.TestCase):
    def attach(self, resource_key, target_type, target_id, user="expert"):
        resource_id = self.data["resources"][resource_key]
        return self.as_user(user).post(
            f"{BASE}/{resource_id}/attachments", json={"target_type": target_type, "target_id": target_id},
        )

    def test_vocabulary_options_of_category(self):
        body = self.as_user("expert").get(f"{BASE}/categories/{self.data['categories']['animals']}/vocabularies").json()
        self.assertEqual([v["word"] for v in body["data"]], ["Cat", "Dog"])
        self.assertEqual(body["data"][0]["lesson_title"], "Thú cưng")
        searched = self.as_user("expert").get(
            f"{BASE}/categories/{self.data['categories']['animals']}/vocabularies", params={"search": "do"}
        ).json()
        self.assertEqual([v["word"] for v in searched["data"]], ["Dog"])
        # Bước 3: chỉ từ vựng của bài học đã chọn
        by_lesson = self.as_user("expert").get(
            f"{BASE}/categories/{self.data['categories']['animals']}/vocabularies",
            params={"lesson_id": self.data["lessons"]["rainbow"]},
        ).json()
        self.assertEqual(by_lesson["data"], [])
        by_lesson = self.as_user("expert").get(
            f"{BASE}/categories/{self.data['categories']['animals']}/vocabularies",
            params={"lesson_id": self.data["lessons"]["pets"], "search": "c"},
        ).json()
        self.assertEqual([v["word"] for v in by_lesson["data"]], ["Cat"])

    def test_attach_to_category_creates_pending_request(self):
        response = self.attach("unused_image", "CATEGORY", self.data["categories"]["family"])
        self.assertEqual(response.status_code, 201, response.text)
        item = response.json()["data"]
        self.assertEqual(item["status"], "PENDING")
        self.assertEqual(item["usages"][0]["target_name"], "Gia đình")

    def test_attach_to_vocabulary(self):
        response = self.attach("unused_image", "VOCABULARY", self.data["vocab"]["dog"])
        self.assertEqual(response.status_code, 201, response.text)
        usage = response.json()["data"]["usages"][0]
        self.assertEqual((usage["target_name"], usage["lesson_title"], usage["category_name"]), ("Dog", "Thú cưng", "Động vật"))

    def test_attach_same_target_while_pending_conflicts(self):
        self.assertEqual(self.attach("cat_image", "VOCABULARY", self.data["vocab"]["cat"]).status_code, 409)

    def test_approved_resource_cannot_be_attached_again(self):
        response = self.attach("rainbow_image", "VOCABULARY", self.data["vocab"]["red"])
        self.assertEqual(response.status_code, 409)
        self.assertIn("chỉ có thể xóa", response.json()["detail"])

    def test_attach_rejected_target_again_resubmits(self):
        response = self.attach("rejected_image", "CATEGORY", self.data["categories"]["colors"])
        self.assertEqual(response.status_code, 201, response.text)
        item = response.json()["data"]
        self.assertEqual(item["status"], "PENDING")
        self.assertFalse(item["reject_status"])
        self.assertEqual(len(item["usages"]), 1)

    def test_document_attach_is_approved_without_admin(self):
        response = self.attach("document", "VOCABULARY", self.data["vocab"]["dog"])
        self.assertEqual(response.status_code, 201, response.text)
        body = response.json()
        self.assertEqual(body["data"]["status"], "APPROVED")
        self.assertEqual(body["data"]["usages"][0]["target_name"], "Dog")
        self.assertIsNotNone(body["data"]["usages"][0]["reviewed_at"])
        self.assertEqual(body["message"], "Đã đính kèm học liệu.")
        # không vào hàng chờ / danh sách duyệt của Admin
        admin = self.as_user("admin")
        names = {i["resource"]["name"] for i in admin.get("/api/admin/resource-requests").json()["data"]}
        self.assertNotIn("Giáo án", names)
        self.assertEqual(admin.get("/api/admin/resource-requests/pending-count").json()["data"]["count"], 3)
        # đã đính kèm thành công → khóa, chỉ còn xóa
        self.assertEqual(self.attach("document", "CATEGORY", self.data["categories"]["family"]).status_code, 409)

    def test_attach_rules(self):
        self.assertEqual(self.attach("other", "CATEGORY", self.data["categories"]["family"]).status_code, 404)
        self.assertEqual(self.attach("unused_image", "VOCABULARY", 99999).status_code, 404)
        self.assertEqual(self.attach("unused_image", "LESSON", 99999).status_code, 404)
        self.assertEqual(self.attach("unused_image", "SENTENCE", self.data["lessons"]["pets"]).status_code, 422)

    def test_attach_to_lesson(self):
        """Đính kèm đi theo cây: chủ đề → bài học → từ vựng; bài học là một cấp hợp lệ."""
        response = self.attach("unused_image", "LESSON", self.data["lessons"]["pets"])
        self.assertEqual(response.status_code, 201, response.text)
        usage = response.json()["data"]["usages"][0]
        self.assertEqual((usage["target_type"], usage["target_name"], usage["status"]), ("LESSON", "Thú cưng", "PENDING"))
        # Bài học của giảng viên khác → không tìm thấy
        self.assertEqual(self.attach("other", "LESSON", self.data["lessons"]["pets"], user="expert2").status_code, 404)

    def test_resubmit_rejected_request(self):
        usage_id = self.data["usages"]["colors_rejected"]
        response = self.as_user("expert").post(f"{BASE}/attachments/{usage_id}/resubmit")
        self.assertEqual(response.status_code, 200, response.text)
        item = response.json()["data"]
        self.assertEqual(item["status"], "PENDING")
        self.assertIsNone(item["reject_reason"])
        # không gửi lại được yêu cầu đang chờ, hoặc của expert khác
        self.assertEqual(self.as_user("expert").post(f"{BASE}/attachments/{usage_id}/resubmit").status_code, 409)
        other = self.data["usages"]["other_pending"]
        self.assertEqual(self.as_user("expert").post(f"{BASE}/attachments/{other}/resubmit").status_code, 404)


if __name__ == "__main__":
    unittest.main()
