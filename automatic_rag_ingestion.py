
import chromadb
import dotenv
from openai import OpenAI
from langchain_text_splitters import RecursiveCharacterTextSplitter

# Load environment variables
dotenv.load_dotenv()

print("Jai Baberi")

# 1. Read the operations manual
file_path = "knowledge/fx_settlement_manual.txt"

with open(file_path, "r", encoding="utf-8") as file:
    manual_text = file.read()

# 2. Split the manual into chunks
text_splitter = RecursiveCharacterTextSplitter(
    chunk_size=350,
    chunk_overlap=50,
    length_function=len,
    separators=["\n\n", "\n", " ", ""]
)

chunks = text_splitter.split_text(manual_text)

print("Chunks generated:", len(chunks))

# 3. Generate embeddings
openai_client = OpenAI()

embedding_response = openai_client.embeddings.create(
    model="text-embedding-3-small",
    input=chunks
)

embeddings = [item.embedding for item in embedding_response.data]

print("Embeddings generated:", len(embeddings))

# 4. Connect to persistent ChromaDB
chroma_client = chromadb.PersistentClient(path="./chroma_data")

collection = chroma_client.get_or_create_collection(
    name="fx_settlement_manual_auto",
    metadata={"hnsw:space": "cosine"}
)

# 5. Store chunks, embeddings and metadata
collection.upsert(
    ids=[f"FX_MANUAL_CHUNK_{i+1:03d}" for i in range(len(chunks))],
    documents=chunks,
    embeddings=embeddings,
    metadatas=[
        {
            "source": "fx_settlement_manual.txt",
            "chunk_number": i + 1
        }
        for i in range(len(chunks))
    ]
)

print("Chunks stored in ChromaDB:", collection.count())
