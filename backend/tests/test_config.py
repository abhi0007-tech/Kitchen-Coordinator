"""Configuration tests use explicit dummy inputs and never call a provider."""
import os

import pytest

from app.core.config import ConfigurationError, Settings, load_environment

DATABASE = 'postgresql+psycopg://test:dummy-database-password@localhost/test'


def test_submission_model_default_and_explicit_deployment_override():
    default = Settings.from_env({})
    assert default.llm_base_url == 'https://api.groq.com/openai/v1'
    assert default.llm_model == 'openai/gpt-oss-120b'
    other = Settings.from_env({'LLM_BASE_URL': 'https://api.openai.com/v1', 'LLM_MODEL': 'configured-model'})
    assert other.llm_base_url == 'https://api.openai.com/v1'
    assert other.llm_model == 'configured-model'


def test_settings_hide_credentials_and_preserve_aliases():
    settings = Settings.from_env({'DATABASE_URL': DATABASE, 'OPENAI_API_KEY': 'dummy-alias-key'})
    assert settings.require_database_url() == DATABASE
    assert settings.require_provider_key() == 'dummy-alias-key'
    assert 'dummy' not in repr(settings)
    assert 'dummy-alias-key' not in str(settings.llm_api_key)
    assert Settings.from_env({'LLM_API_KEY': 'dummy-primary', 'OPENAI_API_KEY': 'dummy-alias'}).require_provider_key() == 'dummy-primary'


@pytest.mark.parametrize('scheme', ['postgres', 'postgresql', 'postgresql+psycopg'])
def test_postgresql_url_compatibility(scheme):
    settings = Settings.from_env({'DATABASE_URL': DATABASE.replace('postgresql+psycopg', scheme) + '?sslmode=require'})
    assert settings.require_database_url() == DATABASE + '?sslmode=require'


def test_optional_assistant_and_required_settings():
    with pytest.raises(ConfigurationError, match='DATABASE_URL'):
        Settings.from_env({}).validate_api()
    manual = Settings.from_env({'DATABASE_URL': DATABASE})
    manual.validate_api()
    assert not manual.provider_available
    with pytest.raises(ConfigurationError, match='LLM_API_KEY'):
        manual.require_provider_key()
    with pytest.raises(ConfigurationError, match='LLM_API_KEY'):
        Settings.from_env({'DATABASE_URL': DATABASE, 'LLM_REQUIRED': 'true'}).validate_api()
    Settings.from_env({'DATABASE_URL': DATABASE, 'LLM_REQUIRED': 'true', 'LLM_API_KEY': 'dummy-key'}).validate_api()


@pytest.mark.parametrize('name,value', [
    ('DATABASE_URL', 'not-a-url-dummy-secret'),
    ('DATABASE_URL', 'postgresql://test:dummy-secret@localhost:bad/test'),
    ('DATABASE_URL', 'sqlite:///dummy-secret'),
    ('LLM_BASE_URL', 'https://dummy-secret@provider.example/v1'),
    ('LLM_BASE_URL', 'https://provider.example/v1?key=dummy-secret'),
    ('LLM_BASE_URL', 'http://provider.example/dummy-secret'),
    ('LLM_MODEL', ''),
    ('LLM_TIMEOUT_SECONDS', '0'),
    ('LLM_MAX_RETRIES', '2'),
    ('LLM_MAX_INPUT_BYTES', '999999999'),
    ('LLM_MAX_RESPONSE_BYTES', '0'),
    ('LLM_MAX_OUTPUT_TOKENS', '9999999'),
    ('AI_USER_CALLS_PER_HOUR', '0'),
    ('AI_HOUSEHOLD_CALLS_PER_HOUR', '-1'),
    ('AI_GLOBAL_CALLS_PER_HOUR', 'dummy-secret'),
    ('FRONTEND_DIST', ''),
    ('PORT', 'dummy-secret'),
    ('PORT', '65536'),
    ('COOKIE_SECURE', 'dummy-secret'),
    ('DEMO_ENABLED', 'dummy-secret'),
    ('LLM_REQUIRED', 'dummy-secret'),
    ('AI_MODEL_MODE', 'dummy-secret'),
    ('DEMO_AI_MODE', 'dummy-secret'),
])
def test_invalid_settings_only_name_variables(name, value):
    with pytest.raises(ConfigurationError) as error:
        Settings.from_env({name: value})
    assert name in str(error.value)
    assert 'dummy-secret' not in str(error.value)


def test_environment_precedence_and_literal_secrets(tmp_path, monkeypatch):
    (tmp_path / 'backend').mkdir()
    (tmp_path / '.env').write_text('LLM_MODEL=root-model\nLLM_API_KEY=root-key\n', encoding='utf-8')
    (tmp_path / 'backend/.env').write_text('LLM_MODEL=backend-model\nLLM_API_KEY=dummy-${NOT_EXPANDED}\n', encoding='utf-8')
    monkeypatch.setenv('LLM_MODEL', 'deployment-model')
    monkeypatch.delenv('LLM_API_KEY', raising=False)
    load_environment(tmp_path)
    assert os.environ['LLM_MODEL'] == 'deployment-model'
    assert os.environ['LLM_API_KEY'] == 'dummy-${NOT_EXPANDED}'
    monkeypatch.delenv('LLM_MODEL')
    load_environment(tmp_path)
    assert os.environ['LLM_MODEL'] == 'backend-model'


def test_local_llm_endpoint_allowed():
    assert Settings.from_env({'LLM_BASE_URL': 'http://127.0.0.1:8080/v1/'}).llm_base_url == 'http://127.0.0.1:8080/v1'
