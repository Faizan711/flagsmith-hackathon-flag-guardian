"""All settings come from environment variables (or a .env file)."""
import os
from dataclasses import dataclass, field

try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:  # dotenv is optional
    pass


def _env(name, default=None):
    value = os.getenv(name)
    return value if value not in (None, "") else default


@dataclass
class Config:
    flag: str = field(default_factory=lambda: _env("FLAG_NAME", "new-checkout"))
    variant: str = field(default_factory=lambda: _env("VARIANT_KEY", "new"))

    # Client-side environment keys (the value `flagsmith -e` expects).
    staging_env: str = field(default_factory=lambda: _env("STAGING_ENV_KEY", "staging"))
    production_env: str = field(default_factory=lambda: _env("PRODUCTION_ENV_KEY", "production"))

    # Rollout guard rules. These are enforced in code, never by the LLM.
    ramp_steps: list = field(
        default_factory=lambda: [float(s) for s in _env("RAMP_STEPS", "5,25,50,100").split(",")]
    )
    step_wait_seconds: int = field(default_factory=lambda: int(_env("STEP_WAIT_SECONDS", "45")))
    min_samples: int = field(default_factory=lambda: int(_env("MIN_SAMPLES", "60")))
    max_error_rate: float = field(default_factory=lambda: float(_env("MAX_ERROR_RATE", "0.05")))
    error_margin: float = field(default_factory=lambda: float(_env("ERROR_MARGIN", "0.02")))

    # Where the simulator writes events.
    metrics_db: str = field(default_factory=lambda: _env("METRICS_DB", "metrics.db"))

    # LLM backend: claude (Claude Code headless), ollama, or none.
    llm: str = field(default_factory=lambda: _env("LLM", "claude"))
    ollama_model: str = field(default_factory=lambda: _env("OLLAMA_MODEL", "qwen2.5"))

    # Cleanup PR target.
    cleanup_repo: str = field(default_factory=lambda: _env("CLEANUP_REPO", "."))
    cleanup_path: str = field(default_factory=lambda: _env("CLEANUP_PATH", "demo_app/checkout.py"))

    # MOCK=1 runs against a local fake Flagsmith (for trying things offline).
    mock: bool = field(default_factory=lambda: _env("MOCK", "0") == "1")
    mock_state: str = field(default_factory=lambda: _env("MOCK_STATE", ".mock_flagsmith.json"))

    # AUTO_APPROVE=1 answers every approval with "yes" (tests only — never in a demo).
    auto_approve: bool = field(default_factory=lambda: _env("AUTO_APPROVE", "0") == "1")


config = Config()
