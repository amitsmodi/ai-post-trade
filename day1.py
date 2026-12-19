import os;
from openai import OpenAI;


print("Jai Baberi")

trade = {
    "trade_id": "FX12345",
    "product": "FX Forward",
    "status": "LIVE",
    "events": ["NEW"],
    "cashflows": 2,
    "settlements": 0,
    "replay_attempts": 1
}

print(trade)
print('API key found:', bool(os.getenv('OPENAI_API_KEY')))


def investigate_trade(trade):
    investigation = f"""
You are a post-trade FX operations analyst.
Investigate the following trade.
Trade ID: {trade["trade_id"]}
Product: {trade["product"]}
Status: {trade["status"]}
Events: {trade["events"]}
Cashflows: {trade["cashflows"]}
Settlements: {trade["settlements"]}
Replay attempts: {trade["replay_attempts"]}
Return your investigation using exactly these fields:
finding
likely_stage
severity
evidence
next_checks
Important rules:
- Base your analysis only on the supplied information.
- Do not invent missing facts.
- If the evidence is insufficient, explicitly say so.
- Distinguish between "confirmed finding" and "possible issue".
"""

    print(investigation)


    client = OpenAI()

    response = client.responses.create(
    model="gpt-5.6",
    input=investigation,
    text={
        "format": {
            "type": "json_schema",
            "name": "investigation_result",
            "strict": True,
            "schema": {
                "type": "object",
                "properties": {
                    "finding": {
                        "type": "string"
                    },
                    "likely_stage": {
                        "type": "string"
                    },
                    "severity": {
                        "type": "string"
                    },
                    "evidence": {
                        "type": "array",
                        "items": {
                            "type": "string"
                        }
                    },
                    "next_checks": {
                        "type": "array",
                        "items": {
                            "type": "string"
                        }
                    }
                },
                "required": [
                    "finding",
                    "likely_stage",
                    "severity",
                    "evidence",
                    "next_checks"
                ],
                "additionalProperties": False
            }
        }
    }
)

    print(response.output_text)

investigate_trade(trade)