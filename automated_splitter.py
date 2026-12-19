
from langchain_text_splitters import RecursiveCharacterTextSplitter

# STEP 1: Read the operations manual.
file_path = "knowledge/fx_settlement_manual.txt"

print("Jai Baberi")

with open(file_path, "r", encoding="utf-8") as file:
    manual_text = file.read()

# STEP 2: Configure the chunking strategy.
text_splitter = RecursiveCharacterTextSplitter(
    chunk_size=350,
    chunk_overlap=50,
    length_function=len,
    separators=["\n\n", "\n", " ", ""]
)

# STEP 3: Split the document.
chunks = text_splitter.split_text(manual_text)

chunk_sizes = [len(chunk) for chunk in chunks]

print("Total chunks:", len(chunks))
print("Smallest chunk:", min(chunk_sizes))
print("Largest chunk:", max(chunk_sizes))
print("Average chunk size:", round(sum(chunk_sizes) / len(chunk_sizes), 2))

for i in range(len(chunks) - 1):
    print(f"\nCHUNK {i + 1} END:")
    print(chunks[i][-80:])

    print(f"CHUNK {i + 2} START:")
    print(chunks[i + 1][:80])
