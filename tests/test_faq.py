"""Tests for preprocessor, intent classifier, and FAQ matcher."""

import pytest
from backend.chat.faq_matcher import FAQMatcher
from backend.chat.preprocessor import (
    normalize_text,
    expand_slang,
    extract_phone_number,
    mask_phone,
    detect_frustration,
)
from backend.chat.intent import classify_intent


class TestPreprocessor:
    def test_expand_slang(self):
        assert "không" in expand_slang("k")
        assert "được" in expand_slang("dc")
        assert "giao hàng" in expand_slang("ship")
        assert "bao nhiêu" in expand_slang("bn")

    def test_normalize(self):
        assert normalize_text("  hello   world  ") == "hello world"
        assert "giao hàng" in normalize_text("ship hàng")

    def test_extract_phone(self):
        assert extract_phone_number("sdt toi la 0901234567") == "0901234567"
        assert extract_phone_number("gọi 0351234567 nhé") == "0351234567"
        assert extract_phone_number("no phone here") is None
        assert extract_phone_number("12345") is None

    def test_mask_phone(self):
        assert mask_phone("0901234567") == "090****567"

    def test_detect_frustration(self):
        assert detect_frustration("dịch vụ tệ quá")
        assert detect_frustration("mất hàng rồi")
        assert detect_frustration("lừa đảo")
        assert not detect_frustration("tôi muốn gửi hàng")


class TestIntent:
    def test_greeting(self):
        assert classify_intent("xin chào") == "chao_hoi"
        assert classify_intent("hello") == "chao_hoi"

    def test_quote(self):
        assert classify_intent("báo giá ship") == "bao_gia"
        assert classify_intent("phí giao hàng bao nhiêu") == "bao_gia"

    def test_order(self):
        assert classify_intent("tôi muốn đặt đơn") == "dat_don"
        assert classify_intent("gửi hàng") == "dat_don"

    def test_track(self):
        assert classify_intent("tra cứu đơn hàng") == "tra_cuu_don"

    def test_cancel(self):
        assert classify_intent("hủy đơn") == "huy_don"

    def test_complaint(self):
        assert classify_intent("khiếu nại") == "khieu_nai"

    def test_agent(self):
        assert classify_intent("gặp nhân viên") == "gap_nhan_vien"


class TestFAQMatcher:
    @pytest.fixture
    def matcher(self):
        return FAQMatcher()

    def test_exact_match(self, matcher):
        result = matcher.match("phí giao hàng tính như thế nào")
        assert result is not None
        score = result[1]
        assert score >= 60

    def test_fuzzy_match(self, matcher):
        result = matcher.match("phí ship tính sao")
        assert result is not None

    def test_no_match(self, matcher):
        result = matcher.match("thời tiết hôm nay thế nào")
        assert result is None

    def test_cod_question(self, matcher):
        result = matcher.match("COD là gì")
        assert result is not None

    def test_insurance_question(self, matcher):
        result = matcher.match("bảo hiểm hàng hóa")
        assert result is not None

    @pytest.mark.parametrize(
        ("query", "expected_id"),
        [
            ("Gửi hàng sang tỉnh khác được không?", 3),
            ("Shipper đến lấy hàng mất bao lâu?", 14),
            ("Tôi nhập sai địa chỉ, sửa lại thế nào?", 15),
            ("Có thể nhờ đóng thùng giúp không?", 17),
            ("Hỏa tốc giao trong bao lâu?", 18),
        ],
    )
    def test_related_questions_match_their_faq(self, matcher, query, expected_id):
        result = matcher.match(query)
        assert result is not None
        assert result[0]["id"] == expected_id
