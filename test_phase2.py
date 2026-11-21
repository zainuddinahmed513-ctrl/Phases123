import json
from qdrant_client import QdrantClient, models
from fastembed import TextEmbedding

# 1. Load your Phase 1 output
with open("output/evidence_library.json", "r", encoding="utf-8") as f:
    records = json.load(f)

# 2. Create an in-memory Qdrant search database & embedder
client = QdrantClient(":memory:")
embedder = TextEmbedding("BAAI/bge-small-en-v1.5")  # Fast, lightweight model

client.create_collection(
    collection_name="bristol_test",
    vectors_config=models.VectorParams(size=384, distance=models.Distance.COSINE),
)

# 3. Split each document into 800-character chunks and upload to Qdrant
points = []
point_id = 1
for doc in records:
    text = doc["clean_markdown"]
    chunks = [text[i:i+800] for i in range(0, len(text), 700) if len(text[i:i+800]) > 100]
    vectors = list(embedder.embed(chunks))

    for chunk, vec in zip(chunks, vectors):
        points.append(models.PointStruct(
            id=point_id,
            vector=vec.tolist(),
            payload={"doc_id": doc["doc_id"], "tier": doc["tier"], "year": doc["publish_year"], "text": chunk},
        ))
        point_id += 1

client.upsert(collection_name="bristol_test", points=points)
print(f"Indexed {len(points)} searchable chunks from Phase 1!")

# 4. Ask a climate risk question (this is what Phase 3 agents do automatically)
query = "surface water flooding and drainage management in Bristol"
query_vec = next(embedder.embed([query])).tolist()
hits = client.query_points(collection_name="bristol_test", query=query_vec, limit=3).points

print("\nTop 3 Evidence Passages Found for Phase 3 Drafting:")
for h in hits:
    p = h.payload
    print(f"- [{p['doc_id']}, {p['year']}, {p['tier']}] (Score: {h.score:.2f}): {p['text'][:160].replace(chr(10), ' ')}...")