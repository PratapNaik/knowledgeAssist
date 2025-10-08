"""Configuration management for KnowledgeAssist."""

import os
from pathlib import Path
from typing import Any, Optional

import yaml
from dotenv import load_dotenv
from pydantic import BaseModel, Field, field_validator


class ReportConfig(BaseModel):
    """Report generation settings."""

    title: str = "My Daily Knowledge Brief"
    author: str = "Me"
    timezone: str = "UTC"
    include_table_of_contents: bool = True


class LLMConfig(BaseModel):
    """LLM provider settings."""

    provider: str = Field(
        default="openai",
        pattern="^(openai|anthropic|gemini|azure_openai|huggingface|together|ollama|none)$",
    )
    model: str = "gpt-4o-mini"
    api_key_env: str = "OPENAI_API_KEY"
    base_url: Optional[str] = None
    max_tokens: int = 1024
    temperature: float = 0.3

    def get_api_key(self) -> Optional[str]:
        """Retrieve API key from environment variable."""
        return os.getenv(self.api_key_env)


class SourceConfig(BaseModel):
    """Individual source configuration."""

    name: str
    type: str = Field(pattern="^(rss|site|api)$")
    url: str
    topic_tags: list[str] = Field(default_factory=list)
    priority: float = Field(default=0.5, ge=0.0, le=1.0)
    parser_hints: dict[str, Any] = Field(default_factory=dict)


class SourcesRegistryConfig(BaseModel):
    """Sources registry settings."""

    file: str = "config/sources.yaml"
    allow_overrides_in_db: bool = True


class PrioritizationConfig(BaseModel):
    """Prioritization and ranking settings."""

    topic_weights: dict[str, float] = Field(default_factory=dict)
    diversity_penalty: float = 0.2
    recency_half_life_hours: int = 36


class SelectionConfig(BaseModel):
    """Content selection settings."""

    daily_item_limit: int = 10


class ReportOutputConfig(BaseModel):
    """Report output settings."""

    format: str = "pdf"
    template_path: str = "templates/report.html"
    output_dir: str = "reports/"
    email_enabled: bool = False
    email_to: Optional[str] = None


class NotificationsConfig(BaseModel):
    """Notification settings."""

    preview: str = "save_only"
    email: Optional[str] = None
    telegram_bot_token: Optional[str] = None
    chat_id: Optional[str] = None


class Config(BaseModel):
    """Main configuration model."""

    report: ReportConfig = Field(default_factory=ReportConfig)
    llm: LLMConfig = Field(default_factory=LLMConfig)
    sources: list[SourceConfig] = Field(default_factory=list)
    sources_registry: SourcesRegistryConfig = Field(default_factory=SourcesRegistryConfig)
    prioritization: PrioritizationConfig = Field(default_factory=PrioritizationConfig)
    selection: SelectionConfig = Field(default_factory=SelectionConfig)
    report_output: ReportOutputConfig = Field(default_factory=ReportOutputConfig)
    notifications: NotificationsConfig = Field(default_factory=NotificationsConfig)

    @field_validator("sources", mode="before")
    @classmethod
    def validate_sources(cls, v):
        """Validate sources list."""
        if v is None:
            return []
        return v


def load_config(config_path: str = "config/config.yaml") -> Config:
    """Load configuration from YAML file.

    Args:
        config_path: Path to configuration file

    Returns:
        Validated Config object

    Raises:
        FileNotFoundError: If config file doesn't exist
        ValueError: If config is invalid
    """
    # Load environment variables
    load_dotenv()

    config_file = Path(config_path)
    if not config_file.exists():
        # Return default config if file doesn't exist
        return Config()

    with open(config_file, "r") as f:
        config_data = yaml.safe_load(f)

    if config_data is None:
        return Config()

    return Config(**config_data)


def save_config(config: Config, config_path: str = "config/config.yaml"):
    """Save configuration to YAML file.

    Args:
        config: Config object to save
        config_path: Path to save configuration file
    """
    config_file = Path(config_path)
    config_file.parent.mkdir(parents=True, exist_ok=True)

    with open(config_file, "w") as f:
        yaml.dump(config.model_dump(), f, default_flow_style=False, sort_keys=False)


def create_default_config(config_path: str = "config/config.yaml"):
    """Create a default configuration file.

    Args:
        config_path: Path to create configuration file
    """
    default_config = Config()
    save_config(default_config, config_path)
