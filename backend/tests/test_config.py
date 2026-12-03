"""Configuration must expose .env-backed credentials to api_key_env providers."""

from __future__ import annotations

import os

import pytest

from app import config as config_module


def test_env_reference_is_exported_from_dotenv(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("XKIRO_API_KEY", raising=False)
    monkeypatch.setattr(config_module.settings, "xkiro_api_key", "sk-from-dotenv")
    try:
        config_module.load_env_references()
        assert os.getenv("XKIRO_API_KEY") == "sk-from-dotenv"
    finally:
        monkeypatch.delenv("XKIRO_API_KEY", raising=False)


def test_env_reference_does_not_override_real_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("XKIRO_API_KEY", "sk-from-environment")
    monkeypatch.setattr(config_module.settings, "xkiro_api_key", "sk-from-dotenv")
    config_module.load_env_references()
    assert os.getenv("XKIRO_API_KEY") == "sk-from-environment"
