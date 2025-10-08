"""Command-line interface for KnowledgeAssist."""

from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional

import typer
from rich import print as rprint
from rich.console import Console
from rich.table import Table

from .config import Config, create_default_config, load_config
from .dedupe import Deduplicator
from .ingest import ContentIngester
from .rank import ArticleRanker
from .report import ReportGenerator
from .sources import SourceManager
from .store import Database
from .summarize import Summarizer

app = typer.Typer(help="KnowledgeAssist - Personal Knowledge Briefing System")
sources_app = typer.Typer(help="Manage content sources")
app.add_typer(sources_app, name="sources")

console = Console()


def get_config() -> Config:
    """Load configuration."""
    config_path = "config/config.yaml"
    if not Path(config_path).exists():
        rprint("[yellow]Config file not found. Creating default configuration...[/yellow]")
        create_default_config(config_path)
    return load_config(config_path)


def get_database() -> Database:
    """Get database instance."""
    return Database("data/briefing.db")


@app.command()
def run(
    date: Optional[str] = typer.Option(
        None, help="Report date (YYYY-MM-DD), defaults to today"
    ),
    publish: bool = typer.Option(False, "--publish", help="Publish the report (generate PDF)"),
    limit: Optional[int] = typer.Option(None, "--limit", help="Override daily item limit"),
):
    """Run the full briefing pipeline."""
    config = get_config()
    db = get_database()

    # Determine report date
    if date is None:
        date = datetime.now().strftime("%Y-%m-%d")

    rprint(f"\n[bold cyan]KnowledgeAssist Pipeline[/bold cyan] - {date}\n")

    try:
        # Start run tracking
        run_id = db.start_run()

        # Step 1: Ingest content
        rprint("[bold]1. Ingesting content from sources...[/bold]")
        ingester = ContentIngester(db)

        # Get cutoff time (last successful run or 48 hours ago)
        last_run = db.get_last_successful_run()
        if last_run and last_run.get("finished_at"):
            since = last_run["finished_at"]
            rprint(f"   Fetching articles since last run: {since}")
        else:
            since = (datetime.now() - timedelta(hours=48)).isoformat()
            rprint(f"   Fetching articles from last 48 hours")

        ingest_stats = ingester.ingest_all_sources(since=since)
        rprint(
            f"   ✓ Processed {ingest_stats['sources_processed']} sources, "
            f"added {ingest_stats['articles_added']} new articles"
        )

        if ingest_stats["errors"]:
            rprint(f"   [yellow]Warnings: {len(ingest_stats['errors'])} sources failed[/yellow]")

        # Step 2: Get candidate articles
        rprint("\n[bold]2. Loading candidate articles...[/bold]")
        articles = db.get_articles_since(since=since)
        rprint(f"   ✓ Loaded {len(articles)} candidate articles")

        if not articles:
            rprint("[yellow]No new articles found. Exiting.[/yellow]")
            db.finish_run(run_id, "completed", {"articles_found": 0})
            return

        # Step 3: Deduplicate
        rprint("\n[bold]3. Deduplicating articles...[/bold]")
        deduplicator = Deduplicator(db, similarity_threshold=0.78)
        unique_articles, clustering_info = deduplicator.deduplicate_and_cluster(articles)
        rprint(
            f"   ✓ {clustering_info['unique_count']} unique articles "
            f"({clustering_info['original_count'] - clustering_info['unique_count']} duplicates removed)"
        )
        rprint(f"   ✓ Identified {clustering_info['cluster_count']} topic clusters")

        # Step 4: Rank and select
        rprint("\n[bold]4. Ranking and selecting articles...[/bold]")
        ranker = ArticleRanker(
            topic_weights=config.prioritization.topic_weights,
            recency_half_life_hours=config.prioritization.recency_half_life_hours,
            diversity_penalty=config.prioritization.diversity_penalty,
        )

        # Use limit override or config value
        item_limit = limit if limit is not None else config.selection.daily_item_limit

        # MVP selection strategy: by date with priority tie-breaking
        selected_articles = ranker.select_by_date_with_priority(unique_articles, item_limit)
        rprint(f"   ✓ Selected top {len(selected_articles)} articles")

        # Step 5: Summarize
        rprint(f"\n[bold]5. Generating summaries using {config.llm.provider}...[/bold]")
        summarizer = Summarizer(config.llm)

        summaries = []
        total_cost = 0.0
        total_input_tokens = 0
        total_output_tokens = 0

        for idx, article in enumerate(selected_articles, 1):
            rprint(f"   [{idx}/{len(selected_articles)}] {article['title'][:60]}...")

            # Check if summary already exists
            existing_summary = db.get_summary_for_article(article["id"])
            if existing_summary:
                summaries.append(
                    (article, existing_summary["text"], existing_summary["word_count"])
                )
                continue

            try:
                summary_text, word_count, token_usage = summarizer.summarize(
                    text=article["text"],
                    title=article["title"],
                    source=article["source_name"],
                    max_words=200,
                )
                summaries.append((article, summary_text, word_count))

                # Track costs
                total_cost += token_usage.cost_usd
                total_input_tokens += token_usage.input_tokens
                total_output_tokens += token_usage.output_tokens
            except Exception as e:
                rprint(f"   [red]✗ Error summarizing: {e}[/red]")
                continue

        rprint(f"   ✓ Generated {len(summaries)} summaries")
        if total_cost > 0:
            rprint(f"   💰 Cost: ${total_cost:.4f} ({total_input_tokens:,} input + {total_output_tokens:,} output tokens)")

        # Step 6: Generate report
        rprint("\n[bold]6. Generating report...[/bold]")
        report_gen = ReportGenerator(config, db)

        # Prepare cost info
        cost_info = {
            "total_cost_usd": total_cost,
            "input_tokens": total_input_tokens,
            "output_tokens": total_output_tokens,
            "provider": config.llm.provider,
            "model": config.llm.model,
        }

        if publish:
            html_path, pdf_path = report_gen.generate_report(
                date=date,
                articles=selected_articles,
                summaries=summaries,
                output_format="pdf",
                cost_info=cost_info,
            )
            rprint(f"   ✓ Report published: [green]{pdf_path}[/green]")
        else:
            preview_path = report_gen.generate_preview(
                date=date,
                articles=selected_articles,
                summaries=summaries,
                cost_info=cost_info,
            )
            rprint(f"   ✓ Preview saved: [cyan]{preview_path}[/cyan]")
            rprint("   [yellow]Use --publish to generate final PDF[/yellow]")

        # Finish run tracking
        metrics = {
            "date": date,
            "sources_processed": ingest_stats["sources_processed"],
            "articles_ingested": ingest_stats["articles_added"],
            "articles_selected": len(selected_articles),
            "summaries_generated": len(summaries),
        }
        db.finish_run(run_id, "completed", metrics)

        rprint("\n[bold green]✓ Pipeline completed successfully![/bold green]\n")

    except Exception as e:
        rprint(f"\n[bold red]✗ Pipeline failed: {e}[/bold red]\n")
        db.finish_run(run_id, "failed", errors=[str(e)])
        raise typer.Exit(code=1)


