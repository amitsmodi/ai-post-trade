
from openai import OpenAI
import dotenv
import chromadb

dotenv.load_dotenv()

client = OpenAI()

MODEL = "text-embedding-3-small"

# Each meaningful section becomes a separate chunk.
chunks = [
    {
        "id": "FX001_CHUNK_01",
        "text": """SECTION 1: AWAITING SI

A settlement enters AWAITING SI when the system cannot identify one unique, valid Standard Settlement Instruction (SSI).

Common reasons include missing SSI configuration, multiple matching SSIs, or incomplete and invalid SSI details.""",
        "section": "AWAITING_SI"
    },
    {
        "id": "FX001_CHUNK_02",
        "text": """SECTION 1: AWAITING SI - OPERATIONS ACTIONS

Operations must review the settlement and coordinate with the Static Data team to resolve missing or incorrect SSI information.

The AI assistant must not select or modify an SSI.""",
        "section": "AWAITING_SI"
    },
    {
        "id": "FX001_CHUNK_03",
        "text": """SECTION 2: RISK CHECK FAILED

A settlement enters RISK CHECK FAILED when it fails one or more configured risk controls.

Possible reasons include high-value payments, client confirmation requirements, RED client restrictions, sensitive client restrictions, and duplicate payment detection.""",
        "section": "RISK_CHECK_FAILED"
    },
    {
        "id": "FX001_CHUNK_04",
        "text": """SECTION 2: RISK CHECK FAILED - OPERATIONS ACTIONS

Operations must review the actual risk failure reason and follow the applicable business approval process.""",
        "section": "RISK_CHECK_FAILED"
    },
    {
        "id": "FX001_CHUNK_05",
        "text": """SECTION 3: READY TO SETTLE

A settlement enters READY TO SETTLE when all required processing checks are complete and no further business action is pending.

The settlement waits until its configured execution time. The scheduler then picks it up for payment instruction generation.""",
        "section": "READY_TO_SETTLE"
    },
    {
        "id": "FX001_CHUNK_06",
        "text": """SECTION 3: READY TO SETTLE - INVESTIGATION

If the execution time has passed significantly and the settlement remains READY TO SETTLE, Operations should investigate possible scheduler delays.""",
        "section": "READY_TO_SETTLE"
    }
]

print("Jai Baberi")

# Generate embeddings for all chunks.
response = client.embeddings.create(
    model=MODEL,
    input=[chunk["text"] for chunk in chunks]
)

embeddings = [item.embedding for item in response.data]

# Connect to persistent ChromaDB.
chroma_client = chromadb.PersistentClient(
    path="./chroma_data"
)

# Use a new collection to preserve our earlier exercise.
collection = chroma_client.get_or_create_collection(
    name="fx_settlement_manual_chunks",
    metadata={"hnsw:space": "cosine"}
)

# Store chunks, embeddings and metadata.
collection.upsert(
    ids=[chunk["id"] for chunk in chunks],
    documents=[chunk["text"] for chunk in chunks],
    embeddings=embeddings,
    metadatas=[
        {"section": chunk["section"]}
        for chunk in chunks
    ]
)

print("Chunks stored:", collection.count())

# Search the chunks.
question = "What should Operations do when SSI is missing?"

query_response = client.embeddings.create(
    model=MODEL,
    input=question
)

results = collection.query(
    query_embeddings=[query_response.data[0].embedding],
    n_results=3,
    include=["documents", "metadatas", "distances"]
)

print("\nRetrieved chunks:")

for i in range(len(results["ids"][0])):
    print("\nID:", results["ids"][0][i])
    print("Section:", results["metadatas"][0][i]["section"])
    print("Distance:", round(results["distances"][0][i], 4))
    print("Text:", results["documents"][0][i])
