import asyncio
import json
import unittest
from contextlib import redirect_stdout
from io import StringIO
from types import SimpleNamespace

from ai.investigator import investigate_with_mcp


class TextContent:
    def __init__(self, value):
        self.text = json.dumps(value)

    def model_dump(self):
        return {"type": "text", "text": self.text}


class FakeMcpClient:
    async def call_tool(self, name, arguments):
        if arguments != {"trade_id": "FX12345"}:
            raise AssertionError(f"Unexpected arguments for {name}: {arguments}")

        results = {
            "get_cashflows_tool": {
                "trade_id": "FX12345",
                "cashflows": [{"cashflow_id": "CF1"}, {"cashflow_id": "CF2"}],
            },
            "get_settlement_tool": {
                "trade_id": "FX12345",
                "settlements": [
                    {"cashflow_id": "CF1", "settlements": [{"state": "SETTLED"}]},
                    {"cashflow_id": "CF2", "settlements": [{"state": "EXCEPTION"}]},
                ],
            },
            "get_ui_settlement_state_tool": {
                "trade_id": "FX12345",
                "ui_settlement": {"state": "RISK_CHECK_FAILED"},
            },
        }
        return SimpleNamespace(content=[TextContent(results[name])])


class FakeResponses:
    def __init__(self):
        self.call_count = 0
        self.requests = []

    def create(self, **kwargs):
        self.call_count += 1
        self.requests.append(kwargs)
        if self.call_count == 1:
            calls = [
                SimpleNamespace(
                    type="function_call",
                    name=name,
                    arguments='{"trade_id":"FX12345"}',
                    call_id=f"call-{index}",
                )
                for index, name in enumerate(
                    (
                        "get_cashflows_tool",
                        "get_settlement_tool",
                        "get_ui_settlement_state_tool",
                    ),
                    start=1,
                )
            ]
            return SimpleNamespace(output=calls, id="response-1", output_text="")

        return SimpleNamespace(
            output=[],
            id="response-2",
            output_text="Investigation complete",
        )


class InvestigatorToolEvidenceTests(unittest.TestCase):
    def test_wrapped_mcp_results_are_unwrapped_for_counts(self):
        openai_client = SimpleNamespace(responses=FakeResponses())
        output = StringIO()

        async def run_investigation():
            return await investigate_with_mcp(
                client=FakeMcpClient(),
                openai_client=openai_client,
                openai_tools=[
                    {"name": "get_cashflows_tool"},
                    {"name": "get_settlement_tool"},
                    {"name": "get_ui_settlement_state_tool"},
                ],
                investigation_stage="TRADE_FOUND",
                trade_id="FX12345",
                trade_output='{"found":true}',
            )

        with redirect_stdout(output):
            result = asyncio.run(run_investigation())

        self.assertEqual(result, "Investigation complete")
        self.assertIn("Calculated cashflow count: 2", output.getvalue())
        self.assertIn("Calculated settlement count: 2", output.getvalue())


if __name__ == "__main__":
    unittest.main()
