from __future__ import annotations

import threading
from pathlib import Path

import lancedb
from openai import OpenAI

from app.config import Settings
from app.llm.knowledge import FAQ
from app.utils.logs import EventLog, mask

TOP_K = 5
TABLE = "faqs"
FOLDER = Path(__file__).resolve().parent / "vector_db"


class FAQSearch:
    def __init__(self, settings: Settings, log: EventLog, client=None, folder: Path = FOLDER):
        self.model = settings.embedding_model
        self.log = log
        self.client = client or OpenAI(api_key=settings.embedding_api_key or "missing",
                                       base_url=settings.embedding_base_url or None,
                                       timeout=settings.embedding_timeout, max_retries=0)
        self.folder = folder
        self._table = None
        self._lock = threading.Lock()

    def find(self, message: str, previous: str | None = None, conversation_id: str = "") -> list[str]:
        try:
            return self.search(message, previous)
        except Exception as exc:
            self.log.write("faq_search_failed", conversation_id=conversation_id, error=type(exc).__name__,
                           detail=str(exc)[:300])
            return list(FAQ)

    def search(self, message: str, previous: str | None = None) -> list[str]:
        table = self._open()
        questions = [mask(message)]
        if previous:
            questions.append(mask(f"{previous}\n{message}"))
        distances: dict[str, float] = {}
        for vector in self._embed(questions):
            for row in table.search(vector).distance_type("cosine").limit(TOP_K).to_list():
                distances[row["id"]] = min(row["_distance"], distances.get(row["id"], 2.0))
        return sorted(distances, key=distances.get)[:TOP_K]

    def _embed(self, texts: list[str]) -> list[list[float]]:
        vectors = [item.embedding for item in self.client.embeddings.create(model=self.model, input=texts).data]
        if len(vectors) != len(texts):
            raise ValueError(f"expected {len(texts)} vectors, got {len(vectors)}")
        return vectors

    def _open(self):
        with self._lock:
            if self._table is None:
                self._table = self._load() or self._build()
            return self._table

    def _load(self):
        if not self.folder.exists():
            return None
        try:
            table = lancedb.connect(self.folder).open_table(TABLE)
        except ValueError:
            return None
        saved = {row["id"]: (row["model"], row["text"]) for row in table.to_arrow().to_pylist()}
        return table if saved == {i: (self.model, text) for i, text in self._texts().items()} else None

    def _build(self):
        texts = self._texts()
        vectors = self._embed(list(texts.values()))
        rows = [{"id": i, "model": self.model, "text": text, "vector": vector}
                for (i, text), vector in zip(texts.items(), vectors)]
        return lancedb.connect(self.folder).create_table(TABLE, rows, mode="overwrite")

    @staticmethod
    def _texts() -> dict[str, str]:
        return {faq_id: f"{entry['question']}\n{entry['answer']}" for faq_id, entry in FAQ.items()}
