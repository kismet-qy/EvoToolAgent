"""Unit tests for confirmation strength classification and pure confirmation detection."""

import pytest
from app.agent.dialogue_state import classify_confirmation_strength
from app.agent.input_normalizer import _detect_pure_confirmation


class TestClassifyConfirmationStrength:
    """Test classify_confirmation_strength for strong/weak/none classification."""

    @pytest.mark.parametrize("msg", [
        "确认", "确定", "确认执行", "执行吧", "确认退票",
        "确认取消", "确认换座", "确认升舱",
    ])
    def test_strong_confirmation(self, msg):
        r = classify_confirmation_strength(msg)
        assert r["confirmation_strength"] == "strong", f"{msg} should be strong"

    @pytest.mark.parametrize("msg", [
        "是的", "对", "可以", "好的", "好", "是",
    ])
    def test_weak_confirmation_exact(self, msg):
        r = classify_confirmation_strength(msg)
        assert r["confirmation_strength"] == "weak", f"{msg} should be weak"

    # V3.10 regression: greetings must NOT be classified as weak confirmation
    @pytest.mark.parametrize("msg", [
        "你好", "您好", "谢谢", "在吗", "早上好", "晚上好",
        "不用了", "算了", "再见", "拜拜",
    ])
    def test_greetings_not_confirmation(self, msg):
        r = classify_confirmation_strength(msg)
        assert r["confirmation_strength"] == "none", f"{msg} must NOT be confirmation"

    @pytest.mark.parametrize("msg", [
        "退票能退多少钱", "能换座吗", "MU201 有餐食吗",
    ])
    def test_questions_not_confirmation(self, msg):
        r = classify_confirmation_strength(msg)
        assert r["confirmation_strength"] == "none", f"{msg} must NOT be confirmation"


class TestDetectPureConfirmation:
    """Test _detect_pure_confirmation for various scenarios."""

    @pytest.mark.parametrize("msg", [
        "确认", "确认退票", "确认换座", "确认升舱", "好的",
    ])
    def test_pure_confirmation_with_pending(self, msg, session_with_pending):
        is_pure, reason = _detect_pure_confirmation(msg, session_with_pending["pending_action"])
        assert is_pure, f"{msg} should be pure confirmation with pending"

    @pytest.mark.parametrize("msg", [
        "是的", "对", "好", "可以",
    ])
    def test_weak_words_with_pending(self, msg, session_with_pending):
        is_pure, reason = _detect_pure_confirmation(msg, session_with_pending["pending_action"])
        assert is_pure, f"{msg} should be pure confirmation with pending"

    # V3.10: greetings must NOT be pure confirmation even with pending
    @pytest.mark.parametrize("msg", [
        "你好", "您好", "谢谢", "谢谢你", "在吗", "早上好",
        "晚上好", "不用了", "算了", "再见", "拜拜", "辛苦了",
    ])
    def test_greetings_not_pure_confirmation(self, msg, session_with_pending):
        is_pure, reason = _detect_pure_confirmation(msg, session_with_pending["pending_action"])
        assert not is_pure, f"{msg} must NOT be pure confirmation (greeting)"

    def test_short_message_without_pending_not_confirmation(self):
        # "嗯" is in _PURE_CONFIRM_KW — use a non-confirm short word instead
        is_pure, reason = _detect_pure_confirmation("哦", None)
        assert not is_pure

    def test_long_message_not_pure(self):
        is_pure, reason = _detect_pure_confirmation(
            "帮我把 order_001 换到 14A 然后再查一下 MU201 的餐食",
            {"status": "waiting_confirmation"})
        assert not is_pure

    # V3.10: focus-matched action words still work
    @pytest.mark.parametrize("msg", [
        "退票", "换座", "升舱",
    ])
    def test_action_words_with_pending(self, msg, session_with_pending):
        is_pure, reason = _detect_pure_confirmation(msg, session_with_pending["pending_action"])
        assert is_pure, f"{msg} should be pure confirmation with pending"

    # V3.10: short unknown words with pending NOT confirmation
    def test_short_random_word_not_confirmation(self, session_with_pending):
        is_pure, reason = _detect_pure_confirmation("哦", session_with_pending["pending_action"])
        # "哦" is now in _GREETING_SOCIAL
        assert not is_pure
