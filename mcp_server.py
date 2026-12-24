from mcp.server import MCPServer

from tools.replay_tools import get_replay
from tools.rag_tools import search_settlement_procedures
from tools.lifecycle_tools import get_lifecycle_investigation_data
from tools.netting_tools import get_netting_cashflows
from tools.ndf_tools import get_missing_ndf_fixing_break

from tools.trade_tools import (
    get_trade,
    get_events,
    get_cashflows,
    get_settlement,
    get_ui_settlement_state,
)

import logging
import sys

logging.basicConfig(
    level=logging.INFO,
    stream=sys.stderr,
    format="%(asctime)s %(levelname)s %(name)s - %(message)s"
)

logger = logging.getLogger(__name__)

mcp = MCPServer(
    "Post-Trade Investigator",
    log_level="DEBUG"
)


@mcp.tool()
def get_trade_tool(trade_id: str) -> dict:
    """Retrieve a trade by ID. Returns found=false if the trade does not exist."""

    logger.info("get_trade_tool called: trade_id=%s", trade_id)

    result = get_trade(trade_id)

    if result is None:
        return {
            "found": False,
            "trade_id": trade_id
        }

    return {
        "found": True,
        "trade": result
    }

@mcp.tool()
def get_replay_tool(trade_id: str) -> dict:
    """Retrieve replay processing attempts and rejection or failure reasons for a trade."""

    logger.info("get_replay_tool called: trade_id=%s", trade_id)

    try:
        result = get_replay(trade_id)

        logger.info(
            "get_replay_tool completed: trade_id=%s result=%s",
            trade_id,
            result
        )

        return result

    except Exception:
        logger.exception(
            "get_replay_tool failed: trade_id=%s",
            trade_id
        )
        raise


@mcp.tool()
def search_settlement_procedures_tool(question: str) -> dict:
    """Search the internal FX settlement operations manual for relevant procedures and investigation guidance."""

    logger.info(
        "search_settlement_procedures_tool called: question=%s",
        question
    )

    try:
        result = search_settlement_procedures(question)

        logger.info(
            "search_settlement_procedures_tool completed"
        )

        return result

    except Exception:
        logger.exception(
            "search_settlement_procedures_tool failed"
        )
        raise


@mcp.tool()
def get_events_tool(trade_id: str) -> dict:
    """Retrieve lifecycle events such as NEW, AMEND and CANCEL for a trade."""

    logger.info("get_events_tool called: trade_id=%s", trade_id)

    return {
        "trade_id": trade_id,
        "events": get_events(trade_id)
    }


@mcp.tool()
def get_cashflows_tool(trade_id: str) -> dict:
    """Retrieve cashflows generated for a trade."""

    logger.info("get_cashflows_tool called: trade_id=%s", trade_id)

    return {
        "trade_id": trade_id,
        "cashflows": get_cashflows(trade_id)
    }


@mcp.tool()
def get_settlement_tool(trade_id: str) -> dict:
    """Retrieve settlement records associated with a trade."""

    logger.info("get_settlement_tool called: trade_id=%s", trade_id)

    return {
        "trade_id": trade_id,
        "settlements": get_settlement(trade_id)
    }


@mcp.tool()
def get_ui_settlement_state_tool(trade_id: str) -> dict:
    """Retrieve the settlement state from the UI read model for CQRS consistency checks."""

    logger.info(
        "get_ui_settlement_state_tool called: trade_id=%s",
        trade_id
    )

    return {
        "trade_id": trade_id,
        "ui_settlement": get_ui_settlement_state(trade_id)
    }


@mcp.tool()
def get_lifecycle_investigation_tool(trade_id: str) -> dict:
    """Retrieve deterministic amendment and synthetic cancellation analysis."""
    logger.info("get_lifecycle_investigation_tool called: trade_id=%s", trade_id)
    return get_lifecycle_investigation_data(trade_id)


@mcp.tool()
def get_netting_cashflows_tool(
    client_id: str,
    netting_key: str,
    netting_rule_id: str,
) -> dict:
    """Query cashflow ledger rows from the in-memory SQLite netting database."""
    logger.info(
        "get_netting_cashflows_tool called: client_id=%s netting_rule_id=%s",
        client_id,
        netting_rule_id,
    )
    return get_netting_cashflows(
        client_id=client_id,
        netting_key=netting_key,
        netting_rule_id=netting_rule_id,
    )



@mcp.tool()
def check_missing_ndf_fixing_break_tool(
    trade_id: str,
    as_of_date: str,
) -> dict:
    """Check for missing NDF fixing cashflows and return an Operations break when due."""
    logger.info(
        "check_missing_ndf_fixing_break_tool called: trade_id=%s as_of_date=%s",
        trade_id,
        as_of_date,
    )
    return get_missing_ndf_fixing_break(
        trade_id=trade_id,
        as_of_date=as_of_date,
    )


if __name__ == "__main__":
    mcp.run()