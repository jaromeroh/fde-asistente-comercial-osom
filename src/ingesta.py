"""Ingesta por sección. Las carpetas del corpus de confianza definen el acceso."""
import hashlib
import json
import re
from pathlib import Path

import chromadb
from chromadb.config import Settings
from chromadb.api.models.Collection import Collection
from src.embeddings import Embedder, MODEL, DIM

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "resultados"
DOCUMENTS = ROOT / "documentos"
CONFIGS = {"A": (32, 6), "B": (96, 12)}
ACL = {"comercial": ("comercial", "responsable"), "responsable": ("responsable",)}


def chunks(folder, config):
    size, overlap = CONFIGS[config]
    seen = set()
    for file in sorted(Path(folder).rglob("*.md")):
        permissions = ACL[file.relative_to(folder).parent.as_posix()]
        if file.name in seen:
            raise ValueError("Nombre de documento repetido")
        seen.add(file.name)
        raw = file.read_text(encoding="utf-8-sig").strip()
        sections = re.split(r"(?m)^## +([^\n]+)\n", raw)
        if sections[0] or len(sections) < 3:
            raise ValueError(f"Se requiere encabezado de sección en {file.name}")
        for i, (section, body) in enumerate(zip(sections[1::2], sections[2::2]), 1):
            words = body.split()
            if not words:
                raise ValueError("Sección sin texto")
            for part, start in enumerate(range(0, len(words), size - overlap), 1):
                text = " ".join(words[start:start + size])
                meta = {"documento": file.name, "seccion": section.strip(),
                        "roles": ",".join(permissions),
                        **{f"rol_{r}": r in permissions for r in ACL}}
                yield f"{file.stem}:{i}:{part}", text, meta
                if start + size >= len(words):
                    break


def ingestar(carpeta=DOCUMENTS, config="B", *, client=None, embed=None) -> Collection:
    rows = list(chunks(carpeta, config))
    if not rows:
        raise ValueError("Carpeta sin documentos")
    digest = hashlib.sha256(json.dumps([MODEL, DIM, config, rows]).encode()).hexdigest()
    if client is None:
        client = chromadb.PersistentClient(path=str(DATA / "chroma"),
                                          settings=Settings(anonymized_telemetry=False))
    collection = client.get_or_create_collection(
        name="osom-" + digest[:24], metadata={"hnsw:space": "cosine"}, embedding_function=None)
    if collection.count() != len(rows):
        encode = embed or Embedder(DATA / "vectores")
        ids, texts, metas = zip(*rows)
        vectors = encode([m["seccion"] + "\n" + t for m, t in zip(metas, texts)])
        collection.upsert(ids=list(ids), documents=list(texts), metadatas=list(metas), embeddings=vectors)
    return collection


if __name__ == "__main__":
    for name, params in CONFIGS.items():
        collection = ingestar(config=name)
        print(f"{name} | ventana={params[0]} solape={params[1]} | documentos={len(list(DOCUMENTS.rglob('*.md')))} | fragmentos={collection.count()}")
        sample = collection.get(ids=["margen:1:1"], include=["metadatas"])
        print("margen:1:1", json.dumps(sample["metadatas"][0], sort_keys=True, ensure_ascii=False))
