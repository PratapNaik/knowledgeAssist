# KnowledgeAssist: Personal Knowledge Brief — Requirements and Technical Design

This document defines requirements and a technical design for a daily, personal knowledge briefing that summarizes content from curated sources and delivers a comprehensive PDF report, optimized for simplicity, reliability, and near‑zero cost. It is intended for use by an LLM or developer to implement the system.

## Objectives
- Deliver a daily personal briefing compiled into a comprehensive PDF.
- Summarize many items quickly in a consistent personal tone.
- Keep cost at or near zero using simple automation and free tooling.
- Be reliable, auditable, and easy to tweak (sources, tone, length).

## Scope
- Ingest new items from RSS and simple scrapers; de‑duplicate and cluster as needed.
- Summarize into concise, styled writeups compiled into a PDF report.
- Generate a single comprehensive PDF ordered by publish date and metadata.
- Automate on a daily schedule with manual preview controls.
- Out of scope: paywalled scraping, complex UI, multi‑user features, podcast/TTS.

## Personas
- Single user/owner with curated interests; prefers hands‑off daily automation but wants easy overrides (sources, tone, topic weights).

## Success Metrics
- Report includes newest items (by publish date) with zero missed high‑priority sources.
- 95% of daily runs complete on schedule with a generated PDF.
- <5% duplicate or near‑duplicate story coverage per report.
- PDFs delivered or stored successfully with metadata and links intact.

## Key Constraints & Assumptions
- Free or open tooling preferred; small local footprint.
- Adhere to robots.txt and source ToS; attribute and link back.
- No private data leaves the machine unless configured by user.
- Works headless (GitHub Actions or cron) with optional preview.

## Functional Requirements
- Source management
  - Add/edit sources with type (`rss`, `site`, `api`), topic tags, priority, language, and parsing hints (e.g., CSS selectors).
  - Respect per‑source throttling and robots.txt.
  - Maintain sources via a simple file (`config/sources.yaml`) and CLI commands to add/list/remove/test; support OPML import/export for RSS feeds.
- Ingestion
  - Fetch latest entries since last run; resolve canonical URLs; extract main content.
  - Store full text, metadata, and fetch diagnostics.
- De‑duplication and clustering
  - Exact: by canonical URL/content hash.
  - Near‑duplicate: text similarity threshold; cluster related items (optional for MVP).
- Prioritization
  - Score by recency, source weight, topic weights, and diversity across clusters.
- LLM providers
  - Pluggable LLM adapter supporting popular providers through API keys (e.g., OpenAI, Anthropic, Google Gemini, Azure OpenAI, Hugging Face Inference, Together, Ollama/local).
  - Configure provider, model, base URL (if applicable), and API key via environment variables; no secrets in repo.
- Selection
  - Sort candidates strictly by publish date (newest first) with priority tie‑breakers.
  - Apply static limit (default 10 items) to determine which summaries are produced.
- Summarization
  - Extract‑then‑abstract pipeline; strict length control per item.
  - Style template: What happened? Why it matters? What’s next?
  - Include metadata block (source, author, publish date, link).
- Report assembly
  - Organize summaries into a daily report ordered by publish date.
  - Generate comprehensive PDF with table of contents, metadata, and source links.
- Delivery (optional)
  - Save PDF locally for archival use.
  - Provide hooks for future email delivery.
- Safety and review
  - Daily preview (HTML or markdown) before PDF finalization.
  - Manual “publish gate” toggle; auto‑publish after configurable window.
- Observability
  - Structured logs, run summaries, report metrics, and error notifications.

## Selection Policy (MVP)
- Global static limit: process a fixed number of items per day across all sources.
- Default: `daily_item_limit = 10` (configurable).
- Candidate set: newest items since last successful run across enabled sources, after exact de‑duplication by canonical URL/content hash.
- Ordering: sort by recency, then by optional source `priority` (if provided) to break ties.
- Selection: take the top `daily_item_limit` items; clustering/roundups are optional enhancements and not required for MVP.
- Overrides: the CLI may override via `--limit N` for ad‑hoc runs.

## Non‑Functional Requirements
- Reliability: idempotent runs; safe re‑runs; retries with backoff.
- Performance: daily run completes in <30 minutes on modest CPU; incremental caching.
- Portability: Python‑first stack; minimal external services; runs on Linux/macOS/GitHub Actions.
- Cost: free or negligible (open tooling; no per-item fees); no vendor lock‑in.
- Privacy: store only necessary content; redact PII if configured; local caches.

