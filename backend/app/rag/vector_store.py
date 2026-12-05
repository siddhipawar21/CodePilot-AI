import uuid
from typing import Any, Dict, List, Optional

from qdrant_client import QdrantClient
from qdrant_client.http import models as qmodels

from app.core.config import settings
from app.core.logging import logger
from app.ingestion.chunker import CodeChunkPayload


class QdrantVectorStore:
    """
    Manages Qdrant vector storage for repository code chunks with strict repository_id
    isolation and metadata filtering.
    """

    def __init__(self):
        self.collection_name = settings.QDRANT_COLLECTION_NAME
        self.dimension = settings.EMBEDDING_DIMENSION
        self._client: Optional[QdrantClient] = None

    @property
    def client(self) -> QdrantClient:
        if self._client is None:
            try:
                if settings.QDRANT_URL:
                    self._client = QdrantClient(
                        url=settings.QDRANT_URL,
                        api_key=settings.QDRANT_API_KEY or None,
                        timeout=10,
                    )
                else:
                    self._client = QdrantClient(":memory:")
            except Exception as exc:
                logger.warning(f"Qdrant connection fallback to in-memory engine: {exc}")
                self._client = QdrantClient(":memory:")
            self._ensure_collection()
        return self._client

    def _ensure_collection(self) -> None:
        try:
            collections = self.client.get_collections().collections
            exists = any(c.name == self.collection_name for c in collections)
            if not exists:
                self.client.create_collection(
                    collection_name=self.collection_name,
                    vectors_config=qmodels.VectorParams(
                        size=self.dimension,
                        distance=qmodels.Distance.COSINE,
                    ),
                )
        except Exception as exc:
            logger.error(f"Error ensuring Qdrant collection: {exc}")

    def upsert_chunks(
        self,
        chunks: List[CodeChunkPayload],
        embeddings: List[List[float]],
    ) -> int:
        if not chunks or not embeddings:
            return 0

        points: List[qmodels.PointStruct] = []
        for chunk, vector in zip(chunks, embeddings):
            point_id = str(uuid.uuid5(uuid.NAMESPACE_DNS, chunk.chunk_uid))
            payload = {
                "chunk_uid": chunk.chunk_uid,
                "repository_id": chunk.repository_id,
                "repository_url": chunk.repository_url,
                "branch": chunk.branch,
                "commit_sha": chunk.commit_sha,
                "file_path": chunk.file_path,
                "language": chunk.language,
                "symbol_name": chunk.symbol_name,
                "symbol_type": chunk.symbol_type,
                "start_line": chunk.start_line,
                "end_line": chunk.end_line,
                "content": chunk.content,
                "docstring": chunk.docstring,
                "content_hash": chunk.content_hash,
            }
            points.append(qmodels.PointStruct(id=point_id, vector=vector, payload=payload))

        self.client.upsert(collection_name=self.collection_name, points=points)
        return len(points)

    def delete_repository_chunks(self, repository_id: int) -> None:
        try:
            self.client.delete(
                collection_name=self.collection_name,
                points_selector=qmodels.FilterSelector(
                    filter=qmodels.Filter(
                        must=[
                            qmodels.FieldCondition(
                                key="repository_id",
                                match=qmodels.MatchValue(value=repository_id),
                            )
                        ]
                    )
                ),
            )
        except Exception as exc:
            logger.warning(f"Failed deleting Qdrant points for repository {repository_id}: {exc}")

    def search(
        self,
        repository_id: int,
        query_vector: List[float],
        limit: int = 12,
        file_path_filter: Optional[str] = None,
        language_filter: Optional[str] = None,
        symbol_type_filter: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        must_conditions: List[Any] = [
            qmodels.FieldCondition(
                key="repository_id",
                match=qmodels.MatchValue(value=repository_id),
            )
        ]
        if file_path_filter:
            must_conditions.append(
                qmodels.FieldCondition(
                    key="file_path",
                    match=qmodels.MatchValue(value=file_path_filter),
                )
            )
        if language_filter:
            must_conditions.append(
                qmodels.FieldCondition(
                    key="language",
                    match=qmodels.MatchValue(value=language_filter),
                )
            )
        if symbol_type_filter:
            must_conditions.append(
                qmodels.FieldCondition(
                    key="symbol_type",
                    match=qmodels.MatchValue(value=symbol_type_filter),
                )
            )

        query_filter = qmodels.Filter(must=must_conditions)
        try:
            if hasattr(self.client, "query_points"):
                res = self.client.query_points(
                    collection_name=self.collection_name,
                    query=query_vector,
                    query_filter=query_filter,
                    limit=limit,
                    with_payload=True,
                )
                hits = res.points
            else:
                hits = self.client.search(
                    collection_name=self.collection_name,
                    query_vector=query_vector,
                    query_filter=query_filter,
                    limit=limit,
                    with_payload=True,
                )

            results = []
            for hit in hits:
                payload = dict(hit.payload or {})
                payload["vector_score"] = float(getattr(hit, "score", 0.0) or 0.0)
                results.append(payload)
            return results
        except Exception as exc:
            logger.warning(f"Qdrant search warning: {exc}")
            return []


vector_store = QdrantVectorStore()
