"""Recuperación por rol y fusión de rankings de fragmentos."""
import math
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass

from src.embeddings import Embedder
from src.ingesta import ACL, DATA

STOP = set("a al ante antes con como cual cuando de del debe debo el en es exige hay la las lo los para por que se un una y".split())


@dataclass(frozen=True)
class Usuario:
    rol: str

    def __post_init__(self):
        if self.rol not in ACL:
            raise PermissionError("Rol no reconocido")


def terms(text):
    clean = unicodedata.normalize("NFKD", text.casefold()).encode("ascii", "ignore").decode()
    return [t for t in re.findall(r"[a-z0-9]+(?:-[a-z0-9]+)*", clean) if t not in STOP]


def bm25(query, records, k1=1.5, b=0.75):
    """Okapi BM25 con IDF positivo, exclusivamente sobre el corpus autorizado."""
    if not records:
        return []
    counts = {key: Counter(terms(r["seccion"] + " " + r["texto"])) for key, r in records.items()}
    sizes = {key: sum(c.values()) for key, c in counts.items()}
    avg = sum(sizes.values()) / len(counts) or 1
    scores = Counter()
    for word in sorted(set(terms(query))):
        df = sum(word in c for c in counts.values())
        idf = math.log1p((len(counts) - df + 0.5) / (df + 0.5))
        for key, c in counts.items():
            tf = c[word]
            if tf:
                scores[key] += idf * tf * (k1 + 1) / (tf + k1 * (1 - b + b * sizes[key] / avg))
    return sorted(scores, key=lambda x: (-scores[x], x))


class Retriever:
    def __init__(self, collection, embed=None):
        self.collection = collection
        self.embed = embed or Embedder(DATA / "vectores")

    def rankings(self, consulta: str, usuario: Usuario):
        if not isinstance(usuario, Usuario) or usuario.rol not in ACL:
            raise PermissionError("Usuario sin rol válido")
        where = {f"rol_{usuario.rol}": True}
        allowed = self.collection.get(where=where, include=["documents", "metadatas"])
        records = {key: {"fragmento_id": key, "documento": meta["documento"],
                         "seccion": meta["seccion"], "texto": text}
                   for key, meta, text in zip(allowed["ids"], allowed["metadatas"], allowed["documents"])}
        if not records:
            return {"vector": [], "bm25": [], "hibrida": []}
        result = self.collection.query(query_embeddings=self.embed([consulta]), where=where,
                                       n_results=len(records), include=["distances"])
        vector = result["ids"][0]
        lexical = bm25(consulta, records)
        # RRF ponderado. Los códigos comerciales tienen valor literal.
        scores = {key: 1 / (60 + i) for i, key in enumerate(vector, 1)}
        weight = 3.0 if any(re.fullmatch(r"[a-z]+-\d+", t) for t in terms(consulta)) else 1.25
        for i, key in enumerate(lexical, 1):
            scores[key] += weight / (60 + i)
        hybrid = sorted(scores, key=lambda x: (-scores[x], x))
        return {name: [dict(records[key], puntaje=round(scores[key], 9) if name == "hibrida"
                            else 1 / i) for i, key in enumerate(order, 1)]
                for name, order in (("vector", vector), ("bm25", lexical), ("hibrida", hybrid))}

    def buscar(self, consulta, usuario, k=2):
        if not 1 <= k <= 20:
            raise ValueError("k debe estar entre 1 y 20")
        return self.rankings(consulta, usuario)["hibrida"][:k]
