import asyncio
import json
import urllib.request
import gradio as gr
import client.agent as agent_mod

GROQ_MODEL_CHOICES = [
    "openai/gpt-oss-20b",
    "llama-3.3-70b-versatile",
    "llama-3.1-8b-instant",
]

CUSTOM_CSS = """
.gradio-container {
    background-color: #F4F5F3 !important;
    font-family: 'Inter', system-ui, -apple-system, sans-serif;
}
#sp-header {
    background: linear-gradient(135deg, #ECE9E6 0%, #CFCFC4 100%);
    padding: 20px 24px;
    border-radius: 14px;
    border: 1px solid #D6D3C9;
    box-shadow: 0 2px 8px rgba(15, 23, 42, 0.05);
    margin-bottom: 16px;
}
#sp-header h1 {
    margin: 0 0 6px 0;
    font-size: 1.55rem;
    font-weight: 700;
    color: #1E293B;
    letter-spacing: -0.015em;
}
#sp-header p {
    margin: 0;
    color: #475569;
    font-size: 0.94rem;
}
.sp-badge-row {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    margin-top: 12px;
}
.sp-pill {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    padding: 5px 12px;
    border-radius: 999px;
    font-size: 0.8rem;
    font-weight: 600;
    background: rgba(255, 255, 255, 0.85);
    border: 1px solid #C8C4B8;
    color: #1E293B;
}
.sp-pill-live {
    background: #ECFDF5;
    border-color: #A7F3D0;
    color: #065F46;
}
#sp-chat-card, #sp-inspector-card {
    background: #FFFFFF;
    border: 1px solid #E2E8F0;
    border-radius: 14px;
    padding: 16px;
    box-shadow: 0 1px 4px rgba(15, 23, 42, 0.04);
}
#sp-send-btn {
    background: #0F766E !important;
    border-color: #0F766E !important;
    color: #FFFFFF !important;
    font-weight: 600;
}
#sp-send-btn:hover {
    background: #115E59 !important;
}
.sp-section-label {
    font-size: 0.82rem;
    font-weight: 600;
    color: #475569;
    margin-top: 8px;
    margin-bottom: 4px;
}
"""


def _check_mcp_health() -> tuple[bool, str]:
    url = agent_mod.MCP_SERVER_URL
    try:
        req = urllib.request.Request(url, method="GET")
        with urllib.request.urlopen(req, timeout=1.5):
            return True, f"MCP Online ({url})"
    except Exception as exc:
        if hasattr(exc, "code") and exc.code in {400, 404, 405, 406}:
            return True, f"MCP Online ({url})"
        return False, f"MCP Offline ({url})"


def _render_badges(selected_model: str) -> str:
    is_online, mcp_text = _check_mcp_health()
    pill_class = "sp-pill sp-pill-live" if is_online else "sp-pill"
    return (
        "<div class='sp-badge-row'>"
        f"<span class='{pill_class}'>● {mcp_text}</span>"
        f"<span class='sp-pill'>Model: {selected_model}</span>"
        "<span class='sp-pill'>Data: 67,675 Flipkart Orders</span>"
        "<span class='sp-pill'>RAG: ChromaDB Policy</span>"
        "</div>"
    )


def _format_inspector_markdown(tool_logs: list[dict]) -> str:
    if not tool_logs:
        return (
            "### Live MCP Telemetry\n"
            "Send a message or click a quick scenario to see which `@mcp.tool()` functions run "
            "and which **refund_policy.md** sections are cited."
        )

    blocks = [f"### Executed MCP Tools ({len(tool_logs)})\n"]
    for idx, entry in enumerate(tool_logs, start=1):
        tool_name = entry.get("tool", "unknown_tool")
        raw_output = entry.get("output", "")
        blocks.append(f"#### {idx}. `{tool_name}`")

        parsed_obj = None
        try:
            loaded = json.loads(raw_output)
            if isinstance(loaded, list) and loaded and isinstance(loaded[0], dict) and "text" in loaded[0]:
                parsed_obj = json.loads(loaded[0]["text"])
            elif isinstance(loaded, dict):
                parsed_obj = loaded
        except Exception:
            parsed_obj = None

        if isinstance(parsed_obj, dict):
            citations = parsed_obj.get("citations", [])
            if citations:
                blocks.append("**Cited Policy Clauses:**")
                for c in citations:
                    sec = c.get("section", "Policy")
                    src = c.get("source", "refund_policy.md")
                    excerpt = c.get("excerpt", "").replace("\n", " ").strip()
                    blocks.append(f"- **{sec}** (`{src}`): _{excerpt}_")

            if "ticket_id" in parsed_obj:
                blocks.append(
                    f"**Escalation Ticket:** `{parsed_obj['ticket_id']}` · "
                    f"Sentiment: `{parsed_obj.get('sentiment', 'N/A')}`"
                )

            pretty_json = json.dumps(parsed_obj, indent=2)
            blocks.append(
                f"<details><summary>View Structured Payload</summary>\n\n```json\n{pretty_json}\n```\n</details>\n"
            )
        else:
            blocks.append(f"```text\n{raw_output}\n```\n")

    return "\n".join(blocks)


