"""Extractive (non-LLM) summarizer as fallback."""

from ..config import LLMConfig
from ..summarize import SummarizerInterface, TokenUsage, count_words


class ExtractiveSummarizer(SummarizerInterface):
    """Simple extractive summarizer that doesn't use LLMs."""

    def __init__(self, config: LLMConfig):
        """Initialize extractive summarizer.

        Args:
            config: LLM configuration (unused)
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
        """Generate extractive summary.

        Args:
            text: Source text
            title: Article title
            source: Source name
            max_words: Target word count
            style: Summary style

        Returns:
            Tuple of (summary, word count, token usage)
        """
        # Simple extractive approach: take first N sentences
        sentences = text.split(". ")

        summary_sentences = []
        word_count = 0

        for sentence in sentences:
            sentence = sentence.strip()
            if not sentence:
                continue

            sentence_words = len(sentence.split())

            if word_count + sentence_words > max_words and summary_sentences:
                break

            summary_sentences.append(sentence)
            word_count += sentence_words

        summary = ". ".join(summary_sentences)
        if summary and not summary.endswith("."):
            summary += "."

        # Add metadata
        summary = f"**{title}** (Source: {source})\n\n{summary}"

        # Extractive is free (no LLM)
        token_usage = TokenUsage(
            input_tokens=0,
            output_tokens=0,
            total_tokens=0,
            cost_usd=0.0,
        )

        return summary, count_words(summary), token_usage
