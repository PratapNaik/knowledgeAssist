"""LLM-based summarization with pluggable providers."""

from abc import ABC, abstractmethod
from typing import Optional
from dataclasses import dataclass

from .config import LLMConfig


@dataclass
class TokenUsage:
    """Token usage and cost information."""
    input_tokens: int = 0
    output_tokens: int = 0
    total_tokens: int = 0
    cost_usd: float = 0.0


class SummarizerInterface(ABC):
    """Abstract interface for summarization engines."""

    @abstractmethod
    def summarize(
        self,
        text: str,
        title: str,
        source: str,
        max_words: int = 200,
        style: str = "standard",
    ) -> tuple[str, int, TokenUsage]:
        """Generate a summary of the given text.

        Args:
            text: Source text to summarize
            title: Article title
            source: Source name
            max_words: Target summary length in words
            style: Summary style template

        Returns:
            Tuple of (summary text, word count, token usage)
        """
        pass


class Summarizer:
    """Main summarizer with pluggable LLM providers."""

    def __init__(self, config: LLMConfig):
        """Initialize summarizer with provider configuration.

        Args:
            config: LLM configuration
        """
        self.config = config
        self.engine = self._create_engine()

    def _create_engine(self) -> SummarizerInterface:
        """Create appropriate summarization engine based on provider.

        Returns:
            Summarizer engine instance
        """
        provider = self.config.provider.lower()

        if provider == "openai":
            from .llm_providers.openai_provider import OpenAISummarizer

            return OpenAISummarizer(self.config)
        elif provider == "anthropic":
            from .llm_providers.anthropic_provider import AnthropicSummarizer

            return AnthropicSummarizer(self.config)
        elif provider == "gemini":
            from .llm_providers.gemini_provider import GeminiSummarizer

            return GeminiSummarizer(self.config)
        elif provider == "ollama":
            from .llm_providers.ollama_provider import OllamaSummarizer

            return OllamaSummarizer(self.config)
        elif provider == "none":
            from .llm_providers.extractive_provider import ExtractiveSummarizer

            return ExtractiveSummarizer(self.config)
        else:
            raise ValueError(f"Unsupported LLM provider: {provider}")

    def summarize(
        self,
        text: str,
        title: str,
        source: str,
        max_words: int = 200,
        style: str = "standard",
    ) -> tuple[str, int, TokenUsage]:
        """Generate a summary using the configured provider.

        Args:
            text: Source text to summarize
            title: Article title
            source: Source name
            max_words: Target summary length in words
            style: Summary style template

        Returns:
            Tuple of (summary text, word count, token usage)
        """
        return self.engine.summarize(text, title, source, max_words, style)


def build_summary_prompt(
    text: str, title: str, source: str, max_words: int, style: str = "standard"
) -> str:
    """Build the prompt for summarization.

    Args:
        text: Source text
        title: Article title
        source: Source name
        max_words: Target word count
        style: Summary style

    Returns:
        Formatted prompt string
    """
    # Truncate text if too long (keep first ~3000 words)
    words = text.split()
    if len(words) > 3000:
        text = " ".join(words[:3000]) + "..."

    prompt = f"""Summarize the following article in approximately {max_words} words.

Article Title: {title}
Source: {source}

Use this structure:
- What happened: Key facts and main points (2-3 sentences)
- Why it matters: Context and significance (1-2 sentences)
- What's next: Implications or future outlook (1 sentence, if applicable)

Write in a clear, engaging style. Focus on facts from the article - do not invent information. Include specific details, numbers, or quotes when relevant.

Article text:
{text}

Summary:"""

    return prompt


def count_words(text: str) -> int:
    """Count words in text.

    Args:
        text: Input text

    Returns:
        Word count
    """
    return len(text.split())
