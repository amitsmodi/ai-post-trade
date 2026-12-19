
from dotenv import load_dotenv
from openai import OpenAI
from ai.schemas import InvestigationResult

load_dotenv()

client = OpenAI()

print("Jai Baberi")

response = client.responses.parse(
    model="gpt-5.6",
    input=[
        {
            "role": "system",
            "content": (
                "You are a post-trade investigation assistant. "
                "Return an investigation result using the supplied schema. "
                "Use only the facts provided."
            )
        },
        {
            "role": "user",
            "content": """
            Trade FX12345 exists and is LIVE.
            The NEW event is PROCESSED.
            There are two eligible cashflows.
            Both settlements are in EXCEPTION.
            Both have exception reason VALUE_DATE_NOT_BUSINESS_DAY.
            The UI state is RISK_CHECK_FAILED.

            Prepare the investigation result.
            """
        }
    ],
    text_format=InvestigationResult
)

result = response.output_parsed

print("Pydantic object:")
print(result)

print("\nJSON output:")
print(result.model_dump_json(indent=2))
