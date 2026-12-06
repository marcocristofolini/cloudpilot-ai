"""Runtime settings, read once from the environment. No secrets have defaults."""

import json
import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


def _csv(name: str, default: str) -> tuple[str, ...]:
    return tuple(x.strip() for x in os.getenv(name, default).split(",") if x.strip())


@dataclass(frozen=True)
class Settings:
    database_url: str
    auth_mode: str
    policies_dir: Path
    modules_dir: Path
    fixtures_dir: Path
    opa_bin: str
    terraform_bin: str
    terraform_validate: bool
    ai_model_chain: tuple[str, ...]
    ai_allowed_models: tuple[str, ...]
    ai_model_prices: dict[str, tuple[float, float]]  # model -> (usd/1k input, usd/1k output)
    bedrock_region: str
    bedrock_enabled: bool
    github_app_id: str
    github_installation_id: str
    github_private_key: str
    github_allowed_repos: tuple[str, ...]
    github_base_branch: str
    seed_demo_data: bool


@lru_cache
def get_settings() -> Settings:
    prices = json.loads(os.getenv("AI_MODEL_PRICES", "{}"))
    return Settings(
        database_url=os.getenv("DATABASE_URL", "sqlite:///./cloudpilot.db"),
        auth_mode=os.getenv("AUTH_MODE", "demo"),
        policies_dir=Path(os.getenv("POLICIES_DIR", REPO_ROOT / "policies" / "rego")),
        modules_dir=Path(os.getenv("MODULES_DIR", REPO_ROOT / "infra" / "terraform" / "modules")),
        fixtures_dir=Path(os.getenv("FIXTURES_DIR", REPO_ROOT / "examples" / "terraform-plans")),
        opa_bin=os.getenv("OPA_BIN", "opa"),
        terraform_bin=os.getenv("TERRAFORM_BIN", "terraform"),
        terraform_validate=os.getenv("TERRAFORM_VALIDATE", "false").lower() == "true",
        ai_model_chain=_csv("AI_MODEL_CHAIN", "local-deterministic-1"),
        ai_allowed_models=_csv("AI_ALLOWED_MODELS", "local-deterministic-1"),
        ai_model_prices={k: (float(v[0]), float(v[1])) for k, v in prices.items()},
        bedrock_region=os.getenv("BEDROCK_REGION", "us-east-1"),
        bedrock_enabled=os.getenv("BEDROCK_ENABLED", "false").lower() == "true",
        github_app_id=os.getenv("GITHUB_APP_ID", ""),
        github_installation_id=os.getenv("GITHUB_INSTALLATION_ID", ""),
        github_private_key=os.getenv("GITHUB_APP_PRIVATE_KEY", ""),
        github_allowed_repos=_csv("GITHUB_ALLOWED_REPOS", ""),
        github_base_branch=os.getenv("GITHUB_BASE_BRANCH", "main"),
        seed_demo_data=os.getenv("SEED_DEMO_DATA", "true").lower() == "true",
    )
