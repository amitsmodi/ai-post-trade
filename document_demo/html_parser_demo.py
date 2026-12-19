
from bs4 import BeautifulSoup

file_path = "fx_settlement_procedure.html"

print("Jai Baberi")

with open(file_path, "r", encoding="utf-8") as file:
    html_content = file.read()

# Parse HTML
soup = BeautifulSoup(html_content, "html.parser")

# Extract title
print("DOCUMENT TITLE:")
print(soup.title.get_text(strip=True))

# Extract headings
print("\nHEADINGS:")
for heading in soup.find_all(["h1", "h2", "h3"]):
    print(heading.get_text(strip=True))

# Extract paragraphs
print("\nPARAGRAPHS:")
for paragraph in soup.find_all("p"):
    print(paragraph.get_text(" ", strip=True))

# Extract table
print("\nTABLE:")
for row in soup.find_all("tr"):
    cells = row.find_all(["th", "td"])
    values = [cell.get_text(" ", strip=True) for cell in cells]
    print(values)


print("\nCONTEXT-AWARE CONTENT CHUNKS:")

document_title = soup.title.get_text(strip=True) if soup.title else "Unknown document"

document_heading = ""
current_section = ""
current_subsection = ""

for element in soup.body.find_all(
    ["h1", "h2", "h3", "p", "li"],
    recursive=True
):
    text = element.get_text(" ", strip=True)

    if element.name == "h1":
        document_heading = text

    elif element.name == "h2":
        current_section = text
        current_subsection = ""

    elif element.name == "h3":
        current_subsection = text

    elif element.name in ("p", "li"):
        chunk = (
            f"Document: {document_heading}\n"
            f"Section: {current_section}\n"
        )

        if current_subsection:
            chunk += f"Subsection: {current_subsection}\n"

        chunk += f"Content: {text}"

        print("\n--------------------")
        print(chunk)

print("\nTABLE AS RAG-FRIENDLY TEXT:")

for table in soup.find_all("table"):

    rows = table.find_all("tr")

    headers = [
        cell.get_text(" ", strip=True)
        for cell in rows[0].find_all(["th", "td"])
    ]

    for row in rows[1:]:
        values = [
            cell.get_text(" ", strip=True)
            for cell in row.find_all(["th", "td"])
        ]

        record = dict(zip(headers, values))

        chunk = (
            f"Document: {document_title}\n"
            f"Section: SETTLEMENT PROCESSING RULES\n"
            f"Settlement State: {record['Settlement State']}\n"
            f"Condition: {record['Condition']}\n"
            f"Operations Action: {record['Operations Action']}"
        )

        print("\n--------------------")
        print(chunk)