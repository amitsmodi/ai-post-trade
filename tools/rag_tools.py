
import chromadb
import dotenv
from openai import OpenAI

# Load environment variables
dotenv.load_dotenv()

# Initialise clients
openai_client = OpenAI()

chroma_client = chromadb.PersistentClient(
    path="./chroma_data"
)

collection = chroma_client.get_collection(
    name="fx_settlement_manual_auto"
)


def search_settlement_procedures(question: str) -> dict:
    """
    Search internal FX settlement procedures
    and return the most relevant document chunks.
    """

    # Step 1: Convert question into an embedding
    response = openai_client.embeddings.create(
        model="text-embedding-3-small",
        input=question
    )

    question_embedding = response.data[0].embedding

    # Step 2: Search ChromaDB
    results = collection.query(
        query_embeddings=[question_embedding],
        n_results=3,
        include=["documents", "metadatas", "distances"]
    )

    # Step 3: Format retrieved chunks
    matches = []

    for i in range(len(results["documents"][0])):
        matches.append({
            "content": results["documents"][0][i],
            "metadata": results["metadatas"][0][i],
            "distance": results["distances"][0][i]
        })

    return {
        "question": question,
        "matches": matches
    }