@app.command()
def preview(
    date: Optional[str] = typer.Option(None, help="Report date (YYYY-MM-DD)"),
):
    """Generate an HTML preview without publishing."""
    if date is None:
        date = datetime.now().strftime("%Y-%m-%d")

    run(date=date, publish=False, limit=None)


@sources_app.command("add")
def sources_add(
    name: str = typer.Option(..., "--name", help="Source name"),
    source_type: str = typer.Option(..., "--type", help="Source type (rss, site, api)"),
    url: str = typer.Option(..., "--url", help="Source URL"),
    priority: float = typer.Option(0.5, "--priority", help="Priority (0.0-1.0)"),
    topics: Optional[str] = typer.Option(None, "--topics", help="Comma-separated topic tags"),
):
    """Add a new content source."""
    config = get_config()
    db = get_database()
    manager = SourceManager(db, config.sources_registry.file)

    topic_tags = [t.strip() for t in topics.split(",")] if topics else []

    try:
        source_id = manager.add_source(
            name=name,
            source_type=source_type,
            url=url,
            topic_tags=topic_tags,
            priority=priority,
        )
        rprint(f"[green]✓ Added source '{name}' (ID: {source_id})[/green]")
    except Exception as e:
        rprint(f"[red]✗ Failed to add source: {e}[/red]")
        raise typer.Exit(code=1)


@sources_app.command("list")
def sources_list(
    all: bool = typer.Option(False, "--all", help="Show disabled sources too"),
):
    """List all content sources."""
    db = get_database()
    manager = SourceManager(db)

    sources = manager.list_sources(enabled_only=not all)

    if not sources:
        rprint("[yellow]No sources configured.[/yellow]")
        return

    table = Table(title="Content Sources")
    table.add_column("ID", style="cyan")
    table.add_column("Name", style="bold")
    table.add_column("Type")
    table.add_column("Priority")
    table.add_column("Topics")
    table.add_column("Status")

    for source in sources:
        status = "✓ Enabled" if source["enabled"] else "✗ Disabled"
        status_style = "green" if source["enabled"] else "red"

        table.add_row(
            str(source["id"]),
            source["name"],
            source["type"],
            f"{source['priority']:.1f}",
            ", ".join(source["topic_tags"]),
            f"[{status_style}]{status}[/{status_style}]",
        )

    console.print(table)


