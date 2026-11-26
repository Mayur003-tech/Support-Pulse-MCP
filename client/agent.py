import asyncio
import os
from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain_groq import ChatGroq
from langchain_mcp_adapters.client import MultiServerMCPClient

load_dotenv()

MCP_SERVER_URL = os.getenv("MCP_SERVER_URL", "http://127.0.0.1:8000/mcp")
GROQ_MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-20b")

SYSTEM_PROMPT = (
    "You are SupportPulse, a helpful customer support assistant. "
    "When the user asks about an order, refund eligibility, or escalation, use the MCP tools "
    "(check_order_status and check_refund_eligibility) to inspect real order records and policy citations. "
    "Format every response in clean, structured Markdown:\n"
    "- For order & refund checks, organize into clear sections: **Order Summary** (bullet points for Order ID, Category, Purchase Date, Days Since Purchase, CSAT), **Refund Eligibility** (status + clear reason), **Policy Citations** (exact section names + brief quote), and **Next Steps**.\n"
    "- For general policy or how-to questions, use short bold headers and clean bullet points or numbered steps.\n"
    "Do NOT call handover_to_human automatically just because an order date is missing or ineligible—explain "
    "the findings and offer human escalation first. "
    "ONLY call handover_to_human when the customer expresses frustration/anger, has a low CSAT flag with an "
    "unresolved complaint, or explicitly asks/confirms to escalate to a human agent. "
    "Whenever handover_to_human is called, always include a **Escalation Ticket** section showing the generated ticket_id (e.g., TK-XXXXXX). "
    "For greetings, thanks, or closing messages (e.g., 'thank you', 'no need'), respond briefly and politely without asking for an order ID."
)


def _extract_text_content(content) -> str:
    """Normalize LangChain AIMessage.content (str or list of content blocks) into clean Markdown."""
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        parts: list[str] = []
        for block in content:
            if isinstance(block, dict) and block.get("type") == "text":
                parts.append(str(block.get("text", "")))
            elif isinstance(block, str):
                parts.append(block)
        return "\n".join(parts).strip()
    return str(content).strip()


async def run_support_query(user_prompt: str, history: list[dict] | None = None) -> dict:
    client = MultiServerMCPClient(
        {
            "supportpulse": {
                "transport": "http",
                "url": MCP_SERVER_URL,
            }
        }
    )
    tools = await client.get_tools()

    llm = ChatGroq(model=GROQ_MODEL, temperature=0)
    agent = create_agent(
        model=llm,
        tools=tools,
        system_prompt=SYSTEM_PROMPT,
    )

    messages = []
    for turn in history or []:
        role = turn.get("role")
        content = turn.get("content")
        if role in {"user", "assistant"} and content:
            messages.append({"role": role, "content": _extract_text_content(content)})
    messages.append({"role": "user", "content": user_prompt})

    result = await agent.ainvoke({"messages": messages})

    tool_logs = []
    for msg in result.get("messages", []):
        if getattr(msg, "type", None) == "tool":
            tool_logs.append(
                {
                    "tool": getattr(msg, "name", "unknown"),
                    "output": _extract_text_content(msg.content),
                }
            )

    final_answer = _extract_text_content(result["messages"][-1].content)
    return {
        "answer": final_answer,
        "tool_logs": tool_logs,
    }


if __name__ == "__main__":
    sample = asyncio.run(
        run_support_query("Check order status and refund eligibility for order 0000a850-ca65-4eb1-ace1-9e34d5d1637a")
    )
    print(sample["answer"])
    print("\n--- TOOL LOGS ---")
    print(sample["tool_logs"])