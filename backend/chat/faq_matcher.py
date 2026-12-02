"""FAQ Matcher backed by Hybrid RAG Engine for backward compatibility & fast retrieval."""

from typing import Optional, Tuple

from .rag_engine import RAGEngine


class FAQMatcher:
    """FAQ matching powered by Hybrid RAG Engine (Fuzzy + BM25 + TF-IDF Vector Cosine)."""

    def __init__(self, faq_path: str = "data/faq.json"):
        self.faq_path = faq_path
        self.rag = RAGEngine(faq_path=faq_path)
        self.faq_data = [d for d in self.rag.documents if d.get("source_type") == "faq"]

    def match(self, query: str, threshold: int = 60) -> Optional[Tuple[dict, int]]:
        """
        Match query against FAQ entries.
        Returns (faq_entry, score) or None if below threshold.
        """
        hits = self.rag.retrieve(query, top_k=3, threshold=threshold)
        faq_hits = [h for h in hits if h.get("source_type") == "faq"]
        if not faq_hits:
            return None
        top = faq_hits[0]
        return (top, int(top["score"]))

    def match_embedding(self, query: str, threshold: float = 0.28) -> Optional[Tuple[dict, float]]:
        """Vector cosine embedding match using dual-indexed Vietnamese n-grams."""
        return self.rag.retrieve_dense_embedding(query, threshold=threshold)
