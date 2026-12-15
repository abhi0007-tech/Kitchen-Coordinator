"""Redacted settings: process environment > backend/.env > root .env."""

from dataclasses import dataclass, field
import os
from pathlib import Path
from typing import Mapping
from urllib.parse import urlsplit

from dotenv import load_dotenv
from pydantic import SecretStr
from sqlalchemy.engine import make_url


ROOT = Path(__file__).resolve().parents[3]


def load_environment(root=ROOT):
    load_dotenv(root / 'backend' / '.env', override=False, interpolate=False)
    load_dotenv(root / '.env', override=False, interpolate=False)


class ConfigurationError(RuntimeError):
    """Messages name variables and constraints, never supplied values."""


def boolean(env, name, default):
    value = env.get(name, str(default)).strip().lower()
    if value not in ('true', 'false'):
        raise ConfigurationError(f'{name} must be true or false.')
    return value == 'true'


def mode(env, name, default):
    value = env.get(name, default).strip()
    if value not in ('provider', 'demo'):
        raise ConfigurationError(f'{name} must be provider or demo.')
    return value


def bounded_integer(env, name, default, minimum, maximum):
    try:
        value = int(env.get(name, str(default)))
        if not minimum <= value <= maximum:
            raise ValueError()
        return value
    except (TypeError, ValueError):
        raise ConfigurationError(f'{name} must be an integer from {minimum} to {maximum}.') from None


