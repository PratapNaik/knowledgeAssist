"""Content ingestion from RSS feeds and websites."""

import hashlib
import time
from datetime import datetime
from pathlib import Path
from typing import Optional
from urllib.parse import urljoin, urlparse

import feedparser
import httpx
import trafilatura
from bs4 import BeautifulSoup

from .store import Database


class ContentIngester:
    """Handles fetching and parsing content from various sources."""

    def __init__(self, db: Database, cache_dir: str = "data/cache"):
        """Initialize content ingester.

        Args:
            db: Database instance
            cache_dir: Directory for caching raw HTML
        """
        self.db = db
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)

    def ingest_source(self, source: dict, since: Optional[str] = None) -> list[int]:
        """Ingest content from a single source.

        Args:
            source: Source dictionary from database
            since: Only fetch articles published after this timestamp

        Returns:
            List of new article IDs
        """
        source_type = source["type"]

        if source_type == "rss":
            return self._ingest_rss(source, since)
        elif source_type == "site":
            return self._ingest_site(source)
        else:
            raise ValueError(f"Unsupported source type: {source_type}")

    def _ingest_rss(self, source: dict, since: Optional[str] = None) -> list[int]:
        """Ingest content from RSS feed.

        Args:
            source: Source dictionary
            since: Only process entries published after this timestamp

        Returns:
            List of new article IDs
        """
        article_ids = []

        try:
            # Fetch feed with retries
            feed = self._fetch_feed(source["url"])

            if feed.bozo and not feed.entries:
                print(f"Warning: Failed to parse feed {source['name']}: {feed.bozo_exception}")
                return article_ids

            # Process each entry
            for entry in feed.entries:
                # Extract publish date
                published_at = self._extract_publish_date(entry)

                # Skip if before cutoff
                if since and published_at and published_at <= since:
                    continue

                # Extract article data
                url = entry.get("link", "")
                if not url:
                    continue

                canonical_url = self._canonicalize_url(url)

                # Skip if already exists
                if self.db.article_exists(canonical_url):
                    continue

                # Extract content
                title = entry.get("title", "Untitled")
                author = entry.get("author")

                # Get full text content
                content = entry.get("content", [{}])[0].get("value") if "content" in entry else entry.get("summary", "")

                # Try to fetch full article if content is short
                if len(content) < 500:
                    full_content = self._fetch_article_content(url)
                    if full_content:
                        content = full_content

                # Extract clean text
                text = self._extract_text(content, url)
                if not text or len(text) < 100:
                    continue  # Skip articles with insufficient content

                # Generate content hash
                content_hash = hashlib.sha256(text.encode()).hexdigest()

                # Cache raw content
                raw_html_path = self._cache_raw_content(canonical_url, content)

                # Detect language
                language = self._detect_language(text)

                # Add to database
                article_id = self.db.add_article(
                    source_id=source["id"],
                    url=url,
                    canonical_url=canonical_url,
                    title=title,
                    text=text,
                    content_hash=content_hash,
                    author=author,
                    published_at=published_at,
                    language=language,
                    raw_html_path=str(raw_html_path) if raw_html_path else None,
                )

                if article_id:
                    article_ids.append(article_id)

            # Update source last checked timestamp
            self.db.update_source_last_checked(source["id"])

        except Exception as e:
            print(f"Error ingesting RSS source {source['name']}: {e}")

        return article_ids

    def _ingest_site(self, source: dict) -> list[int]:
        """Ingest content from a website.

        Args:
            source: Source dictionary

        Returns:
            List of new article IDs
        """
        article_ids = []

        try:
            url = source["url"]
            canonical_url = self._canonicalize_url(url)

            # Skip if already exists
            if self.db.article_exists(canonical_url):
                return article_ids

            # Fetch and extract content
            content = self._fetch_article_content(url)
            if not content:
                return article_ids

            text = self._extract_text(content, url)
            if not text or len(text) < 100:
                return article_ids

            # Extract metadata
            metadata = self._extract_metadata(content, url)

            content_hash = hashlib.sha256(text.encode()).hexdigest()
            raw_html_path = self._cache_raw_content(canonical_url, content)
            language = self._detect_language(text)

            article_id = self.db.add_article(
                source_id=source["id"],
                url=url,
                canonical_url=canonical_url,
                title=metadata.get("title", "Untitled"),
                text=text,
                content_hash=content_hash,
                author=metadata.get("author"),
                published_at=metadata.get("published_at"),
                language=language,
                raw_html_path=str(raw_html_path) if raw_html_path else None,
            )

            if article_id:
                article_ids.append(article_id)

            self.db.update_source_last_checked(source["id"])

        except Exception as e:
            print(f"Error ingesting site source {source['name']}: {e}")

        return article_ids

    def _fetch_feed(self, url: str) -> feedparser.FeedParserDict:
        """Fetch RSS/Atom feed with retries.

        Args:
            url: Feed URL

        Returns:
            Parsed feed object
        """
        headers = {
            "User-Agent": "KnowledgeAssist/1.0 (Feed Reader; +https://github.com/knowledgeassist)",
            "Accept": "application/rss+xml, application/xml, text/xml, */*",
        }

        for attempt in range(3):
            try:
                with httpx.Client(timeout=30.0, follow_redirects=True) as client:
                    response = client.get(url, headers=headers)
                    response.raise_for_status()
                    return feedparser.parse(response.content)
            except Exception as e:
                if attempt == 2:
                    raise
                time.sleep(2 ** attempt)

    def _fetch_article_content(self, url: str) -> Optional[str]:
        """Fetch full article HTML.

        Args:
            url: Article URL

        Returns:
            HTML content or None
        """
        headers = {
            "User-Agent": "Mozilla/5.0 (compatible; KnowledgeAssist/1.0; +https://github.com/knowledgeassist)",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        }

        try:
            with httpx.Client(timeout=30.0, follow_redirects=True) as client:
                response = client.get(url, headers=headers)
                response.raise_for_status()
                return response.text
        except Exception as e:
            print(f"Error fetching {url}: {e}")
            return None

    def _extract_text(self, html: str, url: str) -> str:
        """Extract clean text from HTML.

        Args:
            html: HTML content
            url: Source URL (for context)

        Returns:
            Cleaned text content
        """
        # Use trafilatura for main content extraction
        text = trafilatura.extract(
            html,
            include_comments=False,
            include_tables=False,
            no_fallback=False,
        )

        if not text:
            # Fallback to BeautifulSoup
            soup = BeautifulSoup(html, "html.parser")
            # Remove script and style elements
            for script in soup(["script", "style", "nav", "header", "footer"]):
                script.decompose()
            text = soup.get_text(separator="\n", strip=True)

        return text.strip() if text else ""

    def _extract_metadata(self, html: str, url: str) -> dict:
        """Extract metadata from HTML.

        Args:
            html: HTML content
            url: Source URL

        Returns:
            Dictionary with metadata
        """
        metadata = {}
        soup = BeautifulSoup(html, "html.parser")

        # Try to extract title
        title_tag = soup.find("title")
        if title_tag:
            metadata["title"] = title_tag.get_text().strip()

        # Try meta tags
        meta_author = soup.find("meta", attrs={"name": "author"})
        if meta_author:
            metadata["author"] = meta_author.get("content")

        # Try to extract publish date from meta tags
        date_selectors = [
            {"property": "article:published_time"},
            {"name": "publish_date"},
            {"name": "date"},
        ]

        for selector in date_selectors:
            meta_date = soup.find("meta", attrs=selector)
            if meta_date:
                date_str = meta_date.get("content")
                if date_str:
                    metadata["published_at"] = date_str
                    break

        return metadata

    def _extract_publish_date(self, entry: dict) -> Optional[str]:
        """Extract and normalize publish date from feed entry.

        Args:
            entry: Feed entry dictionary

        Returns:
            ISO format timestamp or None
        """
        # Try various date fields
        for field in ["published_parsed", "updated_parsed", "created_parsed"]:
            if field in entry and entry[field]:
                try:
                    dt = datetime(*entry[field][:6])
                    return dt.isoformat()
                except Exception:
                    pass

        return None

    def _canonicalize_url(self, url: str) -> str:
        """Normalize URL to canonical form.

        Args:
            url: Raw URL

        Returns:
            Canonical URL
        """
        parsed = urlparse(url)

        # Remove tracking parameters
        tracking_params = {"utm_source", "utm_medium", "utm_campaign", "utm_content", "utm_term"}

        # Reconstruct without tracking params
        # For simplicity, just return the URL without fragment
        return url.split("#")[0].split("?")[0] if "?" in url else url.split("#")[0]

    def _cache_raw_content(self, url: str, content: str) -> Optional[Path]:
        """Cache raw HTML content.

        Args:
            url: Article URL
            content: HTML content

        Returns:
            Path to cached file or None
        """
        try:
            # Create filename from URL hash
            url_hash = hashlib.md5(url.encode()).hexdigest()
            cache_path = self.cache_dir / f"{url_hash}.html"

            with open(cache_path, "w", encoding="utf-8") as f:
                f.write(content)

            return cache_path
        except Exception as e:
            print(f"Error caching content: {e}")
            return None

    def _detect_language(self, text: str) -> str:
        """Detect text language.

        Args:
            text: Text content

        Returns:
            ISO 639-1 language code (defaults to 'en')
        """
        # Simple heuristic - could be enhanced with langdetect library
        # For MVP, assume English
        return "en"

    def ingest_all_sources(self, since: Optional[str] = None) -> dict:
        """Ingest content from all enabled sources.

        Args:
            since: Only fetch articles published after this timestamp

        Returns:
            Dictionary with ingestion statistics
        """
        sources = self.db.get_sources(enabled_only=True)

        stats = {
            "sources_processed": 0,
            "articles_added": 0,
            "errors": [],
        }

        for source in sources:
            try:
                article_ids = self.ingest_source(source, since)
                stats["sources_processed"] += 1
                stats["articles_added"] += len(article_ids)
            except Exception as e:
                stats["errors"].append({"source": source["name"], "error": str(e)})

        return stats
