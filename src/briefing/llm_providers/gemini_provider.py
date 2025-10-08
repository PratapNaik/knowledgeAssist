"""Google Gemini provider for summarization."""

import google.generativeai as genai

from ..config import LLMConfig
from ..summarize import SummarizerInterface, TokenUsage, build_summary_prompt, count_words


class GeminiSummarizer(SummarizerInterface):
    """Google Gemini-based summarizer."""

    def __init__(self, config: LLMConfig):
        """Initialize Gemini client.

        Args:
            config: LLM configuration
        """
        self.config = config
        api_key = config.get_api_key()

        if not api_key:
            raise ValueError(f"API key not found in environment variable: {config.api_key_env}")

        genai.configure(api_key=api_key)
        self.model = genai.GenerativeModel(config.model)

    def summarize(
        self,
        text: str,
        title: str,
        source: str,
        max_words: int = 200,
        style: str = "standard",
    ) -> tuple[str, int, TokenUsage]:
        """Generate summary using Google Gemini.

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
            response = self.model.generate_content(
                prompt,
                generation_config=genai.types.GenerationConfig(
                    max_output_tokens=self.config.max_tokens,
                    temperature=self.config.temperature,
                ),
            )

            summary = response.text.strip()
            word_count = count_words(summary)

            # Gemini API doesn't always provide token counts in free tier
            # Return zero-cost for now (or could estimate)
            token_usage = TokenUsage(
                input_tokens=0,
                output_tokens=0,
                total_tokens=0,
                cost_usd=0.0,
            )

            return summary, word_count, token_usage

        except Exception as e:
            raise RuntimeError(f"Gemini summarization failed: {e}")