## High‑Level Architecture
- Scheduler: cron or GitHub Actions triggers daily pipeline.
- Ingestor: RSS fetch + optional scraper; content cleaner.
- Store: SQLite for sources, articles, summaries, reports, run logs; local cache for raw HTML and assets. Optionally mirror sources in `config/sources.yaml` for human‑friendly editing.
- Intelligence layer: dedup/cluster, rank, and summarize (pluggable LLM adapter).
- Report composer: outline builder + PDF templating.
- Publisher: PDF exporter and artifact manager; notifier for preview and results.

## Data Model (SQLite)
- `sources(id, name, type, url, topic_tags, priority, enabled, last_checked_at, parser_hints_json)`
- `articles(id, source_id, url, canonical_url, title, author, published_at, fetched_at, language, raw_html_path, text, content_hash)`
- `clusters(id, label, score, created_at)`
- `article_clusters(article_id, cluster_id, similarity)`
- `summaries(id, article_id, cluster_id, style, word_count, text, model, prompt_version, created_at)`
- `reports(id, date, title, item_count, status, pdf_path)`
- `report_items(id, report_id, order_index, title, source_name, url, summary_id, words)`
- `runs(id, started_at, finished_at, status, metrics_json, errors_json)`

## Configuration (YAML, example)
```yaml
report:
  title: "My Daily Knowledge Brief"
  author: "Me"
  timezone: "America/New_York"
  include_table_of_contents: true

llm:
  provider: openai               # one of: openai|anthropic|gemini|azure_openai|huggingface|together|ollama|none
  model: gpt-4o-mini             # model name per provider
  api_key_env: OPENAI_API_KEY    # environment variable holding the API key
  base_url: null                 # optional override (e.g., Azure endpoint or self-hosted proxy)
  max_tokens: 1024
  temperature: 0.3

sources:
  - name: Ars Technica
    type: rss
    url: https://arstechnica.com/feed/
    topic_tags: [tech]
    priority: 0.8
  - name: My Fav Blog
    type: site
    url: https://example.com
    parser_hints:
      article_selector: main article
    topic_tags: [ai, research]
    priority: 1.0

sources_registry:
  file: config/sources.yaml      # canonical list for easy editing/versioning
  allow_overrides_in_db: true    # runtime adds/edits synced to SQLite, exportable back to YAML

prioritization:
  topic_weights:
    ai: 1.5
    research: 1.2
  diversity_penalty: 0.2
  recency_half_life_hours: 36

selection:
  daily_item_limit: 10

report_output:
  format: pdf
  template_path: templates/report.html
  output_dir: reports/
  email_enabled: false
  email_to: null

notifications:
  preview: save_only
  email: null
  telegram_bot_token: null
  chat_id: null
```

## Summarization Design
- Extraction: clean HTML → main text via readability/trafilatura; strip boilerplate and ads; language detect.
- Dedup and clustering:
  - Exact dedup by canonical URL and `sha256(text)`.
  - Near‑duplicate clustering: TF‑IDF + cosine similarity (scikit‑learn) or Sentence‑Transformer (optional) with threshold (e.g., 0.78).
- Ranking:
  - `score = priority * topic_weight * recency_decay * cluster_diversity_factor`.
- Word budgeting:
  - Target summary length 150–250 words per item (configurable).
  - Global daily word budget derived from `daily_item_limit * avg_words_per_item` for report sizing.
- Style template (single pass):
  - Inputs: title, source, date, cleaned text, 3–5 key facts (extracted via noun/verb phrase frequency), user tone.
  - Output: 2–3 headline bullets (optional), 1–2 paragraph narrative, one‑line “Why it matters”.
- LLM adapter interface:
  - Engines: `local_ollama`, `openai`, `hf_transformers`, `none` (extractive baseline).
  - Provide `summarize(text, tokens, style, instructions, context)` → `summary_text`, `word_count`.
- Hallucination control:
  - Include verbatim quotes sparingly; require source attribution; forbid invented numbers; include “link to source” in summary body.
- Merging related stories:
  - If cluster size > 1 and budget tight, synthesize a single “roundup” summary mentioning each source.

## Report Composition & PDF Generation
- Template engine: generate HTML (Jinja2) with sections for metadata, summaries, highlights, and source links.
- Styling: CSS tuned for readability (fonts, headings, callouts). Ensure print/PDF compatibility.
- PDF renderer: `weasyprint` or `wkhtmltopdf` (free) to convert HTML to PDF.
- Structure: title page, table of contents (if enabled), per‑summary section with metadata block and summary body, appendix with source links.
- Asset bundling: embed fonts (if allowed) and cover image; ensure offline readability.
- Output: save PDF to `reports/YYYY/MM/report-YYYY-MM-DD.pdf`; maintain manifest in database for retrieval.
- Optional future: email PDF via SMTP after generation, with retry and logging.

