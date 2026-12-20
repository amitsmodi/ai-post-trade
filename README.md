# AI Post-Trade Investigator

An experimental Python project for investigating mock post-trade settlement data.
It combines trade, cashflow, settlement, replay, and settlement-policy rules to
produce a structured investigation result.

## Features

- Investigates mock trade settlement state and exceptions
- Applies settlement rules and investigation policy
- Retrieves evidence through tools and replay data
- Searches settlement procedures using RAG-style mock knowledge
- Exposes a small MCP server for tool access

## Project structure

- `ai/` - investigation orchestration, prompts, and result schemas
- `data/` - mock trade and settlement data
- `knowledge/` - settlement procedure documents
- `rules/` - settlement rules and investigation policy
- `tools/` - tool implementations and adapters
- `main.py` - basic entry point
- `mcp_server.py` - MCP tool server
- `mcp_client.py` - MCP client example

## Requirements

- Python 3.10 or later
- An OpenAI API key

## Setup

Create and activate a virtual environment:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Create a `.env` file in the project root:

```text
OPENAI_API_KEY=your-api-key
```

Never commit `.env` or API keys.

## Run

Run the basic investigation entry point:

```powershell
python main.py
```

Start the MCP server:

```powershell
python mcp_server.py
```

The MCP client example is available at `mcp_client.py`.

## Tests

Run the test files with pytest:

```powershell
python -m pip install pytest
pytest -v
```


## Amendment and cancellation investigation examples

The `feature/amendment-cancellation-investigation` branch adds deterministic lifecycle examples:

| Trade ID | Scenario |
|---|---|
| `FXLIFE001` | NEW → post-settlement AMEND (+20 delta) → CANCEL; synthetic cancellation is in EXCEPTION and one underlying cancellation is outstanding |
| `FXLIFE002` | Same lifecycle, but synthetic cancellation is TERMINATED; underlying records are not re-queried |
| `FXLIFE003` | Pre-settlement AMEND; settlement follows NEW-style generation |
| `FXLIFE004` | Direct pre-settlement CANCEL without a synthetic settlement |

Run the MCP investigation with the default example:

```powershell
py mcp_client.py
```

Select a different fixture by setting `TRADE_ID` in `.env`, for example:

```text
TRADE_ID=FXLIFE002
```

Run the lifecycle rules and fixture tests:

```powershell
py -m pip install pytest
py -m pytest tests/test_lifecycle_rules.py tests/test_lifecycle_tools.py -v
```

The synthetic cancellation's amount is the aggregate control amount. Financial settlement counts and the `financial_settlements` result contain only underlying financial settlement records.
