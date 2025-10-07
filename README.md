# KnowledgeAssist

**Personal Knowledge Briefing System** — Daily curated news and content summaries delivered as a comprehensive PDF report.

KnowledgeAssist fetches content from your curated RSS feeds and websites, uses AI to generate concise summaries, and compiles everything into a beautifully formatted daily PDF report.

## Features

- 📰 **Multi-source ingestion** - RSS feeds, websites, and APIs
- 🤖 **AI-powered summaries** - Pluggable LLM providers (OpenAI, Anthropic, Google Gemini, Ollama)
- 📊 **Smart ranking** - Priority-based selection with recency scoring
- 🔍 **Deduplication** - Automatic detection and clustering of similar articles
- 📄 **PDF reports** - Professional, printer-friendly daily briefs
- ⚙️ **Fully automated** - GitHub Actions workflow for daily generation
- 🎨 **Customizable** - YAML configuration and Jinja2 templates
- 💾 **Local-first** - SQLite database, no cloud dependencies
- 🔒 **Privacy-focused** - All processing happens locally

## Quick Start

### 1. Installation

```bash
# Clone the repository
git clone https://github.com/yourusername/knowledgeassist.git
cd knowledgeassist

# Install dependencies
pip install -e .

# Initialize the system
brief init
```

### 2. Configuration

Set up your API key for the LLM provider:

```bash
# Copy the example environment file
cp .env.example .env

# Edit .env and add your API key
# For OpenAI:
echo "OPENAI_API_KEY=sk-..." >> .env
```

Edit `config/config.yaml` to customize your preferences:

```yaml
llm:
  provider: openai        # or anthropic, gemini, ollama, none
  model: gpt-4o-mini

selection:
  daily_item_limit: 10    # Number of articles per day
```

### 3. Add Sources

Add RSS feeds or websites to track:

```bash
# Add a single source
brief sources add \
  --name "Ars Technica" \
  --type rss \
  --url "https://feeds.arstechnica.com/arstechnica/index" \
  --topics tech \
  --priority 0.8

# Or import from OPML (RSS reader export)
brief sources import-opml my-feeds.opml

# Or edit config/sources.yaml directly and sync
brief sources sync --from-yaml
```

### 4. Generate Your First Brief

```bash
# Preview (generates HTML only)
brief preview

# Full run (generates PDF)
brief run --publish
```

## CLI Commands

### Main Commands

```bash
# Initialize KnowledgeAssist
brief init

# Run the full pipeline
brief run [--publish] [--date YYYY-MM-DD] [--limit N]

# Generate HTML preview
brief preview [--date YYYY-MM-DD]
```

### Source Management

```bash
# Add a source
brief sources add --name "..." --type rss --url "..."

# List all sources
brief sources list [--all]

# Test a source URL
brief sources test "https://example.com/feed"

# Remove (disable) a source
brief sources remove SOURCE_ID

# Import from OPML
brief sources import-opml feeds.opml

# Export to OPML
brief sources export-opml my-feeds.opml

# Sync between YAML and database
brief sources sync --from-yaml
brief sources sync --to-yaml
```

## Configuration

### Main Config (`config/config.yaml`)

```yaml
report:
  title: "My Daily Knowledge Brief"
  author: "Your Name"
  include_table_of_contents: true

llm:
  provider: openai              # openai|anthropic|gemini|ollama|none
  model: gpt-4o-mini
  api_key_env: OPENAI_API_KEY
  max_tokens: 1024
  temperature: 0.3

prioritization:
  topic_weights:
    ai: 1.5                     # Boost articles with "ai" tag
    tech: 1.1
  recency_half_life_hours: 36   # How quickly older articles lose priority
  diversity_penalty: 0.2        # Reduce repeated coverage of same story

selection:
  daily_item_limit: 10          # Max articles per report
```

### Sources Config (`config/sources.yaml`)

```yaml
sources:
  - name: Ars Technica
    type: rss
    url: https://feeds.arstechnica.com/arstechnica/index
    topic_tags: [tech]
    priority: 0.8

  - name: TechCrunch
    type: rss
    url: https://techcrunch.com/feed/
    topic_tags: [tech, startups]
    priority: 0.7
```

## LLM Providers

### OpenAI

