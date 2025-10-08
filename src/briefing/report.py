"""Report generation and PDF export."""

from datetime import datetime
from pathlib import Path
from typing import Optional

from jinja2 import Environment, FileSystemLoader

from .config import Config
from .store import Database


class ReportGenerator:
    """Generates HTML and PDF reports."""

    def __init__(self, config: Config, db: Database):
        """Initialize report generator.

        Args:
            config: Application configuration
            db: Database instance
        """
        self.config = config
        self.db = db

        # Set up Jinja2 template environment
        template_path = Path(config.report_output.template_path).parent
        self.jinja_env = Environment(
            loader=FileSystemLoader(str(template_path)),
            autoescape=True,
        )

    def generate_report(
        self,
        date: str,
        articles: list[dict],
        summaries: list[tuple[dict, str, int]],
        output_format: str = "pdf",
        cost_info: Optional[dict] = None,
    ) -> tuple[Optional[str], Optional[str]]:
        """Generate a report from articles and summaries.

        Args:
            date: Report date (YYYY-MM-DD)
            articles: List of article dictionaries
            summaries: List of (article, summary_text, word_count) tuples
            output_format: Output format ('html', 'pdf', or 'both')
            cost_info: Optional dictionary with LLM cost information

        Returns:
            Tuple of (html_path, pdf_path)
        """
        # Create report record in database
        report_id = self.db.create_report(
            date=date,
            title=f"{self.config.report.title} - {date}",
        )

        # Prepare report items
        report_items = []
        for idx, (article, summary_text, word_count) in enumerate(summaries):
            # Save summary to database
            summary_id = self.db.add_summary(
                article_id=article["id"],
                text=summary_text,
                word_count=word_count,
                model=self.config.llm.model,
                style="standard",
                prompt_version="v1",
            )

            # Add to report
            self.db.add_report_item(
                report_id=report_id,
                order_index=idx,
                title=article["title"],
                source_name=article["source_name"],
                url=article["url"],
                summary_id=summary_id,
                words=word_count,
            )

            # Prepare item for template
            report_items.append(
                {
                    "title": article["title"],
                    "source": article["source_name"],
                    "url": article["url"],
                    "published_at": self._format_date(article.get("published_at")),
                    "author": article.get("author"),
                    "summary": summary_text,
                    "word_count": word_count,
                }
            )

        # Generate HTML
        html_content = self._render_html(date, report_items, cost_info)

        # Save outputs
        output_dir = Path(self.config.report_output.output_dir)
        year_month_dir = output_dir / date[:4] / date[5:7]
        year_month_dir.mkdir(parents=True, exist_ok=True)

        html_path = None
        pdf_path = None

        if output_format in ("html", "both"):
            html_path = year_month_dir / f"report-{date}.html"
            with open(html_path, "w", encoding="utf-8") as f:
                f.write(html_content)
            html_path = str(html_path)

        if output_format in ("pdf", "both"):
            pdf_path = year_month_dir / f"report-{date}.pdf"
            self._generate_pdf(html_content, str(pdf_path))
            pdf_path = str(pdf_path)

            # Update report status
            self.db.update_report_status(report_id, "published", pdf_path)

        return html_path, pdf_path

    def _render_html(self, date: str, items: list[dict], cost_info: Optional[dict] = None) -> str:
        """Render HTML report using Jinja2 template.

        Args:
            date: Report date
            items: List of report item dictionaries
            cost_info: Optional cost information dictionary

        Returns:
            Rendered HTML string
        """
        template_name = Path(self.config.report_output.template_path).name

        try:
            template = self.jinja_env.get_template(template_name)
        except Exception:
            # Use inline template if file not found
            template = self.jinja_env.from_string(self._get_default_template())

        context = {
            "title": f"{self.config.report.title} - {date}",
            "author": self.config.report.author,
            "date": date,
            "formatted_date": self._format_date(date),
            "items": items,
            "item_count": len(items),
            "total_words": sum(item["word_count"] for item in items),
            "include_toc": self.config.report.include_table_of_contents,
            "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "cost_info": cost_info or {},
        }

        return template.render(**context)

    def _generate_pdf(self, html_content: str, output_path: str):
        """Generate PDF from HTML content.

        Args:
            html_content: HTML string
            output_path: Output PDF path
        """
        try:
            # Lazy import WeasyPrint (requires system libraries)
            from weasyprint import HTML
            HTML(string=html_content).write_pdf(output_path)
        except ImportError:
            raise RuntimeError(
                "WeasyPrint is not properly installed. "
                "Please install system dependencies:\n"
                "  macOS: brew install cairo pango gdk-pixbuf libffi\n"
                "  Ubuntu: sudo apt-get install libpango-1.0-0 libharfbuzz0b libffi-dev\n"
                "See: https://doc.courtbouillon.org/weasyprint/stable/first_steps.html#installation"
            )
        except Exception as e:
            raise RuntimeError(f"PDF generation failed: {e}")

    def _format_date(self, date_str: Optional[str]) -> str:
        """Format ISO date string to human-readable format.

        Args:
            date_str: ISO format date string

        Returns:
            Formatted date string
        """
        if not date_str:
            return "Unknown date"

        try:
            dt = datetime.fromisoformat(date_str.replace("Z", "+00:00"))
            return dt.strftime("%B %d, %Y at %I:%M %p")
        except (ValueError, AttributeError):
            return date_str

    def _get_default_template(self) -> str:
        """Get default HTML template if file not found.

        Returns:
            Default template string
        """
        return """<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{{ title }}</title>
    <style>
        @page {
            margin: 1in;
            @top-center {
                content: "{{ title }}";
                font-size: 10pt;
                color: #666;
            }
            @bottom-center {
                content: counter(page);
                font-size: 10pt;
                color: #666;
            }
        }

        body {
            font-family: 'Georgia', 'Times New Roman', serif;
            line-height: 1.6;
            color: #333;
            max-width: 800px;
            margin: 0 auto;
        }

        h1 {
            color: #1a1a1a;
            font-size: 28pt;
            margin-bottom: 0.5em;
            border-bottom: 3px solid #333;
            padding-bottom: 0.3em;
        }

        .report-meta {
            color: #666;
            font-size: 11pt;
            margin-bottom: 2em;
            font-style: italic;
        }

        .toc {
            background: #f5f5f5;
            padding: 1.5em;
            margin: 2em 0;
            border-left: 4px solid #333;
        }

        .toc h2 {
            margin-top: 0;
            font-size: 16pt;
        }

        .toc ol {
            margin: 0;
            padding-left: 1.5em;
        }

        .toc li {
            margin: 0.5em 0;
        }

        .article {
            margin: 2em 0;
            page-break-inside: avoid;
        }

        .article-header {
            margin-bottom: 1em;
        }

        .article-title {
            font-size: 18pt;
            font-weight: bold;
            color: #1a1a1a;
            margin: 0 0 0.3em 0;
        }

        .article-meta {
            font-size: 10pt;
            color: #666;
            font-style: italic;
        }

        .article-meta a {
            color: #0066cc;
            text-decoration: none;
        }

        .article-meta a:hover {
            text-decoration: underline;
        }

        .article-summary {
            font-size: 12pt;
            text-align: justify;
            margin: 1em 0;
        }

        .divider {
            border: 0;
            height: 1px;
            background: #ccc;
            margin: 2em 0;
        }

        .footer {
            margin-top: 3em;
            padding-top: 1em;
            border-top: 1px solid #ccc;
            font-size: 9pt;
            color: #666;
            text-align: center;
        }
    </style>
</head>
<body>
    <h1>{{ title }}</h1>

    <div class="report-meta">
        <p>By {{ author }} | {{ formatted_date }}</p>
        <p>{{ item_count }} articles | {{ total_words }} words</p>
        {% if cost_info and cost_info.total_cost_usd > 0 %}
        <p><strong>💰 LLM Cost:</strong> ${{ "%.4f"|format(cost_info.total_cost_usd) }}
           ({{ cost_info.provider }} {{ cost_info.model }} |
           {{ "{:,}".format(cost_info.input_tokens) }} input + {{ "{:,}".format(cost_info.output_tokens) }} output tokens)</p>
        {% elif cost_info and cost_info.total_cost_usd == 0 %}
        <p><strong>💰 LLM Cost:</strong> $0.00 ({{ cost_info.provider }} - local/free)</p>
        {% endif %}
    </div>

    {% if include_toc and items|length > 3 %}
    <div class="toc">
        <h2>Table of Contents</h2>
        <ol>
            {% for item in items %}
            <li>{{ item.title }} <em>({{ item.source }})</em></li>
            {% endfor %}
        </ol>
    </div>
    {% endif %}

    {% for item in items %}
    <div class="article">
        <div class="article-header">
            <h2 class="article-title">{{ item.title }}</h2>
            <div class="article-meta">
                <strong>Source:</strong> {{ item.source }}
                {% if item.author %}| <strong>Author:</strong> {{ item.author }}{% endif %}
                | <strong>Published:</strong> {{ item.published_at }}
                | <a href="{{ item.url }}" target="_blank">Read original</a>
            </div>
        </div>

        <div class="article-summary">
            {{ item.summary | replace('\n\n', '</p><p>') | replace('\n', '<br>') | safe }}
        </div>
    </div>

    {% if not loop.last %}
    <hr class="divider">
    {% endif %}
    {% endfor %}

    <div class="footer">
        <p>Generated on {{ generated_at }} | For personal use only</p>
        <p>All content attributed to original sources with links provided</p>
    </div>
</body>
</html>"""

    def generate_preview(self, date: str, articles: list[dict], summaries: list, cost_info: Optional[dict] = None) -> str:
        """Generate an HTML preview without saving to database.

        Args:
            date: Report date
            articles: List of articles
            summaries: List of summaries
            cost_info: Optional cost information dictionary

        Returns:
            Path to preview HTML file
        """
        # Prepare report items (same as generate_report but without DB saves)
        report_items = []
        for article, summary_text, word_count in summaries:
            report_items.append(
                {
                    "title": article["title"],
                    "source": article["source_name"],
                    "url": article["url"],
                    "published_at": self._format_date(article.get("published_at")),
                    "author": article.get("author"),
                    "summary": summary_text,
                    "word_count": word_count,
                }
            )

        # Generate HTML
        html_content = self._render_html(date, report_items, cost_info)

        # Save to preview directory
        preview_dir = Path("build/preview")
        preview_dir.mkdir(parents=True, exist_ok=True)

        preview_path = preview_dir / f"preview-{date}.html"
        with open(preview_path, "w", encoding="utf-8") as f:
            f.write(html_content)

        return str(preview_path)
