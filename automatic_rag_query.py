
import chromadb
import dotenv

from openai import OpenAI

dotenv.load_dotenv()

print("Jai Baberi")

# Connect to OpenAI
openai_client = OpenAI()

# Connect to existing ChromaDB
chroma_client = chromadb.PersistentClient(path="./chroma_data")

collection = chroma_client.get_collection(
    name="fx_settlement_manual_auto"
)

# Operations question
question = "What should Operations do when a settlement enters AWAITING SI?"

# Convert question into an embedding
response = openai_client.embeddings.create(
    model="text-embedding-3-small",
    input=question
)

question_embedding = response.data[0].embedding

# Search ChromaDB
results = collection.query(
    query_embeddings=[question_embedding],
    n_results=3,
    include=["documents", "metadatas", "distances"]
)

# Display results
for i in range(len(results["documents"][0])):
    print(f"\nResult {i + 1}")
    print("Document:", results["documents"][0][i])
    print("Metadata:", results["metadatas"][0][i])
    print("Distance:", results["distances"][0][i])
