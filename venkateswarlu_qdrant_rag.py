import os
import re
import json
import time
import uuid

if not os.getenv("GEMINI_API_KEY") and os.path.exists(".env"):
    with open(".env", "r", encoding="utf-8") as _f:
        for _line in _f:
            clean_line = _line.lstrip("\ufeff").strip()
            if clean_line.startswith("GEMINI_API_KEY="):
                os.environ["GEMINI_API_KEY"] = clean_line.split("=", 1)[1].strip().strip('"').strip("'")

from google import genai
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, VectorParams, PointStruct

COUNCIL_KEY = os.getenv("CCRA_COUNCIL_KEY", "bristol").lower()
COUNCIL_NAME = os.getenv("CCRA_COUNCIL_NAME", "Bristol City Council")
OUT_DIR = os.getenv("CCRA_OUTPUT_DIR", f"output/{COUNCIL_KEY}")
LIB_PATH = f"{OUT_DIR}/evidence_library.json"
QDRANT_PATH = f"data/qdrant_db_{COUNCIL_KEY}"
COLLECTION_NAME = f"ccra4_{COUNCIL_KEY}_evidence"


def detect_ccra4_tags(text: str) -> dict:
    horizons = []
    for h in ("2030s", "2050s", "2050", "2080s", "2100"):
        if re.search(rf"\b{h}\b", text, re.IGNORECASE):
            horizons.append(h)

    risk_codes = sorted(set(re.findall(r"\b(?:BE|NE|IN|HW|ID)[1-9]\b", text)))
    return {
        "ccra4_horizons": ",".join(horizons) if horizons else "Present-2050s",
        "ccra4_risk_codes": ",".join(risk_codes) if risk_codes else "General",
    }


def chunk_document(text: str, chunk_size: int = 550, overlap: int = 100) -> list[str]:
    words = text.split()
    if not words:
        return []
    chunks = []
    step = max(1, chunk_size - overlap)
    for start in range(0, len(words), step):
        piece = " ".join(words[start : start + chunk_size]).strip()
        if len(piece) > 60:
            chunks.append(piece)
    return chunks


def get_batch_embeddings(texts: list[str]) -> list[list[float]]:
    """Embeds chunks in small batches with Free-Tier TPM rate-limit pacing."""
    all_vectors = []
    batch_size = 5
    for i in range(0, len(texts), batch_size):
        batch = texts[i : i + batch_size]
        for attempt in range(4):
            try:
                client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
                res = client.models.embed_content(
                    model="gemini-embedding-001",
                    contents=batch,
                )
                all_vectors.extend([e.values for e in res.embeddings])
                print(f"     [OK] Embedded chunks {i + 1}-{min(i + batch_size, len(texts))} / {len(texts)}", flush=True)
                if i + batch_size < len(texts):
                    time.sleep(12)
                break
            except Exception as e:
                err_str = str(e)
                if "429" in err_str or "RESOURCE_EXHAUSTED" in err_str:
                    wait_s = 62
                    print(f"     [RATE LIMIT] Free-tier 30k TPM reached; waiting {wait_s}s before retry...", flush=True)
                    time.sleep(wait_s)
                elif attempt < 3:
                    print(f"     [RETRY] Embedding batch {i} busy ({type(e).__name__}); retrying in 5s...", flush=True)
                    time.sleep(5)
                else:
                    raise
    return all_vectors


def run_phase2_qdrant():
    print(f"Phase 2 Qdrant RAG -> Indexing CCRA4-IA chunks for {COUNCIL_NAME}...", flush=True)
    with open(LIB_PATH, "r", encoding="utf-8") as f:
        records = json.load(f)

    payloads = []
    texts_to_embed = []
    for rec in records:
        chunks = chunk_document(rec.get("clean_markdown", ""))
        if not chunks:
            chunks = [f"{rec['title']} ({rec['tier']}, {rec['publish_year']})"]
        for c_idx, chunk_txt in enumerate(chunks[:6], start=1):
            ccra4_meta = detect_ccra4_tags(chunk_txt)
            texts_to_embed.append(chunk_txt)
            payloads.append({
                "doc_id": rec["doc_id"],
                "tier": rec["tier"],
                "publish_year": rec["publish_year"],
                "recency_status": rec.get("recency_status", "CCRA4-2026 Current"),
                "title": rec["title"],
                "url": rec.get("url") or rec.get("source_url") or rec.get("link", ""),
                "chunk_index": c_idx,
                "ccra4_horizons": ccra4_meta["ccra4_horizons"],
                "ccra4_risk_codes": ccra4_meta["ccra4_risk_codes"],
                "text": chunk_txt,
            })

    print(f"  -> Generating embeddings for {len(texts_to_embed)} evidence chunks (paced for Free Tier)...", flush=True)
    vectors = get_batch_embeddings(texts_to_embed)
    dim = len(vectors[0])

    os.makedirs(QDRANT_PATH, exist_ok=True)
    qclient = QdrantClient(path=QDRANT_PATH)
    if qclient.collection_exists(COLLECTION_NAME):
        qclient.delete_collection(COLLECTION_NAME)

    qclient.create_collection(
        collection_name=COLLECTION_NAME,
        vectors_config=VectorParams(size=dim, distance=Distance.COSINE),
    )

    points = [
        PointStruct(id=str(uuid.uuid4()), vector=vec, payload=pay)
        for vec, pay in zip(vectors, payloads)
    ]
    qclient.upsert(collection_name=COLLECTION_NAME, points=points)
    qclient.close()

    print(f"[PHASE 2 COMPLETE] Indexed {len(points)} CCRA4-tagged vectors -> {QDRANT_PATH}/", flush=True)


if __name__ == "__main__":
    run_phase2_qdrant()
