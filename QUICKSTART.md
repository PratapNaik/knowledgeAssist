# KnowledgeAssist Quick Start Guide

Get your first daily brief in 5 minutes!

## Step 1: Install

```bash
# Clone and enter the directory
cd knowledgeassist

# Install with pip
pip install -e .
```

## Step 2: Initialize

```bash
brief init
```

This creates the necessary directories and configuration files.

## Step 3: Set Your API Key

Choose one LLM provider and set up its API key:

### Option A: OpenAI (Recommended for beginners)

```bash
# Add to .env file
echo "OPENAI_API_KEY=sk-your-key-here" >> .env
```

Get a key at: https://platform.openai.com/api-keys

### Option B: Anthropic Claude

```bash
echo "ANTHROPIC_API_KEY=sk-ant-your-key-here" >> .env
```

Edit `config/config.yaml`:
```yaml
llm:
  provider: anthropic
  model: claude-3-5-sonnet-20241022
  api_key_env: ANTHROPIC_API_KEY
```

### Option C: Use Ollama (Free, Local)

```bash
# Install Ollama: https://ollama.ai
ollama pull llama3.2
```

Edit `config/config.yaml`:
```yaml
llm:
  provider: ollama
  model: llama3.2
```

## Step 4: Add Some Sources

The example config already includes a few RSS feeds. To customize:

```bash
# View current sources
brief sources list

# Add your favorite RSS feed
brief sources add \
  --name "My Blog" \
  --type rss \
  --url "https://example.com/feed" \
  --topics tech \
  --priority 0.9

# Or edit config/sources.yaml directly
```

Sync your changes:
```bash
brief sources sync --from-yaml
```

## Step 5: Generate Your First Brief

```bash
# Preview first (generates HTML)
brief preview

# Check the preview
open build/preview/preview-*.html

# If it looks good, generate the PDF
brief run --publish

# View your report
open reports/*/*/report-*.pdf
```

## Next Steps

### Automate with GitHub Actions

1. Push your repo to GitHub
2. Add your API key to repository secrets:
   - Settings → Secrets and variables → Actions
   - New secret: `OPENAI_API_KEY`
3. Enable GitHub Actions
4. The workflow runs daily at 7 AM UTC

### Customize Your Brief

Edit `config/config.yaml`:
- Change `daily_item_limit` to get more/fewer articles
- Adjust `topic_weights` to prioritize topics you care about
- Modify `recency_half_life_hours` to prefer older or newer content

### Customize the Look

Edit `templates/report.html` to change fonts, colors, layout, etc.

## Common Issues

**"No articles found"**
- Run `brief sources test "https://your-feed-url"` to verify
- Check that the RSS feed URL is valid

**"API key not found"**
- Make sure `.env` exists and contains your key
- Check the key name matches `api_key_env` in config.yaml

**"PDF generation failed"**
- Install system dependencies (see README.md)
- On macOS: `brew install cairo pango`
- On Ubuntu: `sudo apt-get install libpango-1.0-0`

## Getting Help

- Check the full [README.md](README.md) for detailed documentation
- Review the [requirements document](KnowledgeAssist.md) for design details
- Open an issue on GitHub

---

Enjoy your automated knowledge briefings! 📰
