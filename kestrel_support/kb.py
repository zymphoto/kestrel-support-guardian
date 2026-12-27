"""Policy knowledge base: markdown files split into sections, BM25 retrieval (no external deps)."""
import math
import re
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
from .config import DATA

_STOP = set("a an the of to and or for in on at by with is are be can it this that from as your you our we any all not".split())


def _tok(text: str):
    return [t for t in re.findall(r"[a-z0-9$]+", text.lower()) if t not in _STOP]


def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


@dataclass
class Chunk:
    id: str
    doc: str
    title: str
    text: str


@lru_cache(maxsize=1)
def load_chunks():
    chunks = []
    for path in sorted((DATA / "kb").glob("*.md")):
        doc = path.stem
        title = None
        buf = []
        for line in path.read_text().splitlines() + ["## __end__"]:
            if line.startswith("## "):
                if title and buf:
                    chunks.append(Chunk(f"{doc}#{_slug(title)}", doc, title, " ".join(buf).strip()))
                title, buf = line[3:].strip(), []
            elif line.startswith("# "):
                continue
            elif line.strip():
                buf.append(line.strip())
    return chunks


class BM25:
    def __init__(self, chunks, k1=1.4, b=0.75):
        self.chunks = chunks
        self.docs = [_tok(c.title + " " + c.title + " " + c.text + " " + c.doc) for c in chunks]
        self.avgdl = sum(map(len, self.docs)) / len(self.docs)
        df = Counter(t for d in self.docs for t in set(d))
        n = len(self.docs)
        self.idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in df.items()}
        self.tf = [Counter(d) for d in self.docs]
        self.k1, self.b = k1, b

    def search(self, query: str, k: int = 4):
        q = _tok(query)
        scores = []
        for i, tf in enumerate(self.tf):
            s = 0.0
            dl = len(self.docs[i])
            for t in q:
                if t in tf:
                    s += self.idf[t] * tf[t] * (self.k1 + 1) / (tf[t] + self.k1 * (1 - self.b + self.b * dl / self.avgdl))
            scores.append((s, i))
        scores.sort(reverse=True)
        return [(self.chunks[i], s) for s, i in scores[:k] if s > 0]


@lru_cache(maxsize=1)
def index() -> BM25:
    return BM25(load_chunks())


def search(query: str, k: int = 4):
    return index().search(query, k)
