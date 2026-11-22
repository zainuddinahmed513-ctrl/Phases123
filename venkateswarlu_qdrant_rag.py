import os
import json
import uuid
import time
import shutil
from google import genai
from qdrant_client import QdrantClient, models

COUNCIL_KEY = os.getenv("CCRA_COUNCIL_KEY", "bristol").lower()
OUT_DIR = os.getenv("CCRA_OUTPUT_DIR", "output/bristol")
DB_PATH = f"data/qdrant_db_{COUNCIL_KEY}"
COLLECTION = f"{COUNCIL_KEY}_ccra_rag"

if not os.getenv("GEMINI_API_KEY") and os.path.exists(".env"):
    with open(".env", "r", encoding="utf-8") as _f:
        for _line in _f:
            if _line.strip().startswith("GEMINI_API_KEY="):
                os.environ["GEMINI_API_KEY"] = _line.strip().split("=", 1)[1].strip().strip('"').strip("'")
                
ai_client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))


def embed_texts(texts: list[str], batch_size: int = 40) -> list[list[float]]:
    """Stays safely under both Gemini Free Tier limits: 30,000 tokens/min & 100 requests/min."""
    all_vectors = []
    for i in range(0, len(texts), batch_size):
        if i > 0:
            print("     [RATE LIMIT] Pausing 62s to stay under 30,000 tokens/min Free Tier...", flush=True)
            time.sleep(62)

        batch = texts[i : i + batch_size]
        for attempt in range(4):
            try:
                res = ai_client.models.embed_content(
                    model="gemini-embedding-001",
                    contents=batch,
                )
                all_vectors.extend(e.values for e in res.embeddings)
                break
            except Exception as e:
                if "429" in str(e) and attempt < 3:
                    print("     [429 QUOTA] Waiting 45s for token window reset...", flush=True)
                    time.sleep(45)
                elif attempt == 3:
                    raise
                else:
                    time.sleep(3)
    return all_vectors


def build_persistent_index():
    json_path = f"{OUT_DIR}/evidence_library.json"
    with open(json_path, "r", encoding="utf-8") as f:
        records = json.load(f)

    all_chunks = []
    meta_list = []
    for doc in records:
        text = doc.get("clean_markdown", "")[:12000]
        chunks = [text[i : i + 1200] for i in range(0, len(text), 1000) if len(text[i : i + 1200].strip()) > 100]
        for idx, chunk in enumerate(chunks):
            all_chunks.append(chunk)
            meta_list.append((doc, idx, chunk))

    print(f"Embedding {len(all_chunks)} chunks (<=12k tokens/batch) via Gemini API...", flush=True)
    vectors = embed_texts(all_chunks, batch_size=40)
    vec_size = len(vectors[0])

    shutil.rmtree(DB_PATH, ignore_errors=True)
    os.makedirs(DB_PATH, exist_ok=True)
    client = QdrantClient(path=DB_PATH)
    try:
        client.create_collection(
            collection_name=COLLECTION,
            vectors_config=models.VectorParams(size=vec_size, distance=models.Distance.COSINE),
        )

        points = [
            models.PointStruct(
                id=str(uuid.uuid5(uuid.NAMESPACE_DNS, f"{doc['doc_id']}_{idx}")),
                vector=vec,
                payload={
                    "doc_id": doc["doc_id"],
                    "tier": doc["tier"],
                    "year": doc["publish_year"],
                    "recency": doc["recency_bucket"],
                    "text": chunk,
                },
            )
            for (doc, idx, chunk), vec in zip(meta_list, vectors)
        ]

        client.upsert(collection_name=COLLECTION, points=points)
        print(f"Indexed {len(points)} chunks into {DB_PATH}", flush=True)
    finally:
        client.close()


def search_evidence(query: str, top_k: int = 5) -> list[dict]:
    client = QdrantClient(path=DB_PATH)
    try:
        q_vec = embed_texts([query])[0]
        hits = client.query_points(
            collection_name=COLLECTION,
            query=q_vec,
            limit=top_k,
            with_payload=True,
        ).points
        return [
            {
                "doc_id": h.payload["doc_id"],
                "year": h.payload["year"],
                "tier": h.payload["tier"],
                "score": round(h.score, 2),
                "text": h.payload["text"],
            }
            for h in hits
        ]
    finally:
        client.close()


def search_evidence_batch(queries: list[str], top_k: int = 5) -> dict[str, list[dict]]:
    """Embeds all section queries in a single API call to minimize latency and quota usage."""
    client = QdrantClient(path=DB_PATH)
    try:
        q_vecs = embed_texts(queries)
        results = {}
        for query, q_vec in zip(queries, q_vecs):
            hits = client.query_points(
                collection_name=COLLECTION,
                query=q_vec,
                limit=top_k,
                with_payload=True,
            ).points
            results[query] = [
                {
                    "doc_id": h.payload["doc_id"],
                    "year": h.payload["year"],
                    "tier": h.payload["tier"],
                    "score": round(h.score, 2),
                    "text": h.payload["text"],
                }
                for h in hits
            ]
        return results
    finally:
        client.close()


if __name__ == "__main__":
    build_persistent_index()