```bash
export OPENAI_API_KEY=sk-...
```

```yaml
llm:
  provider: openai
  model: gpt-4o-mini  # or gpt-4o, gpt-3.5-turbo
```

### Anthropic Claude

```bash
export ANTHROPIC_API_KEY=sk-ant-...
```

```yaml
llm:
  provider: anthropic
  model: claude-3-5-sonnet-20241022  # or claude-3-haiku, etc.
```

### Google Gemini

```bash
export GOOGLE_API_KEY=AIza...
```

```yaml
llm:
  provider: gemini
  model: gemini-1.5-flash  # or gemini-1.5-pro
```

### Ollama (Local)

```bash
# Install and run Ollama locally
ollama pull llama3.2
```

```yaml
llm:
  provider: ollama
  model: llama3.2
```

### Extractive (No LLM)

```yaml
llm:
  provider: none  # Uses simple extractive summarization
```

## Automation

### GitHub Actions (Recommended)

1. Enable Actions in your repository settings
2. Add your API key to repository secrets:
   - Go to Settings → Secrets and variables → Actions
   - Add secret: `OPENAI_API_KEY` (or `ANTHROPIC_API_KEY`, etc.)
3. The workflow runs daily at 7 AM UTC (edit `.github/workflows/daily-brief.yml` to change)

### Local Cron

```bash
# Edit crontab
crontab -e

# Add daily run at 7 AM
0 7 * * * cd /path/to/knowledgeassist && /path/to/venv/bin/brief run --publish
```

## Output

Reports are saved to:
- **PDF**: `reports/YYYY/MM/report-YYYY-MM-DD.pdf`
- **HTML Preview**: `build/preview/preview-YYYY-MM-DD.html`
- **Logs**: `logs/YYYY-MM-DD.json`

## Project Structure

```
knowledgeassist/
├── src/briefing/
│   ├── cli.py              # Command-line interface
│   ├── config.py           # Configuration management
│   ├── store.py            # SQLite database layer
│   ├── sources.py          # Source management
│   ├── ingest.py           # Content fetching and parsing
│   ├── dedupe.py           # Deduplication and clustering
│   ├── rank.py             # Article ranking and selection
│   ├── summarize.py        # LLM summarization interface
│   ├── report.py           # Report generation and PDF export
│   └── llm_providers/      # Provider-specific implementations
├── config/
│   ├── config.yaml         # Main configuration
│   └── sources.yaml        # Content sources
├── templates/
│   └── report.html         # Jinja2 report template
├── data/                   # SQLite DB and cache
├── reports/                # Generated PDFs
└── logs/                   # Run logs
```

## Development

### Running Tests

```bash
pip install -e ".[dev]"
pytest
```

### Code Formatting

```bash
black src/
ruff check src/
```

### Customizing the Template

Edit `templates/report.html` to customize the PDF layout and styling.

## Troubleshooting

### PDF Generation Fails

WeasyPrint requires system libraries. Install them:

```bash
# macOS
brew install cairo pango gdk-pixbuf libffi

# Ubuntu/Debian
sudo apt-get install libpango-1.0-0 libharfbuzz0b libffi-dev

# Or use wkhtmltopdf as an alternative (modify report.py)
```

### No Articles Found

- Check that sources are enabled: `brief sources list`
- Test source accessibility: `brief sources test "https://..."`
- Verify the feed URL is correct

### LLM Summarization Errors

- Ensure your API key is set: `echo $OPENAI_API_KEY`
- Check your API quota/billing
- Try a different model or provider

## Requirements

- Python 3.11+
- SQLite 3
- System libraries for PDF generation (see above)

## License

MIT License - see [LICENSE](LICENSE) file for details.

## Contributing

Contributions welcome! Please open an issue or submit a pull request.

## Credits

Built with:
- [feedparser](https://github.com/kurtmckee/feedparser) - RSS/Atom parsing
- [trafilatura](https://github.com/adbar/trafilatura) - Web content extraction
- [WeasyPrint](https://github.com/Kozea/WeasyPrint) - PDF generation
- [Typer](https://github.com/tiangolo/typer) - CLI framework
- [Jinja2](https://github.com/pallets/jinja) - Templating

---

**For personal use only.** Respects robots.txt and source ToS. All content is attributed to original sources.