## Scheduling & Orchestration
- CLI commands
  - `brief run --date YYYY-MM-DD --publish [--limit N]`
  - `brief preview --date YYYY-MM-DD` (no publish; outputs HTML/PDF draft)
  - `brief sources add|list|remove|test`
  - `brief sources import-opml <file.opml> | export-opml <file.opml>`
  - `brief sources sync --from-yaml | --to-yaml`  (round-trip with `config/sources.yaml`)
- GitHub Actions (daily, UTC time)
  - Steps: checkout → setup Python → install deps → cache models → run `brief run --publish` → commit `reports/` artifacts → push (optional).
  - Secrets: optional `SMTP_*` for future email delivery.
- Local cron alternative
  - Run `brief run --publish`; optional mail preview using local `sendmail`.

## Error Handling & Observability
- Retries with exponential backoff for network fetches and LLM/PDF generation calls.
- Idempotency: maintain `runs` table and checkpoint after each stage; skip completed steps on re‑run.
- Logging: JSON logs to `logs/YYYY-MM-DD.json`; include counts, durations, warnings.
- Notifications: save preview assets to `build/preview/`; optionally send a short message (count of items, word totals, top 3 sources).

## Security & Compliance
- Respect robots.txt and `nofollow`; skip blocked domains.
- Only store content needed for summarization; attribute every item.
- Configurable “do‑not‑cover” domains and phrases.
- Clear disclaimer in report preface: “For personal use; links to originals provided.”
- Secrets management: read API keys from environment variables or a local uncommitted `.env` file; never commit secrets to VCS.

## Tech Stack
- Python 3.11+
- Packages: `feedparser`, `httpx`, `trafilatura` (or `readability-lxml`), `beautifulsoup4`, `scikit-learn`, `numpy`, `pydantic`, `jinja2`, `python-dateutil`, `weasyprint` (or wrapper around `wkhtmltopdf`), `python-dotenv`, `opml` (for OPML import/export), provider SDKs as needed (`openai`, `anthropic`, `google-generativeai`, `azure-ai-inference` or `azure-ai-openai`, `huggingface_hub`, `ollama`).
- Binaries: `wkhtmltopdf` (if chosen) or system libraries for `weasyprint`.
- Storage: SQLite (`sqlite3` stdlib) + filesystem cache in `data/` + `reports/` output directory.

## Project Structure (proposed)
- `src/briefing/config.py` (load/validate YAML)
- `src/briefing/sources.py` (manage sources; test fetch)
- `src/briefing/ingest.py` (RSS fetch, scrape, clean)
- `src/briefing/store.py` (SQLite models/queries)
- `src/briefing/dedupe.py` (hashing, similarity, clustering)
- `src/briefing/rank.py` (scoring and selection)
- `src/briefing/summarize.py` (LLM adapter + templates)
- `src/briefing/llm_providers/` (provider-specific adapters and clients)
- `src/briefing/report.py` (PDF/HTML composition and export)
- `src/briefing/publish.py` (artifact management, optional email)
- `src/briefing/cli.py` (argparse/typer entrypoints)
- `data/` (raw html, text, db)
- `reports/` (generated PDFs and manifests)
- `config/config.yaml`
- `config/sources.yaml` (human-editable list of sources)
- `tests/` (unit tests for pipeline stages)

## LLM Implementation Notes
- Keep modules small and pure; pass explicit dependencies (no global state).
- Ensure each stage is independently runnable and cache‑aware (e.g., if summarization exists, skip).
- Use Jinja2 for report templates so copy tweaks don’t require code changes.
- Provide deterministic filenames (e.g., `report-YYYY-MM-DD.pdf`) and update manifest atomically.
- Provide a “dry run” mode for rapid iteration (no external writes, no PDF export).
- Validate PDF generation and ensure hyperlinks function in output.
- LLM providers:
  - Single `Summarizer` interface with adapters for each provider. Map `provider` to client, read `api_key_env`, handle base URLs and rate limiting, and expose a uniform `summarize()` signature.
  - Support local/offline via `ollama` when no API key is present; fallback to extractive summarization if `provider=none`.

## MVP Build Plan
- Phase 1: Ingest → Dedup → Summarize (top 10 by publish date) → HTML draft → PDF export.
- Phase 2: Scheduling via cron/GitHub Actions + report manifest + preview gate.
- Phase 3: Optional clustering, topic tagging, email delivery, richer analytics.

## Next Steps (for kickoff)
- Confirm source list and topics; decide RSS vs. scraping per site.
- Lock summary template and tone; draft 2–3 sample summaries.
- Prototype the HTML/PDF layout to validate formatting for desktop and mobile readers.
- Choose automation home (GitHub Actions vs. local cron) and outline pipeline stages.
- Pick initial LLM provider and set the `API_KEY` as an environment variable; create a local `.env` (uncommitted) for development.
- Create an initial `config/sources.yaml` or export from your RSS reader via OPML and import with `brief sources import-opml`.
