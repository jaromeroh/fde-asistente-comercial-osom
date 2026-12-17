"""Embeddings por lote y caché local para repetir el experimento académico."""
import hashlib
import json
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

MODEL = "text-embedding-3-small"
DIM = 512


class Embedder:
    def __init__(self, cache: Path):
        self.cache = cache
        self.cache.mkdir(parents=True, exist_ok=True)

    def __call__(self, texts: list[str]) -> list[list[float]]:
        keys = [hashlib.sha256(f"{MODEL}:{DIM}:{t}".encode()).hexdigest() for t in texts]
        paths = [self.cache / (key + ".json") for key in keys]
        missing = {p: t for p, t in zip(paths, texts) if not p.exists()}
        if missing:
            batch = OpenAI(timeout=45, max_retries=1).embeddings.create(
                model=MODEL, input=list(missing.values()), dimensions=DIM)
            targets = list(missing)
            for item in batch.data:
                targets[item.index].write_text(json.dumps(item.embedding), encoding="utf-8")
        return [json.loads(p.read_text(encoding="utf-8")) for p in paths]
