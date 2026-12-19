
import chromadb

from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

# OpenAI embedding client
openai_client = OpenAI()

MODEL = "text-embedding-3-small"

# Our procedure documents
documents = [
    {
        "id": "101",
        "text": "A settlement enters AWAITING SI when the system cannot identify one unique valid SSI.",
        "state": "AWAITING_SI"
    },
    {
        "id": "102",
        "text": "A settlement enters RISK CHECK FAILED when a payment violates configured risk controls.",
        "state": "RISK_CHECK_FAILED"
    },
    {
        "id": "103",
        "text": "A READY TO SETTLE instruction waits until its configured execution time.",
        "state": "READY_TO_SETTLE"
    }
]

# STEP 1: Generate embeddings using OpenAI
embedding_response = openai_client.embeddings.create(
    model=MODEL,
    input=[doc["text"] for doc in documents]
)

embeddings = [
    item.embedding
    for item in embedding_response.data
]

# STEP 2: Create a persistent ChromaDB client
chroma_client = chromadb.PersistentClient(
    path="./chroma_data"
)

# STEP 3: Create a collection
collection = chroma_client.get_or_create_collection(
    name="fx_settlement_procedures",
    metadata={"hnsw:space": "cosine"}
)

# STEP 4: Store documents, embeddings and metadata
collection.upsert(
    ids=[doc["id"] for doc in documents],
    documents=[doc["text"] for doc in documents],
    embeddings=embeddings,
    metadatas=[
        {"settlement_state": doc["state"]}
        for doc in documents
    ]
)

print("Jai Baberi")
print("Documents stored in ChromaDB!")
print("Collection count:", collection.count())

# STEP 5: Generate embedding for user question
question = "Why is my settlement waiting for settlement instructions?"

query_response = openai_client.embeddings.create(
    model=MODEL,
    input=question
)

query_embedding = query_response.data[0].embedding

# STEP 6: Query ChromaDB
results = collection.query(
    query_embeddings=[query_embedding],
    n_results=3,
    include=["documents", "metadatas", "distances"]
)

# STEP 7: Display results
print("\nChromaDB search results:")

for i in range(len(results["ids"][0])):
    print("\nID:", results["ids"][0][i])
    print("Document:", results["documents"][0][i])
    print("Metadata:", results["metadatas"][0][i])
    print("Distance:", round(results["distances"][0][i], 4))

results = collection.query(
    query_embeddings=[query_embedding],
    n_results=3,
    where={"settlement_state": "AWAITING_SI"},
    include=["documents", "metadatas", "distances"]
)

print("\nAWAITING_SI search results:")

for i in range(len(results["ids"][0])):
    print("\nID:", results["ids"][0][i])
    print("Document:", results["documents"][0][i])
    print("Metadata:", results["metadatas"][0][i])
    print("Distance:", round(results["distances"][0][i], 4))
