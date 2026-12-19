from app.config import load_settings


def test_load_settings_parses_numeric_and_negative_chat_id():
    settings = load_settings(
        {
            "API_ID": "12345",
            "API_HASH": "abc123",
            "PHONE_NUMBER": "+15551234567",
            "TARGET_CHAT": "-100987654321",
            "UPDATE_INTERVAL_HOURS": "6",
            "GITHUB_TOKEN": "ghp_tok",
            "GIST_ID": "gist_1",
        }
    )

    assert settings.api_id == 12345
    assert settings.target_chat == -100987654321
    assert settings.update_interval_hours == 6
    assert settings.validate() is True


def test_load_settings_preserves_username_chat_and_defaults():
    settings = load_settings(
        {
            "API_ID": "42",
            "API_HASH": "hash",
            "PHONE_NUMBER": "+1000",
            "TARGET_CHAT": "@my_channel",
        }
    )

    assert settings.target_chat == "@my_channel"
    assert settings.update_interval_hours == 3
    assert settings.epg_output_file == "/app/data/epg.xml"
    assert settings.validate() is True


def test_load_settings_empty_env_does_not_crash_and_fails_validation():
    settings = load_settings({})
    assert settings.api_id == 0
    assert settings.validate() is False
