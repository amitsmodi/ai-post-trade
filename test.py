
import asyncio

from mcp import Client, StdioServerParameters


async def main():

    print("Jai Baberi")

    server_params = StdioServerParameters(
        command="py",
        args=["mcp_server.py"]
    )

    async with Client(server_params) as client:

        print("Connected to MCP server")

        trade_id = "FX12345"

        events, cashflows, settlements = await asyncio.gather(

            client.call_tool(
                "get_events_tool",
                {"trade_id": trade_id}
            ),

            client.call_tool(
                "get_cashflows_tool",
                {"trade_id": trade_id}
            ),

            client.call_tool(
                "get_settlement_tool",
                {"trade_id": trade_id}
            )
        )

        print("\nEVENTS:")
        print(events)

        print("\nCASHFLOWS:")
        print(cashflows)

        print("\nSETTLEMENTS:")
        print(settlements)


if __name__ == "__main__":
    asyncio.run(main())