@dataclass(frozen=True)
class Settings:
    database_url: SecretStr | None = field(default=None, repr=False)
    llm_api_key: SecretStr | None = field(default=None, repr=False)
    llm_base_url: str = 'https://api.groq.com/openai/v1'
    llm_model: str = 'openai/gpt-oss-120b'
    ai_model_mode: str = 'provider'
    demo_ai_mode: str = 'demo'
    demo_enabled: bool = True
    cookie_secure: bool = False
    llm_required: bool = False
    port: int = 8001
    frontend_dist: Path = ROOT / 'frontend' / 'dist'
    llm_timeout_seconds: int = 15
    llm_max_retries: int = 1
    llm_max_input_bytes: int = 48000
    llm_max_output_tokens: int = 2048
    llm_max_response_bytes: int = 64000
    ai_user_calls_per_hour: int = 60
    ai_household_calls_per_hour: int = 120
    ai_global_calls_per_hour: int = 500
    migrate_on_startup: bool = True
    migration_lock_timeout_seconds: int = 60
    migration_statement_timeout_seconds: int = 300

    @classmethod
    def from_env(cls, env: Mapping[str, str]):
        raw_database = env.get('DATABASE_URL', '').strip()
        database = None
        if raw_database:
            try:
                url = make_url(raw_database)
                if url.drivername in ('postgres', 'postgresql'):
                    url = url.set(drivername='postgresql+psycopg')
                if url.drivername != 'postgresql+psycopg' or not url.database:
                    raise ValueError()
                database = SecretStr(url.render_as_string(hide_password=False))
            except Exception:
                raise ConfigurationError('DATABASE_URL must be a valid PostgreSQL URL using psycopg.') from None
        try:
            port = int(env.get('PORT', '8001'))
            if not 1 <= port <= 65535:
                raise ValueError()
        except (TypeError, ValueError):
            raise ConfigurationError('PORT must be an integer from 1 to 65535.') from None
        endpoint = env.get('LLM_BASE_URL', 'https://api.groq.com/openai/v1').strip().rstrip('/')
        try:
            url = urlsplit(endpoint)
            # Credentials belong in the Authorization header, never a logged URL.
            if (url.scheme not in ('https', 'http') or not url.hostname or url.username
                    or url.password or url.query or url.fragment):
                raise ValueError()
            if url.scheme == 'http' and url.hostname not in ('localhost', '127.0.0.1', '::1'):
                raise ValueError()
            _ = url.port
        except ValueError:
            raise ConfigurationError('LLM_BASE_URL must use HTTPS (or local HTTP) without credentials, query, or fragment.') from None
        model = env.get('LLM_MODEL', 'openai/gpt-oss-120b').strip()
        if not model or len(model) > 100 or not model.isascii() or any(char.isspace() or ord(char) < 32 for char in model):
            raise ConfigurationError('LLM_MODEL must be a model identifier of 1 to 100 ASCII characters without whitespace.')
        key = env.get('LLM_API_KEY', '').strip() or env.get('OPENAI_API_KEY', '').strip()
        frontend_dist = env.get('FRONTEND_DIST', str(ROOT / 'frontend' / 'dist')).strip()
        if not frontend_dist:
            raise ConfigurationError('FRONTEND_DIST must not be empty.')
        return cls(database_url=database, llm_api_key=SecretStr(key) if key else None,
                   llm_base_url=endpoint, llm_model=model,
                   ai_model_mode=mode(env, 'AI_MODEL_MODE', 'provider'),
                   demo_ai_mode=mode(env, 'DEMO_AI_MODE', 'demo'),
                   demo_enabled=boolean(env, 'DEMO_ENABLED', True),
                   cookie_secure=boolean(env, 'COOKIE_SECURE', False),
                   llm_required=boolean(env, 'LLM_REQUIRED', False), port=port,
                   frontend_dist=Path(frontend_dist),
                   llm_timeout_seconds=bounded_integer(env, 'LLM_TIMEOUT_SECONDS', 15, 1, 60),
                   llm_max_retries=bounded_integer(env, 'LLM_MAX_RETRIES', 1, 0, 1),
                   llm_max_input_bytes=bounded_integer(env, 'LLM_MAX_INPUT_BYTES', 48000, 1000, 100000),
                   llm_max_output_tokens=bounded_integer(env, 'LLM_MAX_OUTPUT_TOKENS', 2048, 128, 4096),
                   llm_max_response_bytes=bounded_integer(env, 'LLM_MAX_RESPONSE_BYTES', 64000, 1024, 262144),
                   ai_user_calls_per_hour=bounded_integer(env, 'AI_USER_CALLS_PER_HOUR', 60, 1, 10000),
                   ai_household_calls_per_hour=bounded_integer(env, 'AI_HOUSEHOLD_CALLS_PER_HOUR', 120, 1, 20000),
                   ai_global_calls_per_hour=bounded_integer(env, 'AI_GLOBAL_CALLS_PER_HOUR', 500, 1, 100000),
                   migrate_on_startup=boolean(env, 'MIGRATE_ON_STARTUP', True),
                   migration_lock_timeout_seconds=bounded_integer(env, 'MIGRATION_LOCK_TIMEOUT_SECONDS', 60, 1, 600),
                   migration_statement_timeout_seconds=bounded_integer(env, 'MIGRATION_STATEMENT_TIMEOUT_SECONDS', 300, 3, 1800))

    @property
    def provider_available(self):
        return self.llm_api_key is not None

    def require_database_url(self):
        if self.database_url is None:
            raise ConfigurationError('DATABASE_URL is required. Configure it in the server environment or backend/.env.')
        return self.database_url.get_secret_value()

    def require_provider_key(self):
        if self.llm_api_key is None:
            raise ConfigurationError('LLM_API_KEY (or OPENAI_API_KEY) is required for the provider.')
        return self.llm_api_key.get_secret_value()

    def validate_api(self):
        self.require_database_url()
        # Preserve manual-only deployments; opt into mandatory assistant startup.
        if self.llm_required:
            self.require_provider_key()


def get_settings():
    # Local files load once; uncached settings respect process/test overrides.
    return Settings.from_env(os.environ)


load_environment()

if __name__ == '__main__':
    try:
        get_settings().validate_api()
    except ConfigurationError as error:
        raise SystemExit(str(error)) from None
    print('API configuration valid. No database connection or provider request made.')