@sources_app.command("remove")
def sources_remove(
    source_id: int = typer.Argument(..., help="Source ID to remove"),
):
    """Remove (disable) a content source."""
    db = get_database()
    manager = SourceManager(db)

    try:
        manager.remove_source(source_id)
        rprint(f"[green]✓ Disabled source ID {source_id}[/green]")
    except Exception as e:
        rprint(f"[red]✗ Failed to remove source: {e}[/red]")
        raise typer.Exit(code=1)


@sources_app.command("test")
def sources_test(
    url: str = typer.Argument(..., help="Source URL to test"),
    source_type: str = typer.Option("rss", "--type", help="Source type"),
):
    """Test fetching from a source."""
    db = get_database()
    manager = SourceManager(db)

    rprint(f"Testing source: {url}")
    result = manager.test_source(url, source_type)

    if result["accessible"]:
        rprint(f"[green]✓ Source is accessible (HTTP {result['status_code']})[/green]")
        rprint(f"  Items found: {result['items_found']}")
    else:
        rprint(f"[red]✗ Source is not accessible[/red]")
        if result["error"]:
            rprint(f"  Error: {result['error']}")


@sources_app.command("import-opml")
def sources_import_opml(
    file: str = typer.Argument(..., help="OPML file path"),
):
    """Import sources from OPML file."""
    config = get_config()
    db = get_database()
    manager = SourceManager(db, config.sources_registry.file)

    try:
        count = manager.import_opml(file)
        rprint(f"[green]✓ Imported {count} sources from {file}[/green]")
    except Exception as e:
        rprint(f"[red]✗ Failed to import OPML: {e}[/red]")
        raise typer.Exit(code=1)


@sources_app.command("export-opml")
def sources_export_opml(
    file: str = typer.Argument(..., help="Output OPML file path"),
):
    """Export sources to OPML file."""
    config = get_config()
    db = get_database()
    manager = SourceManager(db, config.sources_registry.file)

    try:
        manager.export_opml(file)
        rprint(f"[green]✓ Exported sources to {file}[/green]")
    except Exception as e:
        rprint(f"[red]✗ Failed to export OPML: {e}[/red]")
        raise typer.Exit(code=1)


@sources_app.command("sync")
def sources_sync(
    from_yaml: bool = typer.Option(False, "--from-yaml", help="Sync from YAML to database"),
    to_yaml: bool = typer.Option(False, "--to-yaml", help="Sync from database to YAML"),
):
    """Sync sources between YAML file and database."""
    config = get_config()
    db = get_database()
    manager = SourceManager(db, config.sources_registry.file)

    try:
        if from_yaml:
            manager.sync_from_yaml()
            rprint("[green]✓ Synced sources from YAML to database[/green]")
        elif to_yaml:
            manager.sync_to_yaml()
            rprint("[green]✓ Synced sources from database to YAML[/green]")
        else:
            rprint("[yellow]Please specify --from-yaml or --to-yaml[/yellow]")
    except Exception as e:
        rprint(f"[red]✗ Sync failed: {e}[/red]")
        raise typer.Exit(code=1)


@app.command()
def init():
    """Initialize KnowledgeAssist configuration and database."""
    rprint("[bold cyan]Initializing KnowledgeAssist...[/bold cyan]\n")

    # Create config
    config_path = "config/config.yaml"
    if Path(config_path).exists():
        rprint(f"[yellow]Config already exists: {config_path}[/yellow]")
    else:
        create_default_config(config_path)
        rprint(f"[green]✓ Created config: {config_path}[/green]")

    # Create directories
    for directory in ["data", "reports", "logs", "templates", "build/preview"]:
        Path(directory).mkdir(parents=True, exist_ok=True)
    rprint("[green]✓ Created directory structure[/green]")

    # Initialize database
    db = get_database()
    rprint("[green]✓ Initialized database[/green]")

    # Create .env if needed
    env_path = Path(".env")
    if not env_path.exists():
        env_example = Path(".env.example")
        if env_example.exists():
            import shutil

            shutil.copy(env_example, env_path)
            rprint("[green]✓ Created .env from .env.example[/green]")
            rprint("[yellow]  → Remember to add your API keys to .env[/yellow]")

    rprint("\n[bold green]✓ Initialization complete![/bold green]")
    rprint("\nNext steps:")
    rprint("  1. Add your API keys to .env")
    rprint("  2. Add sources with: brief sources add --name '...' --type rss --url '...'")
    rprint("  3. Run a test with: brief preview")


if __name__ == "__main__":
    app()
