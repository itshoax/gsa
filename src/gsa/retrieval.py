"""Hybrid retrieval: BM25 (exact words) + embeddings (meaning), merged by rank."""
import math
from collections import defaultdict

from gsa.ingestion import build_index, words


def bm25(query: str, k1: float = 1.5, b: float = 0.75) -> list[dict]:
  """Chunks sharing at least one word with the query, best first."""
  index = build_index()
  total = len(index["chunks"])
  avg_len = sum(index["lengths"]) / total

  scored = []
  for chunk, counts, length in zip(index["chunks"], index["word_counts"], index["lengths"]):
    score = 0.0
    for word in set(words(query)):
      df = index["doc_freq"][word]
      idf = math.log(1 + (total - df + 0.5) / (df + 0.5))
      length_penalty = 1 - b + b * length / avg_len
      score += idf * counts[word] * (k1 + 1) / (counts[word] + k1 * length_penalty)
    if score > 0:
      scored.append((score, chunk))
  return [c for _, c in sorted(scored, key=lambda s: s[0], reverse=True)]


def dense(query: str) -> list[dict]:
  """All chunks, most similar in meaning first."""
  index = build_index()
  q = next(iter(index["model"].query_embed(query)))
  # vectors have length 1, so the dot product is the cosine similarity
  scored = [(float(q @ v), c) for v, c in zip(index["vectors"], index["chunks"])]
  return [c for _, c in sorted(scored, key=lambda s: s[0], reverse=True)]


def search(query: str, k: int = 4) -> list[dict]:
  """Reciprocal rank fusion: each list adds 1 / (60 + rank) to a chunk's score."""
  scores: defaultdict[str, float] = defaultdict(float)
  by_id = {}
  for ranking in (bm25(query), dense(query)):
    for rank, chunk in enumerate(ranking, start=1):
      scores[chunk["id"]] += 1 / (60 + rank)
      by_id[chunk["id"]] = chunk
  best = sorted(scores, key=lambda i: scores[i], reverse=True)
  return [by_id[i] for i in best[:k]]
