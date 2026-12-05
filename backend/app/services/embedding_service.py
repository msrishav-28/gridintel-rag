"""
embedding_service.py - BGE-M3 dense embeddings.

Lazy-loads on first use. Thread-safe singleton.
"""

# CODEX-FIX: add BGE-M3 embedding service with async wrappers for ingestion and querying.

import asyncio
import logging
import threading

logger = logging.getLogger(__name__)


class EmbeddingService:
    _instance = None
    _lock = threading.Lock()

    def __init__(self):
        self._model = None
        self._model_lock = threading.Lock()

    @property
    def is_loaded(self) -> bool:
        return self._model is not None

    def _load_model(self):
        with self._model_lock:
            if self._model is not None:
                return
            logger.info("Loading BGE-M3 embedding model")
            import time
            from transformers import AutoModel, AutoTokenizer
            from app.core.config import get_settings

            started = time.time()
            settings = get_settings()
            device = settings.EMBEDDING_DEVICE
            name = settings.EMBEDDING_MODEL
            revision = "5617a9f61b028005a4858fdac845db406aefb181" if name == "BAAI/bge-m3" else None
            self._tokenizer = AutoTokenizer.from_pretrained(name, revision=revision)
            self._model = AutoModel.from_pretrained(name, revision=revision).to(device).eval()
            logger.info(
                "BGE-M3 embedding model loaded in %.1fs on %s",
                time.time() - started,
                device,
            )

    def _ensure_loaded(self):
        if self._model is None:
            self._load_model()

    def encode_dense(self, texts: list[str]) -> list[list[float]]:
        self._ensure_loaded()
        all_vectors: list[list[float]] = []
        batch_size = 32
        for i in range(0, len(texts), batch_size):
            batch = texts[i : i + batch_size]
            import torch

            inputs = self._tokenizer(batch, padding=True, truncation=True, max_length=512,
                                     return_tensors="pt").to(self._model.device)
            with torch.inference_mode():
                cls = self._model(**inputs).last_hidden_state[:, 0]
                all_vectors.extend(torch.nn.functional.normalize(cls, dim=1).cpu().tolist())
        return all_vectors

    def encode_query(self, query: str) -> list[float]:
        return self.encode_dense([query])[0]

    async def async_encode_dense(self, texts: list[str]) -> list[list[float]]:
        return await asyncio.to_thread(self.encode_dense, texts)

    async def async_encode_query(self, query: str):
        return await asyncio.to_thread(self.encode_query, query)


_embedding_service: EmbeddingService | None = None


def get_embedding_service() -> EmbeddingService:
    global _embedding_service
    if _embedding_service is None:
        _embedding_service = EmbeddingService()
    return _embedding_service
