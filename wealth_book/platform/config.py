"""What the process is told by its environment."""

from functools import lru_cache

from infra2_sdk.config import EnvironmentManifest, EnvironmentTier, assert_env, resolve_tier
from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

_LOCAL = {EnvironmentTier.LOCAL_DEV, EnvironmentTier.LOCAL_TEST, EnvironmentTier.GITHUB_CI}


class Config(BaseSettings):
    """One variable for each field. A field without a default must be set, or the app does not start."""

    # An error at start never prints a value: it can be a secret.
    model_config = SettingsConfigDict(env_ignore_empty=True, extra="ignore", hide_input_in_errors=True)

    environment: str
    database_url: SecretStr
    redis_url: SecretStr
    redis_key_prefix: str = "wealth_book:auth:"
    s3_endpoint: str
    s3_bucket: str
    s3_access_key: SecretStr
    s3_secret_key: SecretStr
    prefect_api_url: str  # the Prefect server that holds the jobs; Prefect reads the same variable
    jobs_queue: str = "wealth-book"  # a worker takes the jobs of its own queue only
    registration_open: bool = False  # True lets more accounts register after the first.
    trust_proxy: bool = False  # True reads the client address from the CDN's CF-Connecting-IP header.
    read_time_limit_seconds: float = 900  # the reading of one file; 30 pages take a few minutes
    fx_url: str = "https://query1.finance.yahoo.com/v8/finance/chart"  # where exchange rates and prices are asked
    # The one model provider. Unset, the app runs with AI off; no default names a provider.
    llm_provider: str = ""
    llm_base_url: str = ""
    llm_api_key: SecretStr = Field(SecretStr(""), json_schema_extra={"empty_ok": True})
    llm_large_model: str = ""
    llm_small_model: str = ""
    llm_multimodal_model: str = ""

    @property
    def local(self) -> bool:
        return resolve_tier(self.environment) in _LOCAL


def manifest() -> EnvironmentManifest:
    return EnvironmentManifest.from_model(Config, source="wealth_book")


@lru_cache
def config() -> Config:
    declared = manifest()
    # Half-set LLM_* variables turn AI off and stop nothing: the SDK's rule that they come together is left out.
    llm = [field.env for field in declared.fields if field.env.startswith("LLM_")]
    assert_env(declared, exclude_envs=llm)  # names every variable that is missing
    return Config()
