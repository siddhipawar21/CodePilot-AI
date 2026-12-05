import hashlib
from datetime import datetime, timezone
from typing import Any, Dict, List
from sqlalchemy.orm import Session

from app.ingestion.chunker import CodeChunkPayload, chunk_parsed_file
from app.ingestion.parser import parse_source_file, serialize_symbols
from app.ingestion.symbol_resolver import symbol_resolver
from app.models.chunk import CodeChunk
from app.models.file import RepositoryFile
from app.models.repository import IndexingJob, Repository
from app.rag.embeddings import embedding_service
from app.rag.lexical import search_index_cache
from app.rag.vector_store import vector_store


class RepositoryIndexer:
    """
    Executes code parsing, symbol extraction, code-aware chunking, embedding generation,
    Qdrant vector indexing, and SQLAlchemy persistence for a repository.
    """

    def index_loaded_repository(
        self,
        db: Session,
        repository: Repository,
        job: IndexingJob,
        loaded_data: Dict[str, Any],
    ) -> Repository:
        metadata = loaded_data["metadata"]
        raw_files = loaded_data["files"]

        logs: List[str] = list(job.logs or [])
        logs.append(f"Retrieved metadata for {metadata['full_name']} (branch: {metadata['default_branch']})")
        logs.append(f"Discovered and filtered {len(raw_files)} supported source files.")

        job.stage = "parsing_and_chunking"
        job.total_files = len(raw_files)
        job.progress_percent = 25
        job.logs = logs
        db.commit()

        # Clear previous files, chunks, and Qdrant vectors for clean re-index
        vector_store.delete_repository_chunks(repository.id)
        db.query(CodeChunk).filter(CodeChunk.repository_id == repository.id).delete()
        db.query(RepositoryFile).filter(RepositoryFile.repository_id == repository.id).delete()
        db.commit()

        all_chunk_payloads: List[CodeChunkPayload] = []
        chunk_to_file_model: List[tuple[CodeChunkPayload, RepositoryFile]] = []
        all_parsed_results: List[Any] = []

        for idx, file_item in enumerate(raw_files):
            f_path = file_item["file_path"]
            lang = file_item["language"]
            content = file_item["content"]
            c_hash = hashlib.sha256(content.encode("utf-8", errors="ignore")).hexdigest()

            parsed = parse_source_file(f_path, lang, content)
            all_parsed_results.append(parsed)
            file_model = RepositoryFile(
                repository_id=repository.id,
                file_path=f_path,
                language=lang,
                size_bytes=file_item["size_bytes"],
                line_count=parsed.line_count,
                content_hash=c_hash,
                content=content,
                is_important=file_item.get("is_important", False),
                module_role=file_item.get("module_role", "module"),
                symbols=serialize_symbols(parsed.symbols),
                imports=parsed.imports[:25],
            )
            db.add(file_model)
            db.flush()

            file_chunks = chunk_parsed_file(
                repository_id=repository.id,
                repository_url=metadata["url"],
                branch=metadata["default_branch"],
                commit_sha=metadata["latest_commit_sha"],
                file_path=f_path,
                language=lang,
                content=content,
                parsed=parsed,
            )
            for cp in file_chunks:
                all_chunk_payloads.append(cp)
                chunk_to_file_model.append((cp, file_model))

            job.processed_files = idx + 1

        logs.append(f"Extracted AST symbols and generated {len(all_chunk_payloads)} code-aware chunks.")
        job.stage = "embedding_and_qdrant_indexing"
        job.progress_percent = 65
        job.total_chunks = len(all_chunk_payloads)
        job.logs = logs
        db.commit()

        # Generate embeddings and upsert into Qdrant. The embedded text carries path, symbol, kind, and
        # line range so semantic search can match on structure as well as code.
        texts_to_embed = [
            f"File: {cp.file_path}\nSymbol: {cp.symbol_name} ({cp.symbol_type}, lines {cp.start_line}-{cp.end_line})\n"
            f"{cp.docstring}\n{cp.content}"
            for cp in all_chunk_payloads
        ]
        embeddings = embedding_service.embed_texts(texts_to_embed)
        upserted_count = vector_store.upsert_chunks(all_chunk_payloads, embeddings)

        for cp, file_model in chunk_to_file_model:
            db.add(
                CodeChunk(
                    chunk_uid=cp.chunk_uid,
                    repository_id=repository.id,
                    file_id=file_model.id,
                    repository_url=cp.repository_url,
                    branch=cp.branch,
                    commit_sha=cp.commit_sha,
                    file_path=cp.file_path,
                    language=cp.language,
                    symbol_name=cp.symbol_name,
                    symbol_type=cp.symbol_type,
                    start_line=cp.start_line,
                    end_line=cp.end_line,
                    content=cp.content,
                    docstring=cp.docstring,
                    content_hash=cp.content_hash,
                    metadata_json=cp.metadata,
                )
            )

        now = datetime.now(timezone.utc)
        repository.name = metadata.get("name", repository.name)
        repository.owner = metadata.get("owner", repository.owner)
        repository.full_name = metadata.get("full_name", repository.full_name)
        repository.description = metadata.get("description", "")
        repository.default_branch = metadata.get("default_branch", "main")
        repository.latest_commit_sha = metadata.get("latest_commit_sha", "")
        repository.primary_language = metadata.get("primary_language", "Unknown")
        repository.languages = metadata.get("languages", {})
        repository.frameworks = metadata.get("frameworks", [])
        repository.branches = metadata.get("branches", [])
        repository.size_kb = metadata.get("size_kb", 0)
        repository.file_count = len(raw_files)
        repository.chunk_count = len(all_chunk_payloads)
        repository.open_issues_count = metadata.get("open_issues_count", 0)
        repository.stars_count = metadata.get("stars_count", 0)
        repository.important_files = metadata.get("important_files", [])
        repository.folder_tree = metadata.get("folder_tree", [])
        repository.status = "ready"
        repository.error_message = None
        repository.last_indexed_at = now
        repository.last_synced_at = now

        # Cross-file symbol resolution and call-graph generation
        symbol_resolver.index_repository_files(all_parsed_results)
        call_graph = symbol_resolver.generate_repository_call_graph()
        arch_summary = dict(repository.architecture_summary or {})
        arch_summary["call_graph_stats"] = call_graph.get("stats", {})
        arch_summary["call_graph_edges"] = call_graph.get("edges", [])[:100]
        repository.architecture_summary = arch_summary

        logs.append(f"Indexed {upserted_count} vectors in Qdrant collection '{vector_store.collection_name}'.")
        logs.append("Repository intelligence index is ready.")
        job.stage = "completed"
        job.status = "completed"
        job.progress_percent = 100
        job.commit_sha = metadata.get("latest_commit_sha", "")
        job.logs = logs
        job.completed_at = now

        db.commit()
        db.refresh(repository)
        # Rebuild lexical (BM25 / vocabulary) index lazily on next query
        search_index_cache.invalidate(repository.id)
        return repository


repository_indexer = RepositoryIndexer()
