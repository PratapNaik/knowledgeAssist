"""Deduplication and clustering logic."""

from typing import Optional

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from .store import Database


class Deduplicator:
    """Handles article deduplication and clustering."""

    def __init__(self, db: Database, similarity_threshold: float = 0.78):
        """Initialize deduplicator.

        Args:
            db: Database instance
            similarity_threshold: Threshold for near-duplicate detection (0-1)
        """
        self.db = db
        self.similarity_threshold = similarity_threshold

    def deduplicate_exact(self, articles: list[dict]) -> list[dict]:
        """Remove exact duplicates by canonical URL and content hash.

        Args:
            articles: List of article dictionaries

        Returns:
            Deduplicated list of articles
        """
        seen_urls = set()
        seen_hashes = set()
        unique_articles = []

        for article in articles:
            url = article["canonical_url"]
            content_hash = article["content_hash"]

            if url not in seen_urls and content_hash not in seen_hashes:
                seen_urls.add(url)
                seen_hashes.add(content_hash)
                unique_articles.append(article)

        return unique_articles

    def find_near_duplicates(
        self, articles: list[dict]
    ) -> tuple[list[dict], list[tuple[int, int, float]]]:
        """Find near-duplicate articles using text similarity.

        Args:
            articles: List of article dictionaries

        Returns:
            Tuple of (unique articles, list of (idx1, idx2, similarity) tuples)
        """
        if len(articles) < 2:
            return articles, []

        # Extract text content
        texts = [article["text"][:5000] for article in articles]  # Limit to first 5000 chars

        # Create TF-IDF vectors
        vectorizer = TfidfVectorizer(
            max_features=500,
            min_df=1,
            max_df=0.8,
            stop_words="english",
            ngram_range=(1, 2),
        )

        try:
            tfidf_matrix = vectorizer.fit_transform(texts)
        except ValueError:
            # Not enough documents or features
            return articles, []

        # Calculate pairwise cosine similarities
        similarities = cosine_similarity(tfidf_matrix)

        # Find near-duplicate pairs
        duplicates = []
        for i in range(len(articles)):
            for j in range(i + 1, len(articles)):
                sim = similarities[i, j]
                if sim >= self.similarity_threshold:
                    duplicates.append((i, j, sim))

        return articles, duplicates

    def cluster_articles(
        self, articles: list[dict], max_clusters: Optional[int] = None
    ) -> dict[int, list[int]]:
        """Cluster related articles together.

        Args:
            articles: List of article dictionaries
            max_clusters: Maximum number of clusters (optional)

        Returns:
            Dictionary mapping cluster_id to list of article indices
        """
        if len(articles) < 2:
            return {0: list(range(len(articles)))}

        # Find near-duplicates
        _, duplicates = self.find_near_duplicates(articles)

        if not duplicates:
            # No clusters found - each article is its own cluster
            return {i: [i] for i in range(len(articles))}

        # Build clusters using union-find approach
        clusters = {}
        article_to_cluster = {}

        cluster_id = 0
        for idx1, idx2, sim in duplicates:
            # Check if either article is already in a cluster
            cluster1 = article_to_cluster.get(idx1)
            cluster2 = article_to_cluster.get(idx2)

            if cluster1 is not None and cluster2 is not None:
                # Merge clusters if different
                if cluster1 != cluster2:
                    # Merge cluster2 into cluster1
                    for idx in clusters[cluster2]:
                        article_to_cluster[idx] = cluster1
                        clusters[cluster1].append(idx)
                    del clusters[cluster2]
            elif cluster1 is not None:
                # Add idx2 to cluster1
                article_to_cluster[idx2] = cluster1
                clusters[cluster1].append(idx2)
            elif cluster2 is not None:
                # Add idx1 to cluster2
                article_to_cluster[idx1] = cluster2
                clusters[cluster2].append(idx1)
            else:
                # Create new cluster
                article_to_cluster[idx1] = cluster_id
                article_to_cluster[idx2] = cluster_id
                clusters[cluster_id] = [idx1, idx2]
                cluster_id += 1

        # Add unclustered articles as singleton clusters
        for i in range(len(articles)):
            if i not in article_to_cluster:
                article_to_cluster[i] = cluster_id
                clusters[cluster_id] = [i]
                cluster_id += 1

        return clusters

    def deduplicate_and_cluster(self, articles: list[dict]) -> tuple[list[dict], dict]:
        """Perform both exact deduplication and clustering.

        Args:
            articles: List of article dictionaries

        Returns:
            Tuple of (deduplicated articles, clustering info)
        """
        # First, remove exact duplicates
        unique_articles = self.deduplicate_exact(articles)

        # Then cluster near-duplicates
        clusters = self.cluster_articles(unique_articles)

        clustering_info = {
            "original_count": len(articles),
            "unique_count": len(unique_articles),
            "cluster_count": len(clusters),
            "clusters": clusters,
        }

        return unique_articles, clustering_info

    def save_clusters_to_db(self, articles: list[dict], clusters: dict[int, list[int]]):
        """Save clustering information to database.

        Args:
            articles: List of article dictionaries
            clusters: Dictionary mapping cluster_id to article indices
        """
        with self.db.get_connection() as conn:
            for cluster_idx, article_indices in clusters.items():
                if len(article_indices) > 1:
                    # Only save clusters with multiple articles
                    # Create cluster
                    cursor = conn.execute(
                        "INSERT INTO clusters (label, score) VALUES (?, ?)",
                        (f"Cluster {cluster_idx}", 1.0),
                    )
                    db_cluster_id = cursor.lastrowid

                    # Link articles to cluster
                    for article_idx in article_indices:
                        article_id = articles[article_idx]["id"]
                        conn.execute(
                            """
                            INSERT INTO article_clusters (article_id, cluster_id, similarity)
                            VALUES (?, ?, ?)
                            """,
                            (article_id, db_cluster_id, 1.0),
                        )
