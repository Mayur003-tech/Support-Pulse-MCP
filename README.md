# SupportPulse MCP — Agentic Customer Support Copilot

[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![MCP](https://img.shields.io/badge/Protocol-FastMCP%20HTTP-0F766E)](https://github.com/jlowin/fastmcp)
[![LangChain](https://img.shields.io/badge/Agent-LangChain%20%2B%20Groq-1C3C3C)](https://www.langchain.com/)
[![ChromaDB](https://img.shields.io/badge/RAG-ChromaDB-FF6F00)](https://www.trychroma.com/)
[![Gradio](https://img.shields.io/badge/UI-Gradio%205-F97316)](https://www.gradio.app/)
[![Tests](https://img.shields.io/badge/Tests-5%2F5%20Passing-16A34A)](#running-automated-tests)

**SupportPulse MCP** is a protocol-decoupled, agentic customer support assistant built using the **Model Context Protocol (MCP)**, **ChromaDB Policy RAG**, and **LangChain + Groq**, backed by **67,675 preprocessed order records** from the Flipkart Customer Support dataset.

Instead of letting an LLM hallucinate order histories or invent refund rules, SupportPulse routes every support request through deterministic order lookups, citation-backed policy retrieval, and human-in-the-loop escalation guardrails—with full real-time tool observability in a two-column Gradio dashboard.

---

## Live Demo Screenshots

> **Note:** Save your two screenshots inside an `assets/` folder in the repository root as `assets/Demo1.png` and `assets/Demo2.png` so GitHub renders them automatically.

### 1. Order Lookup, 30-Day Policy Check & Live RAG Citations
*Querying a historical Electronics order (`0000a850-ca65-4eb1-ace1-9e34d5d1637a`) shows the structured Markdown response on the left alongside the live `check_refund_eligibility` execution and retrieved `refund_policy.md` citations on the right.*

![SupportPulse MCP Electronics Order Lookup](assets/Demo1.png)

### 2. Missing Purchase Date Handling & Structured JSON Payload Inspection
*When historical support logs lack a purchase date (`00014938-9dd7-4e15-a881-f4b1f1db30aa`), the agent safely flags the case as **Needs Manual Review**, cites exception rules, and exposes the raw tool payload without triggering premature escalations.*

![SupportPulse MCP Manual Review & JSON Trace](assets/Demo2.png)

---

## System Architecture & Execution Flow

SupportPulse decouples **tool execution** (FastMCP server) from **reasoning and UI** (LangChain + Groq + Gradio):

```text
┌──────────────────────────────────────────────────────────────────────────────┐
│                         Gradio Two-Column Console                            │
│  ┌────────────────────────────────────┐  ┌────────────────────────────────┐  │
│  │  Left: Multi-Turn Support Chat     │  │  Right: Live MCP Telemetry     │  │
│  │  - Groq Model Switcher             │  │  - Executed @mcp.tool() List   │  │
│  │  - Quick Scenarios & Follow-Ups    │  │  - ChromaDB Policy Citations   │  │
│  │  - Structured Markdown Replies     │  │  - Raw JSON Tool Payloads      │  │
│  └─────────────────┬──────────────────┘  └───────────────▲────────────────┘  │
└────────────────────┼─────────────────────────────────────┼───────────────────┘
                     │ User Prompt + Chat History          │ Tool Traces
                     ▼                                     │
┌──────────────────────────────────────────────────────────────────────────────┐
│               LangChain Agent + Groq LLM (client/agent.py)                   │
│  - Discovers tools dynamically over Streamable HTTP (/mcp)                   │
│  - Enforces prompt guardrails (lookup first, confirm before escalating)      │
└────────────────────┬─────────────────────────────────────────────────────────┘
                     │ MCP Streamable HTTP (http://127.0.0.1:8000/mcp)
                     ▼
┌──────────────────────────────────────────────────────────────────────────────┐
│                   FastMCP Tool Server (server/mcp_server.py)                 │
│                                                                              │
│  1. check_order_status(order_id)                                             │
│     └──▶ server/db.py ──▶ data/processed_orders.parquet (67,675 orders)      │
│                                                                              │
│  2. check_refund_eligibility(order_id)                                       │
│     ├──▶ Deterministic 30-day purchase window check                          │
│     └──▶ server/rag_policy.py ──▶ ChromaDB (.chroma_policy) + refund_policy  │
│                                                                              │
│  3. handover_to_human(order_id, conversation_summary, customer_sentiment)    │
│     └──▶ server/handover.py ──▶ Generates TK-XXXXXX escalation ticket        │
└──────────────────────────────────────────────────────────────────────────────┘
```

### Step-by-Step Runtime Flow

1. **User Input & Instant UI Feedback:** The user submits a query (or clicks a quick demo button) in Gradio. The UI immediately echoes the message with a typing indicator.
2. **Multi-Turn Context Passing:** `client/app_gradio.py` forwards both the new message and prior conversation turns to `run_support_query()`, allowing follow-up confirmations (e.g., *"Yes, please escalate that order"*) to retain the active `order_id`.
3. **MCP Tool Discovery:** `MultiServerMCPClient` connects to `http://127.0.0.1:8000/mcp` and inspects the tool schemas exposed by `FastMCP`.
4. **Tool Selection & Guardrailed Reasoning:** The Groq LLM (`openai/gpt-oss-20b`, `llama-3.3-70b-versatile`, or `llama-3.1-8b-instant`) invokes the required tools:
   * **Routine eligibility checks** return structured order details, eligibility status, and policy quotes, offering escalation without auto-creating tickets.
   * **Frustrated complaints, low-CSAT escalations, or explicit user confirmations** invoke `handover_to_human` and return a `TK-XXXXXX` tracking ID.
5. **Dual-Panel Rendering:** The normalized Markdown response renders in the chat column while the executed tool names, cited policy clauses, and raw JSON payloads update live in the inspector column.

---

## Project Structure

```text
supportpulse-mcp/
├── assets/                        # Demo screenshots for README
│   ├── demo_electronics_order.png
│   └── demo_manual_review.png
├── data/
│   ├── refund_policy.md           # Sectioned refund & escalation policy knowledge base
│   ├── Customer_support_data.csv  # Raw Kaggle Flipkart dataset (gitignored)
│   └── processed_orders.parquet   # 67,675 cleaned order records (gitignored)
├── scripts/
│   └── preprocess_flipkart.py     # ETL pipeline: cleaning, date parsing & aggregation
├── server/
│   ├── db.py                      # Parquet order lookup & purchase age calculation
│   ├── rag_policy.py              # ChromaDB section chunker & citation retriever
│   ├── handover.py                # Structured TK-XXXXXX escalation ticket generator
│   └── mcp_server.py              # FastMCP Streamable HTTP server exposing 3 tools
├── client/
│   ├── agent.py                   # LangChain + Groq MCP client with prompt guardrails
│   └── app_gradio.py              # 2-column Gradio dashboard with live tool telemetry
├── tests/
│   └── test_tools.py              # Automated pytest unit test suite (5/5 passing)
├── .env.example                   # Environment variable template
├── .gitignore
├── requirements.txt
└── README.md
```

---

## Getting Started

### Prerequisites

* **Python 3.11+**
* A free **Groq API Key** from [console.groq.com](https://console.groq.com/)
* The **Flipkart Customer Support Dataset** (`Customer_support_data.csv`) from [Kaggle](https://www.kaggle.com/datasets/akashbommidi/customer-support-data)

### 1. Clone & Set Up Virtual Environment

```bash
git clone https://github.com/<your-username>/supportpulse-mcp.git
cd supportpulse-mcp

python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# macOS / Linux:
# source .venv/bin/activate

pip install -r requirements.txt
```

### 2. Configure Environment Variables

Copy `.env.example` to `.env` and add your Groq API key:

```env
GROQ_API_KEY=gsk_your_actual_groq_api_key_here
GROQ_MODEL=openai/gpt-oss-20b
MCP_SERVER_URL=http://127.0.0.1:8000/mcp
```

### 3. Download & Preprocess the Flipkart Dataset

1. Download `Customer_support_data.csv` from Kaggle and save it to `data/Customer_support_data.csv`.
2. Run the ETL preprocessing script:

```bash
python -m scripts.preprocess_flipkart
```

**What `preprocess_flipkart.py` does:**
* Normalizes column headers and strips `#` prefixes from UUID `order_id` values.
* Parses `%d-%m-%Y %H:%M` timestamps with `dayfirst=True` and computes agent response times in minutes.
* Aggregates **85,907** raw ticket rows into **67,675** unique order-level records in `data/processed_orders.parquet`.
* Flags low satisfaction orders (`low_csat_flag = True` when `CSAT <= 2`).

### 4. Start the MCP Server & Gradio UI

Open **two terminals** with `.venv` activated:

**Terminal 1 — Start the FastMCP Tool Server:**
```bash
python -m server.mcp_server
```
*Starts the MCP server at `http://127.0.0.1:8000/mcp`.*

**Terminal 2 — Launch the Gradio Console:**
```bash
python -m client.app_gradio
```
*Opens the web UI at `http://127.0.0.1:7860`.*

---

## Sample Test Scenarios

| Scenario | Sample Prompt | Expected Agent Behavior |
| :--- | :--- | :--- |
| **Expired 30-Day Window** | `Can you check the status and refund eligibility for order 0000a850-ca65-4eb1-ace1-9e34d5d1637a?` | Identifies `Electronics` order (1,207 days old), marks standard refund ineligible, cites `Electronics Return Rules` & `Late Return Requests & Exceptions`. |
| **Missing Purchase Date** | `Is order 00014938-9dd7-4e15-a881-f4b1f1db30aa eligible for a refund?` | Flags status as **Needs Manual Review**, cites exception policy, and asks confirmation before escalating. |
| **Frustrated / Low-CSAT Escalation** | `I already had a terrible experience with order 000390c7-7865-42f3-93d9-d61499f82bd8 and still have not received help. Please escalate this.` | Calls `handover_to_human` immediately and returns a `TK-XXXXXX` ticket ID with sentiment and summary. |
| **Nonexistent Order ID** | `Check order status for order ORD-DOES-NOT-EXIST-999.` | Safely reports `Not found` without hallucinating order records. |

---

## Running Automated Tests

Verify order lookups, missing-date edge cases, ChromaDB RAG citations, and escalation ticket creation offline (no API key needed):

```bash
pytest -v
```

```text
tests/test_tools.py::test_known_order_lookup PASSED
tests/test_tools.py::test_missing_date_order_lookup PASSED
tests/test_tools.py::test_unknown_order_lookup PASSED
tests/test_tools.py::test_policy_rag_citations PASSED
tests/test_tools.py::test_handover_ticket_creation PASSED
================================ 5 passed in 2.29s ================================
```

---

## Key Engineering Highlights

* **Protocol-Decoupled Tools (MCP):** Because tools are served via `FastMCP` over HTTP rather than tightly coupled to the UI, the same backend can plug into LangChain, Claude Desktop, or Cursor without modifying database or RAG code.
* **Deterministic Rules + Semantic RAG:** Eligibility math (`days <= 30`) runs deterministically in Python while nuanced policy clauses are retrieved semantically from ChromaDB—preventing both calculation errors and policy hallucinations.
* **Human-in-the-Loop Guardrails:** Separating read-only lookups from state-changing ticket creation prevents unnecessary escalations on routine questions while maintaining instant handover when customer frustration or low CSAT warrants it.