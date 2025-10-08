"""Article ranking and selection."""

import math
from datetime import datetime, timezone
from typing import Optional


class ArticleRanker:
    """Ranks and selects articles for summarization."""

    def __init__(
        self,
        topic_weights: Optional[dict[str, float]] = None,
        recency_half_life_hours: int = 36,
        diversity_penalty: float = 0.2,
    ):
        """Initialize article ranker.

        Args:
            topic_weights: Dictionary mapping topic tags to importance weights
            recency_half_life_hours: Hours for recency score to decay by 50%
            diversity_penalty: Penalty for selecting multiple articles from same cluster
        """
        self.topic_weights = topic_weights or {}
        self.recency_half_life_hours = recency_half_life_hours
        self.diversity_penalty = diversity_penalty

    def rank_articles(self, articles: list[dict], clusters: Optional[dict] = None) -> list[dict]:
        """Rank articles by relevance score.

        Args:
            articles: List of article dictionaries
            clusters: Optional clustering information

        Returns:
            Articles sorted by rank (highest first)
        """
        now = datetime.now(timezone.utc)

        # Calculate scores for each article
        for article in articles:
            score = self._calculate_article_score(article, now)
            article["_rank_score"] = score

        # Sort by score (descending) and then by publish date (newest first)
        ranked = sorted(
            articles,
            key=lambda x: (x.get("_rank_score", 0), x.get("published_at", "")),
            reverse=True,
        )

        return ranked

    def _calculate_article_score(self, article: dict, now: datetime) -> float:
        """Calculate relevance score for an article.

        Args:
            article: Article dictionary
            now: Current datetime

        Returns:
            Relevance score (higher is better)
        """
        # Base score from source priority
        priority = article.get("source_priority", 0.5)

        # Topic weight factor
        topic_factor = self._calculate_topic_factor(article.get("topic_tags", []))

        # Recency decay
        recency_factor = self._calculate_recency_factor(article.get("published_at"), now)

        # Combine factors
        score = priority * topic_factor * recency_factor

        return score

    def _calculate_topic_factor(self, topic_tags: list[str]) -> float:
        """Calculate topic relevance factor.

        Args:
            topic_tags: List of topic tags for the article

        Returns:
            Topic factor (>= 1.0)
        """
        if not topic_tags or not self.topic_weights:
            return 1.0

        # Use maximum weight if multiple tags match
        max_weight = max(
            (self.topic_weights.get(tag, 1.0) for tag in topic_tags),
            default=1.0,
        )

        return max_weight

    def _calculate_recency_factor(
        self, published_at: Optional[str], now: datetime
    ) -> float:
        """Calculate recency decay factor.

        Args:
            published_at: ISO format publish timestamp
            now: Current datetime

        Returns:
            Recency factor (0.0-1.0)
        """
        if not published_at:
            # Unknown publish date - use moderate score
            return 0.5

        try:
            pub_date = datetime.fromisoformat(published_at.replace("Z", "+00:00"))

            # Calculate age in hours
            age_hours = (now - pub_date).total_seconds() / 3600

            # Exponential decay with half-life
            decay = math.exp(-math.log(2) * age_hours / self.recency_half_life_hours)

            return max(0.0, min(1.0, decay))

        except (ValueError, AttributeError):
            return 0.5

    def select_articles(
        self,
        articles: list[dict],
        limit: int,
        clusters: Optional[dict] = None,
    ) -> list[dict]:
        """Select top articles for summarization.

        Args:
            articles: List of article dictionaries
            limit: Maximum number of articles to select
            clusters: Optional clustering information for diversity

        Returns:
            Selected articles (sorted by publish date, newest first)
        """
        # Rank articles
        ranked = self.rank_articles(articles, clusters)

        # Apply diversity if clusters provided
        if clusters and self.diversity_penalty > 0:
            selected = self._diverse_selection(ranked, limit, clusters)
        else:
            # Simple top-k selection
            selected = ranked[:limit]

        # Sort selected articles by publish date (newest first)
        selected_sorted = sorted(
            selected,
            key=lambda x: x.get("published_at", ""),
            reverse=True,
        )

        return selected_sorted

    def _diverse_selection(
        self, ranked_articles: list[dict], limit: int, clusters: dict
    ) -> list[dict]:
        """Select articles with diversity across clusters.

        Args:
            ranked_articles: Articles already ranked by score
            limit: Number of articles to select
            clusters: Clustering information

        Returns:
            Diversified selection of articles
        """
        # Build reverse mapping: article index -> cluster id
        article_to_cluster = {}
        for cluster_id, article_indices in clusters.get("clusters", {}).items():
            for idx in article_indices:
                article_to_cluster[idx] = cluster_id

        selected = []
        cluster_counts = {}

        for article in ranked_articles:
            if len(selected) >= limit:
                break

            # Find cluster for this article
            article_idx = ranked_articles.index(article)
            cluster_id = article_to_cluster.get(article_idx, article_idx)

            # Apply diversity penalty for repeat clusters
            penalty = 1.0
            if cluster_id in cluster_counts:
                penalty = 1.0 - (self.diversity_penalty * cluster_counts[cluster_id])

            # Adjust score with penalty
            adjusted_score = article.get("_rank_score", 0) * penalty

            # Select if above threshold or forced by being top-ranked
            if adjusted_score > 0.1 or len(selected) < limit // 2:
                selected.append(article)
                cluster_counts[cluster_id] = cluster_counts.get(cluster_id, 0) + 1

        return selected

    def select_by_date_with_priority(
        self, articles: list[dict], limit: int
    ) -> list[dict]:
        """Select articles primarily by publish date with priority tie-breaking.

        This is the MVP selection strategy as specified in the requirements.

        Args:
            articles: List of article dictionaries
            limit: Number of articles to select

        Returns:
            Selected articles (sorted by publish date, newest first)
        """
        # Sort by publish date (newest first), then by priority
        sorted_articles = sorted(
            articles,
            key=lambda x: (
                x.get("published_at", ""),
                x.get("source_priority", 0.5),
            ),
            reverse=True,
        )

        # Take top N
        return sorted_articles[:limit]
