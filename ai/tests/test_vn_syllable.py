"""Chạy (trong thư mục ai):  py -3.14 -m unittest tests.test_vn_syllable"""
import unittest

from app.services.vn_syllable import (
    canonical,
    compose,
    initial_variants,
    parse_syllable,
    rhyme_variants,
    tone_variants,
)


class ParseComposeTests(unittest.TestCase):
    def test_parse(self):
        cases = {
            "mèo": ("m", "eo", "huyen"),
            "vàng": ("v", "ang", "huyen"),
            "nghé": ("ng", "e", "sac"),
            "kẹo": ("c", "eo", "nang"),
            "ghế": ("g", "ê", "sac"),
            "gì": ("gi", "i", "huyen"),
            "giấy": ("gi", "ây", "sac"),
            "quả": ("qu", "a", "hoi"),
            "thuyền": ("th", "uyên", "huyen"),
            "ăn": ("", "ăn", "ngang"),
            "người": ("ng", "ươi", "huyen"),
            "đỏ": ("đ", "o", "hoi"),
            "Chó": ("ch", "o", "sac"),
        }
        for word, expected in cases.items():
            self.assertEqual(parse_syllable(word), expected, word)

    def test_compose_round_trip_and_spelling(self):
        for word in ("mèo", "vàng", "nghé", "kẹo", "ghế", "gì", "giấy", "quả", "thuyền", "ăn",
                     "người", "đỏ", "khuyên", "ngoài", "muối", "chim", "hổ", "bưởi", "tím", "cá"):
            self.assertEqual(compose(*parse_syllable(word)), word, word)
        self.assertEqual(compose("c", "eo", "huyen"), "kèo")   # c -> k trước e
        self.assertEqual(compose("g", "i", "sac"), "ghí")      # g -> gh trước i
        self.assertEqual(compose("ng", "ê", "ngang"), "nghê")  # ng -> ngh trước ê
        self.assertEqual(compose("gi", "in", "huyen"), "gìn")  # gi + in -> gìn

    def test_tone_placement_is_consistent(self):
        self.assertEqual(canonical("hoà"), "hòa")
        self.assertEqual(canonical("thuỷ"), "thủy")
        self.assertEqual(compose("t", "oan", "sac"), "toán")
        self.assertEqual(compose("m", "ia", "sac"), "mía")


class VariantTests(unittest.TestCase):
    def test_tones(self):
        self.assertEqual(len(tone_variants("m", "eo")), 6)
        self.assertEqual(tone_variants("h", "ọc".replace("ọ", "o")), ("sac", "nang"))  # tận cùng -c

    def test_initials_include_common_confusions(self):
        options = initial_variants("n", "ón")
        for confusable in ("l", "n", "s", "x", "tr", "ch", "d", "gi", "r", ""):
            self.assertIn(confusable, options)

    def test_rhymes(self):
        variants = rhyme_variants("ang")
        for expected in ("ang", "an", "anh", "a", "ăng", "âng", "ac"):
            self.assertIn(expected, variants)
        self.assertIn("ơi", rhyme_variants("ôi"))


if __name__ == "__main__":
    unittest.main()
