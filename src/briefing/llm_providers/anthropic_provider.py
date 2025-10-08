"""Anthropic Claude provider for summarization."""

from anthropic import Anthropic

from ..config import LLMConfig
from ..summarize import SummarizerInterface, TokenUsage, build_summary_prompt, count_words

# Anthropic pricing per 1M tokens (as of 2024)
ANTHROPIC_PRICING = {
    "claude-3-5-sonnet-20241022": {"input": 3.00, "output": 15.00},
    "claude-3-5-haiku-20241022": {"input": 0.80, "output": 4.00},
    "claude-3-opus": {"input": 15.00, "output": 75.00},
    "claude-3-sonnet": {"input": 3.00, "output": 15.00},
    "claude-3-haiku": {"input": 0.25, "output": 1.25},
}


class AnthropicSummarizer(SummarizerInterface):
    """Anthropic Claude-based summarizer."""

    def __init__(self, config: LLMConfig):
        """Initialize Anthropic client.

        Args:
            config: LLM configuration
        """
        self.config = config
        api_key = config.get_api_key()

        if not api_key:
            raise ValueError(f"API key not found in environment variable: {config.api_key_env}")

        self.client = Anthropic(api_key=api_key)

    def summarize(
        self,
        text: str,
        title: str,
        source: str,
        max_words: int = 200,
        style: str = "standard",
    ) -> tuple[str, int, TokenUsage]:
        """Generate summary using Anthropic Claude.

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
            response = self.client.messages.create(
                model=self.config.model,
                max_tokens=self.config.max_tokens,
                temperature=self.config.temperature,
                messages=[{"role": "user", "content": prompt}],
            )

            summary = response.content[0].text.strip()
            word_count = count_words(summary)

            # Calculate cost
            input_tokens = response.usage.input_tokens
            output_tokens = response.usage.output_tokens
            total_tokens = input_tokens + output_tokens

            # Get pricing for this model
            model_key = self.config.model
            if model_key not in ANTHROPIC_PRICING:
                # Try to match partial model names
                for key in ANTHROPIC_PRICING:
                    if key in model_key:
                        model_key = key
                        break
                else:
                    # Default to haiku pricing if unknown
                    model_key = "claude-3-haiku"

            pricing = ANTHROPIC_PRICING[model_key]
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
            raise RuntimeError(f"Anthropic summarization failed: {e}")