def stream_chat_response(message: str, history: list, selected_model: str):
    if not message or not message.strip():
        yield "", history, _format_inspector_markdown([]), "[]"
        return

    user_msg = message.strip()
    prior_history = list(history or [])
    agent_mod.GROQ_MODEL = selected_model

    pending_history = prior_history + [
        {"role": "user", "content": user_msg},
        {"role": "assistant", "content": "⏳ *Looking up order details and checking policy rules...*"},
    ]
    yield "", pending_history, "### Live MCP Telemetry\n*Querying MCP server tools...*", "[]"

    try:
        result = asyncio.run(agent_mod.run_support_query(user_msg, history=prior_history))
        answer = result["answer"]
        tool_logs = result.get("tool_logs", [])
        inspector_md = _format_inspector_markdown(tool_logs)
        raw_json_str = json.dumps(tool_logs, indent=2)
    except Exception as exc:
        answer = (
            "I ran into an issue reaching the support backend.\n\n"
            f"**Details:** `{exc}`\n\n"
            "Please verify that `python -m server.mcp_server` is running and `GROQ_API_KEY` is set in `.env`."
        )
        inspector_md = f"### Error\n`{exc}`"
        raw_json_str = json.dumps({"error": str(exc)}, indent=2)

    final_history = prior_history + [
        {"role": "user", "content": user_msg},
        {"role": "assistant", "content": answer},
    ]
    yield "", final_history, inspector_md, raw_json_str


def clear_conversation():
    return (
        [],
        "### Live MCP Telemetry\n*Chat reset. Pick a scenario or type a message to begin.*",
        "[]",
    )


initial_model = (
    agent_mod.GROQ_MODEL
    if agent_mod.GROQ_MODEL in GROQ_MODEL_CHOICES
    else GROQ_MODEL_CHOICES[0]
)

