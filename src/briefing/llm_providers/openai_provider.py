"""OpenAI provider for summarization."""

from typing import Optional

from openai import OpenAI

from ..config import LLMConfig
from ..summarize import SummarizerInterface, TokenUsage, build_summary_prompt, count_words

# OpenAI pricing per 1M tokens (as of 2024)
OPENAI_PRICING = {
    "gpt-4o": {"input": 2.50, "output": 10.00},
    "gpt-4o-mini": {"input": 0.150, "output": 0.600},
    "gpt-4-turbo": {"input": 10.00, "output": 30.00},
    "gpt-4": {"input": 30.00, "output": 60.00},
    "gpt-3.5-turbo": {"input": 0.50, "output": 1.50},
}


class OpenAISummarizer(SummarizerInterface):
    """OpenAI-based summarizer."""

    def __init__(self, config: LLMConfig):
        """Initialize OpenAI client.

        Args:
            config: LLM configuration
        """
        self.config = config
        api_key = config.get_api_key()

        if not api_key:
            raise ValueError(f"API key not found in environment variable: {config.api_key_env}")

        kwargs = {"api_key": api_key}
        if config.base_url:
            kwargs["base_url"] = config.base_url

        self.client = OpenAI(**kwargs)

    def summarize(
        self,
        text: str,
        title: str,
        source: str,
        max_words: int = 200,
        style: str = "standard",
    ) -> tuple[str, int, TokenUsage]:
        """Generate summary using OpenAI.

        Args:
            text: Source text
            title: Article title
            source: Source name
            max_words: Target word count
            style: Summary style

        Returns:
            Tuple of (summary, word count, token usage)
        """
        prompt = build_summary_prompt(text, title, source, max_words, style)

        try:
            response = self.client.chat.completions.create(
                model=self.config.model,
                messages=[
                    {
                        "role": "system",
                        "content": "You are a skilled journalist who writes concise, informative summaries.",
                    },
                    {"role": "user", "content": prompt},
                ],
                max_tokens=self.config.max_tokens,
                temperature=self.config.temperature,
            )

            summary = response.choices[0].message.content.strip()
            word_count = count_words(summary)

            # Calculate cost
            usage = response.usage
            input_tokens = usage.prompt_tokens
            output_tokens = usage.completion_tokens
            total_tokens = usage.total_tokens

            # Get pricing for this model
            model_key = self.config.model
            if model_key not in OPENAI_PRICING:
                # Try to match partial model names
                for key in OPENAI_PRICING:
                    if key in model_key:
                        model_key = key
                        break
                else:
                    # Default to gpt-4o-mini pricing if unknown
                    model_key = "gpt-4o-mini"

            pricing = OPENAI_PRICING[model_key]
            cost_usd = (input_tokens * pricing["input"] / 1_000_000) + (
                output_tokens * pricing["output"] / 1_000_000
            )

            token_usage = TokenUsage(
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                total_tokens=total_tokens,
                cost_usd=cost_usd,
            )

            return summary, word_count, token_usage

        except Exception as e:
            raise RuntimeError(f"OpenAI summarization failed: {e}")
