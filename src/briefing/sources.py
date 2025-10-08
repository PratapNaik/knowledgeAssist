"""Source management and testing."""

import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Optional

import yaml
import httpx

from .config import SourceConfig
from .store import Database


class SourceManager:
    """Manages content sources."""

    def __init__(self, db: Database, sources_file: str = "config/sources.yaml"):
        """Initialize source manager.

        Args:
            db: Database instance
            sources_file: Path to sources YAML file
        """
        self.db = db
        self.sources_file = Path(sources_file)

    def add_source(
        self,
        name: str,
        source_type: str,
        url: str,
        topic_tags: Optional[list[str]] = None,
        priority: float = 0.5,
        parser_hints: Optional[dict] = None,
    ) -> int:
        """Add a new source to the database.

        Args:
            name: Source name
            source_type: Type of source (rss, site, api)
            url: Source URL
            topic_tags: List of topic tags
            priority: Source priority (0.0-1.0)
            parser_hints: Optional parser configuration

        Returns:
            Source ID
        """
        source_id = self.db.add_source(
            name=name,
            source_type=source_type,
            url=url,
            topic_tags=topic_tags,
            priority=priority,
            parser_hints=parser_hints,
        )
        return source_id

    def list_sources(self, enabled_only: bool = False) -> list[dict]:
        """List all sources.

        Args:
            enabled_only: Only return enabled sources

        Returns:
            List of source dictionaries
        """
        return self.db.get_sources(enabled_only=enabled_only)

    def remove_source(self, source_id: int):
        """Remove (disable) a source.

        Args:
            source_id: ID of source to disable
        """
        self.db.disable_source(source_id)

    def test_source(self, url: str, source_type: str = "rss") -> dict:
        """Test fetching from a source.

        Args:
            url: Source URL to test
            source_type: Type of source

        Returns:
            Dictionary with test results
        """
        result = {
            "url": url,
            "type": source_type,
            "accessible": False,
            "status_code": None,
            "error": None,
            "items_found": 0,
        }

        headers = {
            "User-Agent": "KnowledgeAssist/1.0 (Feed Reader; +https://github.com/knowledgeassist)",
            "Accept": "application/rss+xml, application/xml, text/xml, text/html, */*",
        }

        try:
            with httpx.Client(timeout=10.0, follow_redirects=True) as client:
                response = client.get(url, headers=headers)
                result["status_code"] = response.status_code
                result["accessible"] = response.status_code == 200

                if response.status_code == 200:
                    if source_type == "rss":
                        # Quick parse to check if it's valid RSS/Atom
                        import feedparser

                        feed = feedparser.parse(response.text)
                        result["items_found"] = len(feed.entries)
                        if feed.bozo:
                            result["error"] = f"Feed parsing warning: {feed.bozo_exception}"
                    else:
                        # For site type, just check if we got HTML
                        result["items_found"] = 1 if "html" in response.headers.get("content-type", "").lower() else 0

        except Exception as e:
            result["error"] = str(e)

        return result

    def sync_from_yaml(self):
        """Load sources from YAML file and sync to database."""
        if not self.sources_file.exists():
            return

        with open(self.sources_file, "r") as f:
            sources_data = yaml.safe_load(f)

        if not sources_data or "sources" not in sources_data:
            return

        # Get existing sources from DB
        existing_sources = {s["url"]: s for s in self.db.get_sources(enabled_only=False)}

        for source_data in sources_data["sources"]:
            url = source_data["url"]
            if url not in existing_sources:
                # Add new source
                self.add_source(
                    name=source_data["name"],
                    source_type=source_data["type"],
                    url=url,
                    topic_tags=source_data.get("topic_tags", []),
                    priority=source_data.get("priority", 0.5),
                    parser_hints=source_data.get("parser_hints"),
                )

    def sync_to_yaml(self):
        """Export database sources to YAML file."""
        sources = self.db.get_sources(enabled_only=False)

        sources_data = {
            "sources": [
                {
                    "name": s["name"],
                    "type": s["type"],
                    "url": s["url"],
                    "topic_tags": s["topic_tags"],
                    "priority": s["priority"],
                    "parser_hints": s["parser_hints"] if s["parser_hints"] else None,
                }
                for s in sources
            ]
        }

        self.sources_file.parent.mkdir(parents=True, exist_ok=True)
        with open(self.sources_file, "w") as f:
            yaml.dump(sources_data, f, default_flow_style=False, sort_keys=False)

    def import_opml(self, opml_path: str) -> int:
        """Import sources from OPML file.

        Args:
            opml_path: Path to OPML file

        Returns:
            Number of sources imported
        """
        tree = ET.parse(opml_path)
        root = tree.getroot()

        count = 0
        for outline in root.findall(".//outline[@type='rss']"):
            title = outline.get("title") or outline.get("text")
            url = outline.get("xmlUrl")

            if title and url:
                try:
                    self.add_source(
                        name=title,
                        source_type="rss",
                        url=url,
                        priority=0.5,
                    )
                    count += 1
                except Exception:
                    # Skip duplicates or invalid entries
                    pass

        return count

    def export_opml(self, opml_path: str):
        """Export RSS sources to OPML file.

        Args:
            opml_path: Path to save OPML file
        """
        sources = [s for s in self.db.get_sources(enabled_only=True) if s["type"] == "rss"]

        opml = ET.Element("opml", version="2.0")
        head = ET.SubElement(opml, "head")
        ET.SubElement(head, "title").text = "KnowledgeAssist Sources"

        body = ET.SubElement(opml, "body")

        for source in sources:
            ET.SubElement(
                body,
                "outline",
                type="rss",
                text=source["name"],
                title=source["name"],
                xmlUrl=source["url"],
            )

        tree = ET.ElementTree(opml)
        ET.indent(tree, space="  ")
        tree.write(opml_path, encoding="utf-8", xml_declaration=True)