with gr.Blocks(title="SupportPulse MCP", css=CUSTOM_CSS, theme=gr.themes.Soft()) as demo:
    with gr.Column(elem_id="sp-header"):
        gr.Markdown("# SupportPulse MCP — Agentic Customer Support Copilot")
        gr.Markdown(
            "Protocol-decoupled support assistant using **FastMCP**, **ChromaDB Policy RAG**, "
            "**67,675 Flipkart Order Records**, and **Groq**."
        )
        status_badges = gr.HTML(_render_badges(initial_model))

    with gr.Row(equal_height=False):
        with gr.Column(scale=7, elem_id="sp-chat-card"):
            with gr.Row():
                gr.Markdown("### Support Chat")
                model_dropdown = gr.Dropdown(
                    choices=GROQ_MODEL_CHOICES,
                    value=initial_model,
                    label="Active Groq Model",
                    scale=1,
                )

            chatbot = gr.Chatbot(
                height=440,
                show_label=False,
                placeholder=(
                    "**Hi there! I'm SupportPulse.**\n\n"
                    "Ask me about an order ID, refund eligibility, or human escalation—"
                    "or try one of the quick demo buttons below."
                ),
            )

            with gr.Row():
                msg_box = gr.Textbox(
                    placeholder="Ask about an order ID, refund policy, or escalation...",
                    show_label=False,
                    scale=8,
                    container=False,
                )
                send_btn = gr.Button("Send", elem_id="sp-send-btn", scale=1)
                clear_btn = gr.Button("New Chat", variant="secondary", scale=1)

            gr.HTML("<div class='sp-section-label'>Quick Reply Actions (Human Follow-Ups)</div>")
            with gr.Row():
                fu_escalate = gr.Button("Escalate to Human", size="sm")
                fu_policy = gr.Button("30-Day & Electronics Rules", size="sm")
                fu_thanks = gr.Button("Thanks, That's All", size="sm")

            gr.HTML("<div class='sp-section-label'>Sample Flipkart Order Scenarios</div>")
            with gr.Row():
                ex1_btn = gr.Button("Electronics Order (>30d)", size="sm")
                ex2_btn = gr.Button("Missing Order Date", size="sm")
                ex3_btn = gr.Button("Low-CSAT Escalation", size="sm")

        with gr.Column(scale=5, elem_id="sp-inspector-card"):
            with gr.Tabs():
                with gr.Tab("Tool & Citation Inspector"):
                    inspector_md = gr.Markdown(_format_inspector_markdown([]))
                with gr.Tab("Raw JSON Trace"):
                    raw_json_box = gr.Code(
                        label="MCP Tool Execution Log",
                        language="json",
                        value="[]",
                        lines=21,
                    )

    model_dropdown.change(
        fn=_render_badges,
        inputs=[model_dropdown],
        outputs=[status_badges],
    )

    send_btn.click(
        stream_chat_response,
        inputs=[msg_box, chatbot, model_dropdown],
        outputs=[msg_box, chatbot, inspector_md, raw_json_box],
    )
    msg_box.submit(
        stream_chat_response,
        inputs=[msg_box, chatbot, model_dropdown],
        outputs=[msg_box, chatbot, inspector_md, raw_json_box],
    )
    clear_btn.click(
        clear_conversation,
        inputs=[],
        outputs=[chatbot, inspector_md, raw_json_box],
    )

    # Human follow-up buttons
    fu_escalate.click(
        lambda: "Yes, please escalate this to a human specialist and give me a ticket ID.",
        outputs=[msg_box],
    ).then(
        stream_chat_response,
        inputs=[msg_box, chatbot, model_dropdown],
        outputs=[msg_box, chatbot, inspector_md, raw_json_box],
    )

    fu_policy.click(
        lambda: "Can you summarize the standard 30-day return window and electronics refund policy?",
        outputs=[msg_box],
    ).then(
        stream_chat_response,
        inputs=[msg_box, chatbot, model_dropdown],
        outputs=[msg_box, chatbot, inspector_md, raw_json_box],
    )

    fu_thanks.click(
        lambda: "Thank you for the help!",
        outputs=[msg_box],
    ).then(
        stream_chat_response,
        inputs=[msg_box, chatbot, model_dropdown],
        outputs=[msg_box, chatbot, inspector_md, raw_json_box],
    )

    # Sample Flipkart order scenarios
    ex1_btn.click(
        lambda: "Can you check the status and refund eligibility for order 0000a850-ca65-4eb1-ace1-9e34d5d1637a?",
        outputs=[msg_box],
    ).then(
        stream_chat_response,
        inputs=[msg_box, chatbot, model_dropdown],
        outputs=[msg_box, chatbot, inspector_md, raw_json_box],
    )

    ex2_btn.click(
        lambda: "Is order 00014938-9dd7-4e15-a881-f4b1f1db30aa eligible for a refund?",
        outputs=[msg_box],
    ).then(
        stream_chat_response,
        inputs=[msg_box, chatbot, model_dropdown],
        outputs=[msg_box, chatbot, inspector_md, raw_json_box],
    )

    ex3_btn.click(
        lambda: (
            "I already had a terrible experience with order 000390c7-7865-42f3-93d9-d61499f82bd8 "
            "and still have not received help. Please escalate this to a human specialist."
        ),
        outputs=[msg_box],
    ).then(
        stream_chat_response,
        inputs=[msg_box, chatbot, model_dropdown],
        outputs=[msg_box, chatbot, inspector_md, raw_json_box],
    )


if __name__ == "__main__":
    demo.launch()