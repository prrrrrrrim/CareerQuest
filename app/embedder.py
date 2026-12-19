"""Vector engine: Sentence-Transformers when available, TF-IDF fallback otherwise.

Set CQ_EMBEDDER=tfidf to force the fallback (no model download),
or CQ_EMBEDDER=st to require sentence-transformers.
"""
import os
import re

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

PLACEHOLDER_RE = re.compile(r"\[[^\]]{1,60}\]")


def split_sentences(text: str):
    parts = re.split(r"(?<=[.!?])\s+|\n+", text)
    return [p.strip(" •-–\t") for p in parts if len(p.strip()) > 2]


class Embedder:
    def __init__(self):
        self.backend = "tfidf"
        self.model = None
        mode = os.environ.get("CQ_EMBEDDER", "auto").lower()
        if mode in ("auto", "st"):
            try:
                from sentence_transformers import SentenceTransformer

                name = os.environ.get("CQ_ST_MODEL", "sentence-transformers/all-MiniLM-L6-v2")
                self.model = SentenceTransformer(name)
                self.backend = "sentence-transformers"
            except Exception:
                self.model = None
                if mode == "st":
                    raise
        if self.backend == "sentence-transformers":
            self.unlock_thr, self.partial_thr = 0.50, 0.35
        else:
            self.unlock_thr, self.partial_thr = 0.30, 0.15

    def sim(self, a, b):
        """Cosine-similarity matrix between lists of texts a (rows) and b (cols)."""
        a = [PLACEHOLDER_RE.sub(" ", t) for t in a]
        b = [PLACEHOLDER_RE.sub(" ", t) for t in b]
        if not a or not b:
            return np.zeros((len(a), len(b)))
        if self.model is not None:
            ea = self.model.encode(a, normalize_embeddings=True)
            eb = self.model.encode(b, normalize_embeddings=True)
            return np.clip(ea @ eb.T, 0, 1)
        vec = TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True, stop_words="english")
        try:
            vec.fit(a + b)
            return cosine_similarity(vec.transform(a), vec.transform(b))
        except ValueError:
            return np.zeros((len(a), len(b)))

    def doc_similarity(self, doc_a: str, doc_b: str) -> float:
        """Whole-document cosine similarity (resume vs job description)."""
        doc_a = PLACEHOLDER_RE.sub(" ", doc_a)
        doc_b = PLACEHOLDER_RE.sub(" ", doc_b)
        if self.model is not None:
            return float(self.sim([doc_a], [doc_b])[0, 0])
        corpus = split_sentences(doc_a) + split_sentences(doc_b)
        if not corpus:
            return 0.0
        vec = TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True, stop_words="english")
        try:
            vec.fit(corpus)
            return float(cosine_similarity(vec.transform([doc_a]), vec.transform([doc_b]))[0, 0])
        except ValueError:
            return 0.0


_embedder = None


def get_embedder() -> Embedder:
    global _embedder
    if _embedder is None:
        _embedder = Embedder()
    return _embedder
