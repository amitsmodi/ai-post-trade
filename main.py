import os

from dotenv import load_dotenv

from ai.investigator import investigate


if __name__ == "__main__":
    load_dotenv()

    if not os.getenv("OPENAI_API_KEY"):
        raise RuntimeError("OPENAI_API_KEY must be set before running the investigation.")

    print("Jai Baberi")
    print("API key found:", True)
    print(investigate())
