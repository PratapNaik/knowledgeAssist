# Contributing to KnowledgeAssist

Thank you for your interest in contributing to KnowledgeAssist! This document provides guidelines and information for contributors.

## Development Setup

### Prerequisites

- Python 3.11 or higher
- pip and virtualenv
- Git

### Initial Setup

```bash
# Clone the repository
git clone https://github.com/yourusername/knowledgeassist.git
cd knowledgeassist

# Create a virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install in development mode with dev dependencies
pip install -e ".[dev]"

# Initialize the project
brief init
```

### Running Locally

```bash
# Set up your environment
cp .env.example .env
# Edit .env with your API keys

# Add test sources
brief sources sync --from-yaml

# Run a preview
brief preview
```

## Code Style

We use automated formatters and linters:

```bash
# Format code
black src/

# Lint code
ruff check src/

# Type checking (optional)
mypy src/
```

### Style Guidelines

- Follow PEP 8
- Use type hints for function signatures
- Maximum line length: 100 characters
- Use descriptive variable names
- Add docstrings for public functions

Example:
```python
def fetch_articles(source_id: int, limit: int = 10) -> list[dict]:
    """Fetch articles from a specific source.

    Args:
        source_id: Database ID of the source
        limit: Maximum number of articles to fetch

    Returns:
        List of article dictionaries
    """
    pass
```

## Project Structure

```
src/briefing/
├── cli.py          # Command-line interface (Typer)
├── config.py       # Configuration models (Pydantic)
├── store.py        # Database layer (SQLite)
├── sources.py      # Source management
├── ingest.py       # Content fetching
├── dedupe.py       # Deduplication logic
├── rank.py         # Ranking algorithms
├── summarize.py    # LLM interface
├── report.py       # Report generation
└── llm_providers/  # Provider implementations
```

## Adding New Features

### Adding a New LLM Provider

1. Create a new file in `src/briefing/llm_providers/`:

```python
# src/briefing/llm_providers/myprovider.py
from ..config import LLMConfig
from ..summarize import SummarizerInterface, build_summary_prompt, count_words

class MyProviderSummarizer(SummarizerInterface):
    def __init__(self, config: LLMConfig):
        self.config = config
        # Initialize your client

    def summarize(self, text: str, title: str, source: str,
                  max_words: int = 200, style: str = "standard") -> tuple[str, int]:
        # Implementation
        pass
```

2. Register it in `src/briefing/summarize.py`:

```python
def _create_engine(self) -> SummarizerInterface:
    provider = self.config.provider.lower()

    if provider == "myprovider":
        from .llm_providers.myprovider import MyProviderSummarizer
        return MyProviderSummarizer(self.config)
    # ... existing providers
```

3. Update the config pattern in `src/briefing/config.py`:

```python
provider: str = Field(
    default="openai",
    pattern="^(openai|anthropic|gemini|...|myprovider|none)$",
)
```

4. Document it in README.md

### Adding a New Source Type

1. Update the source type validation in `config.py`
2. Implement fetching logic in `ingest.py`
3. Add parser hints to the source model if needed

### Adding a New CLI Command

Add to `cli.py`:

```python
@app.command()
def mycommand(
    arg: str = typer.Argument(..., help="Description"),
    option: bool = typer.Option(False, "--flag", help="Description"),
):
    """Command description for --help."""
    # Implementation
```

## Testing

### Running Tests

```bash
# Run all tests
pytest

# Run with coverage
pytest --cov=src/briefing --cov-report=html

# Run specific test file
pytest tests/test_store.py

# Run with verbose output
pytest -v
```

### Writing Tests

Create test files in `tests/`:

```python
# tests/test_dedupe.py
import pytest
from briefing.dedupe import Deduplicator

def test_exact_deduplication():
    """Test that exact duplicates are removed."""
    articles = [
        {"canonical_url": "https://example.com/1", "content_hash": "abc123"},
        {"canonical_url": "https://example.com/1", "content_hash": "abc123"},
    ]

    deduper = Deduplicator(mock_db)
    unique = deduper.deduplicate_exact(articles)

    assert len(unique) == 1
```

## Pull Request Process

1. **Fork and Clone**
   ```bash
   git clone https://github.com/your-username/knowledgeassist.git
   ```

2. **Create a Branch**
   ```bash
   git checkout -b feature/my-new-feature
   # or
   git checkout -b fix/issue-123
   ```

3. **Make Changes**
   - Write code
   - Add tests
   - Update documentation
   - Run formatters and linters

4. **Commit**
   ```bash
   git add .
   git commit -m "Add: description of changes"
   ```

   Use conventional commit prefixes:
   - `Add:` - New feature
   - `Fix:` - Bug fix
   - `Update:` - Improvements to existing features
   - `Refactor:` - Code restructuring
   - `Docs:` - Documentation changes
   - `Test:` - Adding tests

5. **Push and Create PR**
   ```bash
   git push origin feature/my-new-feature
   ```

   Then create a Pull Request on GitHub with:
   - Clear description of changes
   - Reference any related issues
   - Screenshots if UI-related

## Areas for Contribution

### High Priority

- [ ] Unit tests for core modules
- [ ] Integration tests for full pipeline
- [ ] More LLM providers (Azure OpenAI, etc.)
- [ ] Enhanced error handling and retry logic
- [ ] Performance optimizations

### Medium Priority

- [ ] Email delivery implementation
- [ ] Enhanced clustering algorithms
- [ ] More sophisticated ranking strategies
- [ ] RSS feed autodiscovery
- [ ] Podcast/audio transcript support

### Documentation

- [ ] Video tutorial
- [ ] More usage examples
- [ ] API documentation
- [ ] Deployment guides (Docker, systemd)

### Nice to Have

- [ ] Web UI (optional)
- [ ] Mobile app integration
- [ ] Multi-language support
- [ ] Advanced analytics dashboard
- [ ] Source recommendation engine

## Bug Reports

When reporting bugs, please include:

1. **Description**: Clear description of the issue
2. **Steps to Reproduce**: Exact steps to reproduce the bug
3. **Expected Behavior**: What should happen
4. **Actual Behavior**: What actually happens
5. **Environment**:
   - OS and version
   - Python version
   - KnowledgeAssist version
   - Relevant config settings
6. **Logs**: Any relevant error messages or logs

## Feature Requests

For feature requests, please describe:

1. **Use Case**: What problem does this solve?
2. **Proposed Solution**: How should it work?
3. **Alternatives**: What alternatives have you considered?
4. **Additional Context**: Any other relevant information

## Code of Conduct

- Be respectful and inclusive
- Provide constructive feedback
- Focus on what is best for the project
- Show empathy towards other contributors

## Questions?

- Open a GitHub issue with the `question` label
- Check existing issues and discussions first

## License

By contributing, you agree that your contributions will be licensed under the MIT License.

---

Thank you for contributing to KnowledgeAssist! 🎉
