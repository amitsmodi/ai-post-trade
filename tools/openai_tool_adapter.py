def convert_mcp_tool_to_openai(tool):
    return {
        "type": "function",
        "name": tool.name,
        "description": tool.description or tool.name,
        "parameters": tool.input_schema
    }
