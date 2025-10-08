"""Ollama local LLM provider for summarization."""

import ollama

from ..config import LLMConfig
from ..summarize import SummarizerInterface, TokenUsage, build_summary_prompt, count_words


class OllamaSummarizer(SummarizerInterface):
    """Ollama local LLM-based summarizer."""

    def __init__(self, config: LLMConfig):
        """Initialize Ollama client.

        Args:
            config: LLM configuration
        """
        self.config = config

    def summarize(
        self,
        text: str,
        title: str,
        source: str,
        max_words: int = 200,
        style: str = "standard",
    ) -> tuple[str, int, TokenUsage]:
        """Generate summary using Ollama.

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
            response = ollama.chat(
                model=self.config.model,
                messages=[
                    {
                        "role": "system",
                        "content": "You are a skilled journalist who writes concise, informative summaries.",
                    },
                    {"role": "user", "content": prompt},
                ],
            )

            summary = response["message"]["content"].strip()
            word_count = count_words(summary)

            # Ollama is local and free
            token_usage = TokenUsage(
                input_tokens=0,
                output_tokens=0,
                total_tokens=0,
                cost_usd=0.0,
            )

            return summary, word_count, token_usage

        except Exception as e:
            raise RuntimeError(f"Ollama summarization failed: {e}")
