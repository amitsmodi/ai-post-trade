
from openai import OpenAI
from dotenv import load_dotenv
import math

load_dotenv()

client = OpenAI()

MODEL = "text-embedding-3-small"

# Imagine these are chunks extracted from bank procedures.
documents = [
    {
        "id": 101,
        "text": "A settlement enters AWAITING SI when the system cannot identify one unique valid SSI."
    },
    {
        "id": 102,
        "text": "A settlement enters RISK CHECK FAILED when a payment violates configured risk controls."
    },
    {
        "id": 103,
        "text": "A READY TO SETTLE instruction waits until its configured execution time."
    }
]

print ("Jai Baberi")

# STEP 1: Generate embeddings for all document chunks.
response = client.embeddings.create(
    model=MODEL,
    input=[doc["text"] for doc in documents]
)

# STEP 2: Store the vectors alongside their source text.
for doc, result in zip(documents, response.data):
    doc["embedding"] = result.embedding

print("Embedding generated!")
print("Vector dimensions:", len(documents[0]["embedding"]))
print("First five values:", documents[0]["embedding"][:5])

embedding = documents[0]["embedding"]

print("Minimum value:", min(embedding))
print("Maximum value:", max(embedding))

# STEP 3: Define a cosine similarity function.
def cosine_similarity(vector_a, vector_b):
    dot_product = sum(a * b for a, b in zip(vector_a, vector_b))

    magnitude_a = math.sqrt(sum(a * a for a in vector_a))
    magnitude_b = math.sqrt(sum(b * b for b in vector_b))

    return dot_product / (magnitude_a * magnitude_b)


# STEP 4: Embed the user's question.
question = "Why is my settlement waiting for settlement instructions?"

query_response = client.embeddings.create(
    model=MODEL,
    input=question
)

query_embedding = query_response.data[0].embedding


# STEP 5: Compare the question with each stored document.
results = []

for doc in documents:
    score = cosine_similarity(
        query_embedding,
        doc["embedding"]
    )

    results.append((score, doc))

# Highest similarity first.
results.sort(key=lambda item: item[0], reverse=True)

print("\nSearch results:")

for score, doc in results:
    print(f"\nID: {doc['id']}")
    print(f"Similarity: {score:.4f}")
    print(f"Text: {doc['text']}")
