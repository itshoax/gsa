import re
from collections import Counter
from functools import lru_cache
from pathlib import Path

from fastembed import TextEmbedding

CORPUS = Path(__file__).parents[2] / "data" / "policy_corpus"
EMBED_MODEL = "BAAI/bge-small-en-v1.5"  # runs locally, so no text leaves the machine


def words(text: str) -> list[str]:
  return re.findall(r"\d+(?:\.\d+)?|[a-z]+", text.lower())

@lru_cache(maxsize=1)
def load_chunks() -> list[dict]:
  """This function loads the chunks by sections marked by ## in the docs.
  Also, if a policy is marked as draft it won't chunk it. It is for the indexing part only
  """
  chunks = []
  for path in sorted(CORPUS.glob("*.md")):
    text = path.read_text()
    doc_id = path.stem.split("_")[0]

    # 1. skip drafts
    header = next((l for l in text.splitlines() if l.startswith("Document ID:")), "")
    if "DRAFT" in header:
      continue

    # 2. split into sections and append to chunks
    intro, *sections = re.split(r"^## ", text, flags=re.MULTILINE)
    if not sections:
      chunks.append({"id": doc_id, "doc_id": doc_id, "text": text.strip()})
      continue

    title = intro.splitlines()[0]
    for section in sections:
      heading = section.splitlines()[0]
      chunks.append({
        "id": f"{doc_id}#{heading}",
        "doc_id": doc_id,
        "text": f"{title}\n{section.strip()}",
      })
  return chunks


@lru_cache(maxsize=1)
def build_index() -> dict:
  """Everything searching needs, built once per process."""
  chunks = load_chunks()
  docs = [words(c["text"]) for c in chunks]
  model = TextEmbedding(EMBED_MODEL)
  return {
    "chunks": chunks,
    "word_counts": [Counter(d) for d in docs],
    "lengths": [len(d) for d in docs],
    "doc_freq": Counter(word for d in docs for word in set(d)),
    "model": model,
    "vectors": list(model.passage_embed([c["text"] for c in chunks])),
  }
