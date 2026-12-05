import hashlib
import math
import re
from typing import List

from app.core.config import settings
from app.core.logging import logger

TOKEN_SPLIT_RE = re.compile(r"[A-Za-z0-9_]+")
CAMEL_SPLIT_RE = re.compile(r"(?<!^)(?=[A-Z])")
EMBED_BATCH_SIZE = 64  # keeps each OpenAI embeddings request well inside input-count and token limits


def tokenize_code_text(text: str) -> List[str]:
    """Tokenize source code preserving both full identifiers and snake/camel sub-tokens."""
    raw_tokens = TOKEN_SPLIT_RE.findall(text)
    expanded: List[str] = []
    for tok in raw_tokens:
        lower = tok.lower()
        expanded.append(lower)
        if "_" in tok:
            for part in tok.split("_"):
                if len(part) > 1:
                    expanded.append(part.lower())
        else:
            camel_parts = CAMEL_SPLIT_RE.split(tok)
            if len(camel_parts) > 1:
                for part in camel_parts:
                    if len(part) > 1:
                        expanded.append(part.lower())
    return expanded


class EmbeddingService:
    """
    Generates dense vector embeddings for code chunks and natural language queries.
    Uses OpenAI Embeddings API when OPENAI_API_KEY is configured, with automatic fallback
    to a deterministic 256-dim code-semantic feature hashing encoder for offline/local runs.
    """

    def __init__(self, dimension: int = settings.EMBEDDING_DIMENSION):
        self.dimension = dimension

    def embed_texts(self, texts: List[str]) -> List[List[float]]:
        if not texts:
            return []

        settings.reload_env()
        if settings.has_openai_key:
            try:
                from app.services.ai_service import ai_service

                vectors: List[List[float]] = []
                for i in range(0, len(texts), EMBED_BATCH_SIZE):
                    vectors.extend(
                        ai_service.create_embeddings(texts=texts[i : i + EMBED_BATCH_SIZE], dimensions=self.dimension)
                    )
                return vectors
            except Exception as exc:
                logger.warning(f"OpenAI embedding call failed, falling back to local code encoder: {exc}")

        return [self._local_code_embedding(t) for t in texts]

    def embed_query(self, query: str) -> List[float]:
        res = self.embed_texts([query])
        return res[0] if res else [0.0] * self.dimension

    def _local_code_embedding(self, text: str) -> List[float]:
        vec = [0.0] * self.dimension
        tokens = tokenize_code_text(text)
        if not tokens:
            vec[0] = 1.0
            return vec

        # Unigrams + Bigrams signed feature hashing
        features = list(tokens)
        for i in range(len(tokens) - 1):
            features.append(f"{tokens[i]}::{tokens[i + 1]}")

        for feat in features:
            digest = hashlib.md5(feat.encode("utf-8")).digest()
            idx = int.from_bytes(digest[:4], "little") % self.dimension
            sign = 1.0 if (digest[4] & 1) == 0 else -1.0
            weight = 1.5 if "::" in feat else 1.0
            vec[idx] += sign * weight

        norm = math.sqrt(sum(v * v for v in vec))
        if norm > 0:
            vec = [round(v / norm, 6) for v in vec]
        else:
            vec[0] = 1.0
        return vec


embedding_service = EmbeddingService()
