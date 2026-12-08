"""Thuật toán chấm có ràng buộc trên ma trận xác suất dựng sẵn (không cần model).

Chạy (trong thư mục ai):  py -3.14 -m unittest tests.test_constrained_scoring
"""
import unittest

from app.services.constrained_scoring import ConstrainedScorer, UnsupportedTextError
from tests.fake_engine import FakeEngine


def score(spoken: str, target: str):
    engine = FakeEngine(spoken)
    scorer = ConstrainedScorer(engine.encode, engine.BLANK_ID, engine.UNK_ID)
    return scorer.score(engine.log_probs_for(spoken), target, spoken)


class ConstrainedScoringTests(unittest.TestCase):
    def test_correct_reading_full_marks(self):
        result = score("con mèo", "con mèo")
        self.assertEqual(result["diem"], 100)
        self.assertFalse(result["loi_am_dau"] or result["loi_van"] or result["loi_thanh_dieu"])
        self.assertEqual(result["van_ban_nhan_dien"], "con mèo")
        self.assertEqual(result["phuong_phap"], "rang_buoc_ctc")

    def test_wrong_tone_is_located_and_named(self):
        result = score("con meo", "con mèo")
        self.assertTrue(result["loi_thanh_dieu"])
        self.assertFalse(result["loi_am_dau"] or result["loi_van"])
        meo = result["chi_tiet"]["theo_tu"][1]
        self.assertEqual((meo["thanh_chuan"], meo["thanh_doc"]), ("huyen", "ngang"))
        self.assertTrue(result["chi_tiet"]["theo_tu"][0]["loi_thanh_dieu"] is False)
        self.assertLess(result["diem"], 100)
        self.assertGreater(result["diem"], 50)

    def test_wrong_initial_l_n(self):
        result = score("lón", "nón")
        word = result["chi_tiet"]["theo_tu"][0]
        self.assertTrue(word["loi_am_dau"])
        self.assertEqual(word["am_dau_doc"], "l")
        self.assertFalse(word["loi_thanh_dieu"])

    def test_wrong_final_consonant(self):
        result = score("vàn", "vàng")
        word = result["chi_tiet"]["theo_tu"][0]
        self.assertTrue(word["loi_van"])
        self.assertEqual((word["van_chuan"], word["van_doc"]), ("ang", "an"))

    def test_spelling_variants_are_not_errors(self):
        # Viết "hoà" (kiểu mới) nhưng đọc giống "hòa": không bị coi là sai
        self.assertEqual(score("hòa", "hoà")["diem"], 100)

    def test_unrelated_word_scores_near_zero(self):
        result = score("con chó", "xe máy")
        self.assertLess(result["diem"], 10)
        self.assertLess(result["diem_tin_cay"], 0.5)
        self.assertEqual(result["van_ban_nhan_dien"], "con chó")  # hiển thị điều bé thật sự đọc
        self.assertTrue(result["loi_am_dau"])

    def test_unknown_characters_raise(self):
        with self.assertRaises(UnsupportedTextError):
            score("ok", "ok!@ 你好")


if __name__ == "__main__":
    unittest.main()
