from app.config import Settings


def test_ai_disabled_without_key():
    assert Settings(GEMINI_API_KEY=None, AI_ENABLED=True).ai_available is False


def test_ai_switch_independent_of_mock_payments():
    s = Settings(ENV="MOCK", GEMINI_API_KEY="k", AI_ENABLED=True)
    assert s.ai_available is True
    assert Settings(ENV="MOCK", GEMINI_API_KEY="k", AI_ENABLED=False).ai_available is False


def test_feature_flags_listed_and_switchable():
    flags = Settings(FEATURE_VOICE=False).feature_flags()
    assert flags["voice"] is False
    assert flags["upi_token"] is True


def test_config_endpoint_exposes_no_secrets(client):
    data = client.get("/api/config").json()
    assert data["payments"] == "MOCK"
    assert "features" in data
    assert "GEMINI_API_KEY" not in str(data) and "key" not in data


def test_placeholder_key_does_not_enable_ai():
    for key in ("your_gemini_api_key_here", "  ", "<key>", "changeme"):
        assert Settings(GEMINI_API_KEY=key, AI_ENABLED=True).ai_available is False
    assert Settings(GEMINI_API_KEY="AIzaRealLookingKey", AI_ENABLED=True).ai_available is True
