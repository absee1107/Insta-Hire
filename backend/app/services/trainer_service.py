"""Task 33: AI Interview Trainer, Teacher Mode, Practice Parser & Document Reviewer.

Generates comprehensive, structured, visual-ready study packs (infographic pipeline steps,
comparison tables, worked examples, pitfalls, Q&A, 4-week syllabus, rubric, and curated
official diagram/reference links) for any topic without inventing candidate experience.
"""

from __future__ import annotations

import ast
import json
import logging
import re
from pathlib import Path
from typing import Any

import httpx
from docx import Document as DocxDocument

from app.services.llm_client import LLMClient
from app.utils.paths import sanitize_segment
from app.utils.time_ist import format_ist, utc_now

logger = logging.getLogger(__name__)

ALLOWED_PRACTICE_EXTENSIONS = {".py", ".sql", ".ipynb", ".txt", ".docx", ".pdf", ".csv", ".json"}

OPTIMUM_USAGE_GUIDE: list[dict[str, Any]] = [
    {
        "phase": "Morning (5 min)",
        "steps": [
            "Upload your latest Master Resume if updated.",
            "Trigger the daily job search run and review Today's AI Briefing.",
        ],
    },
    {
        "phase": "Shortlist Review (10 min)",
        "steps": [
            "Open top matched roles (score >= 75) in Job Search.",
            "Verify recruiter email provenance (never accept guessed emails).",
        ],
    },
    {
        "phase": "Tailor & Draft (10 min)",
        "steps": [
            "Generate JD-scoped tailored resume + cover letter.",
            "Click Draft in Outlook, inspect recipient and attachments, then send manually.",
        ],
    },
    {
        "phase": "AI Trainer (20–30 min)",
        "steps": [
            "Generate a Teacher Mode syllabus + practice pack for your top 2 JD gap skills.",
            "Upload practice code or prep notes to Upload & Review for scored feedback.",
            "Complete 1 adaptive mock interview for your highest-priority role.",
        ],
    },
    {
        "phase": "Evening (5 min)",
        "steps": [
            "Update Tracker statuses and review 3/7/14-day follow-up reminders.",
        ],
    },
    {
        "phase": "Weekly",
        "steps": [
            "Check Weakness Heatmap, rebalance the 12-week curriculum, and review insights.",
        ],
    },
]

_CURATED_RESOURCES: dict[str, list[dict[str, str]]] = {
    "tokenization": [
        {
            "title": "OpenAI Interactive Tokenizer Playground",
            "url": "https://platform.openai.com/tokenizer",
            "kind": "Interactive Tool",
        },
        {
            "title": "Hugging Face Tokenizers Summary & Diagrams",
            "url": "https://huggingface.co/docs/transformers/tokenizer_summary",
            "kind": "Visual Guide",
        },
        {
            "title": "tiktoken (Fast BPE Tokenizer) GitHub",
            "url": "https://github.com/openai/tiktoken",
            "kind": "Reference Code",
        },
        {
            "title": "Google SentencePiece Architecture Docs",
            "url": "https://github.com/google/sentencepiece",
            "kind": "Architecture Docs",
        },
    ],
    "genai": [
        {
            "title": "Azure OpenAI Architecture & RAG Docs",
            "url": "https://learn.microsoft.com/en-us/azure/ai-services/openai/",
            "kind": "Architecture Guide",
        },
        {
            "title": "Google Gemini API Developer Guide",
            "url": "https://ai.google.dev/gemini-api/docs",
            "kind": "Official Docs",
        },
        {
            "title": "Databricks Generative AI Reference Architectures",
            "url": "https://docs.databricks.com/en/generative-ai/generative-ai.html",
            "kind": "Visual Reference",
        },
        {
            "title": "Hugging Face LLM Course (Visual Chapters)",
            "url": "https://huggingface.co/learn/nlp-course/chapter1/1",
            "kind": "Visual Course",
        },
    ],
    "sql": [
        {
            "title": "PostgreSQL Official Query & Indexing Docs",
            "url": "https://www.postgresql.org/docs/current/",
            "kind": "Official Docs",
        },
        {
            "title": "Databricks SQL Architecture Guide",
            "url": "https://docs.databricks.com/en/sql/index.html",
            "kind": "Reference Guide",
        },
        {
            "title": "Google BigQuery Performance Optimization",
            "url": "https://cloud.google.com/bigquery/docs/best-practices-performance-overview",
            "kind": "Best Practices",
        },
        {
            "title": "Use The Index, Luke (Visual SQL Indexing)",
            "url": "https://use-the-index-luke.com/",
            "kind": "Visual Guide",
        },
    ],
    "default": [
        {
            "title": "Google Cloud Architecture Center (Diagrams)",
            "url": "https://cloud.google.com/architecture",
            "kind": "Diagram Library",
        },
        {
            "title": "Microsoft Azure Architecture Center (Diagrams)",
            "url": "https://learn.microsoft.com/en-us/azure/architecture/",
            "kind": "Diagram Library",
        },
        {
            "title": "Databricks Lakehouse Reference Docs",
            "url": "https://docs.databricks.com/en/index.html",
            "kind": "Official Docs",
        },
    ],
}

_TOPIC_BLUEPRINTS: dict[str, dict[str, Any]] = {
    "tokenization": {
        "primer": (
            "Tokenization is the foundational step that converts raw human text into discrete integer "
            "IDs that an LLM can embed, attend over, and predict. Neural networks do not read characters "
            "or words directly — they operate on dense numerical vectors indexed by a fixed vocabulary "
            "table (commonly 32K to 200K tokens). Modern LLMs use subword tokenization (BPE, WordPiece, "
            "or SentencePiece/Unigram) to strike the optimal balance between vocabulary size, sequence "
            "length, and out-of-vocabulary (OOV) resilience.\n\n"
            "From a Solution Architect & Delivery Manager perspective, tokenization directly governs "
            "four production KPIs: (1) API cost (billed strictly per input/output token), (2) effective "
            "context window capacity (multilingual, JSON, and code consume far more tokens per character "
            "than plain English), (3) latency (self-attention scales with sequence length), and (4) output "
            "quality (poor subword splits degrade arithmetic, spelling, regex extraction, and Indic scripts).\n\n"
            "In enterprise GenAI systems on Azure OpenAI, GCP Vertex AI/Gemini, and Databricks, always "
            "measure exact token counts before chunking documents for RAG, enforcing guardrails, or "
            "estimating monthly cloud FinOps budgets."
        ),
        "infographic_steps": [
            {"step": "01", "title": "Raw Input", "detail": "\"GenAI costs $0.03!\"", "color": "#40189D"},
            {"step": "02", "title": "Normalization", "detail": "Unicode NFC, whitespace & case rules", "color": "#4E36E2"},
            {"step": "03", "title": "Pre-Tokenize", "detail": "Regex splits words, digits & punctuation", "color": "#45A5FF"},
            {"step": "04", "title": "Subword Merge", "detail": "BPE / WordPiece / Unigram vocab lookup", "color": "#1AC973"},
            {"step": "05", "title": "Token IDs", "detail": "[8673, 1894, 4921, 780, 0] -> Embeddings", "color": "#95D614"},
        ],
        "comparison_table": {
            "title": "Subword Tokenization Algorithms Compared",
            "headers": ["Algorithm", "Core Strategy", "Vocab Size", "Used By", "Key Trade-off"],
            "rows": [
                ["Byte-Pair Encoding (BPE)", "Bottom-up merge of most frequent byte/char pairs", "50K – 200K", "GPT-4o (tiktoken), Llama 3, Claude", "Zero UNK via byte fallback; digits can split awkwardly"],
                ["WordPiece", "Maximizes corpus likelihood when merging pairs", "30K – 120K", "BERT, DistilBERT, Electra", "Great for classification; marks continuations with ##"],
                ["SentencePiece (Unigram)", "Top-down probabilistic pruning from large seed vocab", "32K – 256K", "Gemini, T5, Mistral, XLM-R", "Language-agnostic (no whitespace assumption); strong multilingual"],
                ["Character / Byte-level", "Single bytes (0–255) with no merge table", "256", "ByT5, experimental models", "Perfect spelling & OOV; 4x–6x longer sequences & cost"],
            ],
        },
        "examples": [
            {
                "title": "Worked Example 1: Subword Splitting & Token Count Estimation",
                "language": "text",
                "code": (
                    "Input:  \"Tokenization reduces out-of-vocabulary errors by 100%!\"\n"
                    "Split:  [\"Token\", \"ization\", \" reduces\", \" out\", \"-of\", \"-voc\", \"abulary\", \" errors\", \" by\", \" 100\", \"%\", \"!\"]\n"
                    "Count:  ~12 tokens for 53 characters (~4.4 chars/token in English)\n\n"
                    "Rule of Thumb for Architects:\n"
                    "  • Plain English prose : ~1 token ≈ 4 chars (≈ 0.75 words)\n"
                    "  • JSON / Logs / Code  : ~1 token ≈ 2.2 – 3.0 chars (30–50% more costly!)\n"
                    "  • Hindi / Indic text  : ~1.5x – 3x more tokens on older GPT-3.5 vocabs"
                ),
                "explanation": "Leading spaces are often encoded as part of the token (e.g. ' reduces'). Numbers and rare suffixes split into multiple tokens, directly affecting arithmetic accuracy and billing.",
            },
            {
                "title": "Worked Example 2: Exact Token Counting & Budget Guardrail in Python",
                "language": "python",
                "code": (
                    "import tiktoken\n\n"
                    "def estimate_cost_usd(text: str, model: str = \"gpt-4o\", rate_per_1m: float = 2.50) -> dict:\n"
                    "    \"\"\"Measure exact BPE tokens before calling an LLM API.\"\"\"\n"
                    "    enc = tiktoken.encoding_for_model(model)\n"
                    "    token_ids = enc.encode(text)\n"
                    "    tokens = len(token_ids)\n"
                    "    return {\n"
                    "        \"tokens\": tokens,\n"
                    "        \"est_input_cost_usd\": round((tokens / 1_000_000) * rate_per_1m, 6),\n"
                    "        \"preview_pieces\": [enc.decode([tid]) for tid in token_ids[:8]],\n"
                    "    }\n\n"
                    "# RAG chunking rule: chunk by TOKEN count (e.g., 400–600 tokens, 15% overlap),\n"
                    "# never by character length, to stay strictly inside embedding model limits."
                ),
                "explanation": "Counting tokens up front prevents 400 context-length errors, enforces per-user rate budgets, and guarantees predictable FinOps forecasting.",
            },
            {
                "title": "Worked Example 3: Enterprise Cost Formula (100K Tickets/Month)",
                "language": "text",
                "code": (
                    "Avg prompt (system + RAG chunks + ticket): 1,800 input tokens\n"
                    "Avg completion (structured JSON summary):    250 output tokens\n"
                    "Monthly Input  = 100,000 × 1,800 = 180M tokens  × $2.50/1M = $450/mo\n"
                    "Monthly Output = 100,000 ×   250 =  25M tokens  × $10.0/1M = $250/mo\n"
                    "Total = $700/mo  |  Tip: Prompt Caching cuts repeated system/RAG tokens by ~50–80%!"
                ),
                "explanation": "Output tokens typically cost 3×–4× more than input tokens. Compressing verbose JSON schemas and enabling prefix caching delivers instant ROI.",
            },
        ],
        "pitfalls": [
            "Character-based RAG chunking breaks token limits for code, stack traces, and non-English documents.",
            "Special tokens (<|endoftext|>, <|im_start|>) inside untrusted user text can cause prompt injection if not escaped/stripped.",
            "Tokenization explains classic LLM glitches like counting 'r's in 'strawberry' or misaligned multi-digit arithmetic.",
            "Switching model families (e.g., GPT-4o → Gemini → Llama 3) changes vocab size and invalidates hardcoded token budgets.",
        ],
        "qa_list": [
            {
                "difficulty": "Easy",
                "question": "What is tokenization and why don't LLMs operate directly on raw words or characters?",
                "model_answer": "Word-level vocabs explode in size and fail on unseen words/typos (OOV). Character-level sequences are 4–6× longer, raising quadratic attention cost. Subword tokenization keeps a compact vocab (32K–200K) while representing any word cleanly via reusable pieces.",
            },
            {
                "difficulty": "Easy",
                "question": "How do you estimate tokens for cloud cost planning before production rollout?",
                "model_answer": "Use the target model's real tokenizer (e.g., tiktoken / Vertex countTokens API) on a representative sample of actual prompts, JSON payloads, and completions — never rely on naive word counts.",
            },
            {
                "difficulty": "Medium",
                "question": "Compare BPE, WordPiece, and SentencePiece (Unigram).",
                "model_answer": "BPE merges the most frequent symbol pairs bottom-up (GPT/Llama). WordPiece selects merges maximizing language-model likelihood (BERT). SentencePiece/Unigram treats input as a raw character stream including spaces and prunes top-down probabilistically (Gemini/T5/Mistral), excelling on multilingual text.",
            },
            {
                "difficulty": "Medium",
                "question": "Why does tokenization matter directly when architecting a RAG pipeline?",
                "model_answer": "Embedding models have strict max token caps (e.g., 512–8,192). Chunking by token count with overlap avoids silent truncation, preserves semantic boundaries, and keeps retrieval context inside the LLM's sweet spot for latency and cost.",
            },
            {
                "difficulty": "Hard",
                "question": "How does tokenization affect multilingual/Indic-language GenAI apps in India?",
                "model_answer": "English-centric tokenizers split Devanagari/Tamil/Telugu into many byte-level tokens (2–3× token fertility penalty), cutting effective context window and multiplying API cost. Selecting models with larger multilingual vocabs (e.g., Gemini, GPT-4o o200k_base) materially reduces cost and latency.",
            },
            {
                "difficulty": "Hard",
                "question": "What security risk relates to special tokens during tokenization?",
                "model_answer": "Control tokens like <|im_start|> or role delimiters injected in untrusted documents/emails can trick the chat template parser. Always pass raw text strictly through the SDK's structured role messages and disable special-token parsing on untrusted payloads.",
            },
        ],
    }
}


def validate_resource_urls(resources: list[dict[str, str]], *, check_live: bool = False) -> list[dict[str, Any]]:
    """Validate URLs cleanly without failing offline runs."""
    out: list[dict[str, Any]] = []
    for item in resources[:4]:
        url = str(item.get("url") or "").strip()
        title = str(item.get("title") or url).strip()
        kind = str(item.get("kind") or "Reference").strip()
        status_code: int | None = None
        verified = False
        if check_live and url.startswith(("https://", "http://")):
            try:
                with httpx.Client(timeout=4.0, follow_redirects=True) as client:
                    resp = client.head(url)
                    if resp.status_code == 405:
                        resp = client.get(url)
                    status_code = resp.status_code
                    verified = resp.status_code == 200
            except Exception:
                verified = False
        out.append({"title": title, "url": url, "kind": kind, "status_code": status_code, "verified": verified})
    return out


def _pick_resources(topic: str) -> list[dict[str, str]]:
    low = topic.lower()
    if "tokeniz" in low or "bpe" in low or "tiktoken" in low or "sentencepiece" in low:
        return _CURATED_RESOURCES["tokenization"]
    if any(k in low for k in ("genai", "llm", "rag", "prompt", "agent", "openai", "gemini", "embedding")):
        return _CURATED_RESOURCES["genai"]
    if any(k in low for k in ("sql", "query", "warehouse", "bigquery", "dbt", "analytics")):
        return _CURATED_RESOURCES["sql"]
    return _CURATED_RESOURCES["default"]


def _match_blueprint(topic: str) -> dict[str, Any] | None:
    low = topic.lower()
    if "tokeniz" in low or "bpe" in low or "tiktoken" in low or "sentencepiece" in low:
        return _TOPIC_BLUEPRINTS["tokenization"]
    return None


def _try_llm_json_enrichment(
    *,
    topic: str,
    role: str,
    skill_level: str,
    jd_text: str,
    gemini: LLMClient | None,
) -> dict[str, Any] | None:
    """Optionally enrich any topic with structured LLM JSON (safe fallback on error)."""
    if gemini is None or not gemini.is_configured:
        return None
    sys_prompt = (
        "You are a principal technical trainer with 15+ years teaching GenAI, Data Analytics, "
        "Cloud Architecture (Azure/GCP), Databricks, SQL, Power BI, and Delivery Management. "
        "Return ONLY valid JSON with keys: primer (string, 250-400 words), "
        "infographic_steps (array of 5 objects: {step, title, detail, color}), "
        "comparison_table ({title, headers, rows}), "
        "examples (array of 2 objects: {title, language, code, explanation}), "
        "pitfalls (array of 4 strings), "
        "qa_list (array of 6 objects: {difficulty, question, model_answer}). "
        "Never invent experience for the candidate."
    )
    user_prompt = (
        f"Topic: {topic}\nTarget Role: {role}\nSkill Level: {skill_level}\n"
        + (f"JD Context:\n{jd_text[:900]}\n" if jd_text.strip() else "")
        + "Use vibrant colors from ['#40189D','#4E36E2','#45A5FF','#1AC973','#95D614'] for infographic_steps."
    )
    raw = gemini.generate(sys_prompt, user_prompt)
    if not raw:
        return None
    cleaned = raw.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", cleaned, flags=re.IGNORECASE | re.DOTALL)
    try:
        parsed = json.loads(cleaned)
        if isinstance(parsed, dict) and parsed.get("primer"):
            return parsed
    except Exception:
        logger.debug("LLM JSON enrichment parse failed for topic=%s; using structured builder.", topic)
    return None


def build_teacher_module(
    *,
    topic: str,
    role: str,
    skill_level: str,
    jd_text: str = "",
    gemini: LLMClient | None = None,
    check_urls: bool = False,
) -> dict[str, Any]:
    """Generate a comprehensive, visual-ready Teacher Mode study module for any topic."""
    clean_topic = topic.strip()
    clean_role = role.strip() or "GenAI Solution Architect / Delivery Manager"
    blueprint = _match_blueprint(clean_topic)
    llm_data = _try_llm_json_enrichment(
        topic=clean_topic,
        role=clean_role,
        skill_level=skill_level,
        jd_text=jd_text,
        gemini=gemini,
    )

    if blueprint is not None:
        primer = str((llm_data or {}).get("primer") or blueprint["primer"])
        infographic_steps = blueprint["infographic_steps"]
        comparison_table = blueprint["comparison_table"]
        examples = blueprint["examples"]
        pitfalls = blueprint["pitfalls"]
        qa_list = blueprint["qa_list"]
    elif llm_data is not None:
        primer = str(llm_data.get("primer"))
        infographic_steps = llm_data.get("infographic_steps") or [
            {"step": "01", "title": "Inputs", "detail": f"Define contracts for {clean_topic}", "color": "#40189D"},
            {"step": "02", "title": "Core Logic", "detail": "Apply core algorithm / rules", "color": "#4E36E2"},
            {"step": "03", "title": "Validation", "detail": "Guardrails & quality checks", "color": "#45A5FF"},
            {"step": "04", "title": "Integration", "detail": "Azure / GCP / Databricks", "color": "#1AC973"},
            {"step": "05", "title": "Monitor", "detail": "Latency, cost & accuracy KPIs", "color": "#95D614"},
        ]
        comparison_table = llm_data.get("comparison_table") or {
            "title": f"{clean_topic}: Approach Trade-offs",
            "headers": ["Approach", "Best For", "Latency / Cost", "Key Risk"],
            "rows": [
                ["Managed / Cloud Native", "Fast enterprise rollout", "Predictable OpEx", "Vendor lock-in"],
                ["Open-Source / Custom", "Full control & customization", "Higher engineering cost", "Maintenance overhead"],
                ["Hybrid Reference", "Regulated production workloads", "Balanced", "Integration complexity"],
            ],
        }
        examples = llm_data.get("examples") or []
        pitfalls = llm_data.get("pitfalls") or []
        qa_list = llm_data.get("qa_list") or []
    else:
        primer = (
            f"{clean_topic} is a critical capability for a {clean_role} operating across modern "
            "enterprise stacks (GenAI, Azure OpenAI, GCP, Databricks, SQL, Power BI, Alteryx, and SAS). "
            f"At the {skill_level} level, focus first on the business and architectural problem "
            f"{clean_topic} solves, the concrete trade-offs between latency, cost, accuracy, and "
            "governance, and how success is measured in production.\n\n"
            "When presenting this topic in architecture or delivery interviews, structure your answer "
            "around five pillars: (1) problem statement & constraints, (2) end-to-end data/control flow, "
            "(3) failure modes & fallbacks, (4) security/compliance guardrails, and (5) measurable KPIs "
            "and FinOps cost controls. Always distinguish proven hands-on delivery from conceptual "
            "knowledge — never fabricate prior experience."
        )
        infographic_steps = [
            {"step": "01", "title": "Requirements", "detail": f"Scope, SLAs & KPIs for {clean_topic}", "color": "#40189D"},
            {"step": "02", "title": "Ingestion / Input", "detail": "Schema validation & sanitization", "color": "#4E36E2"},
            {"step": "03", "title": "Core Engine", "detail": f"Apply {clean_topic} pattern", "color": "#45A5FF"},
            {"step": "04", "title": "Guardrails", "detail": "RBAC, tests & fallback handling", "color": "#1AC973"},
            {"step": "05", "title": "Observe & Tune", "detail": "Cost, latency & quality metrics", "color": "#95D614"},
        ]
        comparison_table = {
            "title": f"{clean_topic}: Implementation Options Compared",
            "headers": ["Option", "Complexity", "Cost Profile", "Best Fit", "Trade-off"],
            "rows": [
                ["Baseline / Managed", "Low", "Pay-per-use", "Rapid MVP & smaller teams", "Less low-level control"],
                ["Standard Enterprise", "Medium", "Balanced", "Production Azure/GCP/Databricks", "Requires governance setup"],
                ["Custom Optimized", "High", "Upfront build, low unit cost", "High-scale / strict SLA", "Higher ongoing maintenance"],
            ],
        }
        examples = [
            {
                "title": f"Worked Design Memo Template: {clean_topic}",
                "language": "text",
                "code": (
                    f"1. Problem:   Why does the team need {clean_topic}?\n"
                    "2. Inputs:    Data shape, volume, freshness, sensitivity (PII?)\n"
                    "3. Flow:      Validate -> Process -> Store -> Serve -> Audit\n"
                    "4. Fallback:  What happens on timeout, bad input, or API 429/503?\n"
                    "5. KPIs:      p95 latency, error rate, cost/1K ops, business impact"
                ),
                "explanation": "Use this 5-line structure in whiteboard or system-design interviews to stay structured and executive-ready.",
            },
            {
                "title": f"Safe Wrapper Pattern in Python for {clean_topic}",
                "language": "python",
                "code": (
                    "import logging\n\n"
                    "def execute_with_guardrail(payload: dict) -> dict:\n"
                    "    \"\"\"Validate input, run core logic, and fail safely.\"\"\"\n"
                    "    if not payload:\n"
                    "        raise ValueError(\"Payload cannot be empty\")\n"
                    "    try:\n"
                    f"        # Core {clean_topic} execution step\n"
                    "        return {\"status\": \"ok\", \"result\": payload}\n"
                    "    except Exception as exc:\n"
                    "        logging.warning(\"Fallback triggered: %s\", exc)\n"
                    "        return {\"status\": \"needs_manual_review\", \"error\": str(exc)}"
                ),
                "explanation": "Interviewers value defensive contracts, structured logging, and explicit manual-review fallbacks.",
            },
        ]
        pitfalls = [
            f"Jumping into {clean_topic} implementation details before clarifying scale, latency, and cost constraints.",
            "Omitting failure recovery (retries, timeouts, circuit breakers, or human escalation paths).",
            "Forgetting security boundaries (RBAC, secret management, PII handling, immutable audit logs).",
            "Quoting unverified metrics — always anchor examples in real measurable outcomes.",
        ]
        qa_list = [
            {
                "difficulty": "Easy",
                "question": f"What core problem does {clean_topic} solve in a production {clean_role} environment?",
                "model_answer": f"Define the bottleneck, describe the input/output contract for {clean_topic}, and highlight one measurable quality or cost KPI.",
            },
            {
                "difficulty": "Easy",
                "question": f"When would you choose NOT to introduce {clean_topic}?",
                "model_answer": "Avoid over-engineering when a deterministic SQL/rule-based workflow meets accuracy, latency, and audit requirements at lower cost.",
            },
            {
                "difficulty": "Medium",
                "question": f"How would you design observability and failure handling for {clean_topic}?",
                "model_answer": "Track latency p50/p95, error rates, input drift, and retry/circuit-breaker fallbacks with clear escalation to manual review.",
            },
            {
                "difficulty": "Medium",
                "question": f"How does {clean_topic} integrate cleanly with Azure OpenAI / GCP / Databricks pipelines?",
                "model_answer": "Use decoupled API or event contracts, versioned configurations, idempotent retries, and least-privilege service accounts.",
            },
            {
                "difficulty": "Hard",
                "question": f"Walk through scaling {clean_topic} 10x while keeping cost and reliability under control.",
                "model_answer": "Discuss caching, batching, horizontal worker isolation, rate limits, fallback tiers, and cost-per-request budget alerts.",
            },
            {
                "difficulty": "Hard",
                "question": f"What security and compliance guardrails are mandatory before releasing {clean_topic}?",
                "model_answer": "Enforce PII redaction, RBAC, prompt/input validation, immutable audit trails, and human-in-the-loop approval for high-impact actions.",
            },
        ]

    patterns = [
        f"Reference Pattern 1 (Azure/GCP): Pair {clean_topic} with managed identity, secret vaults, and structured audit logging.",
        f"Reference Pattern 2 (Databricks/SQL): Separate raw/bronze ingestion from curated gold serving layers before exposing {clean_topic}.",
        f"Reference Pattern 3 (GenAI/BI Governance): Enforce schema validation, deterministic fallback, and measurable SLAs for {clean_topic}.",
    ]
    syllabus = [
        {"week": 1, "theme": f"Fundamentals & Problem Framing ({clean_topic})", "outcome": "Explain core architecture, trade-offs, and KPIs clearly."},
        {"week": 2, "theme": "Production Patterns on Azure/GCP/Databricks", "outcome": "Design a fault-tolerant, testable integration diagram."},
        {"week": 3, "theme": "Evaluation, Cost & Governance", "outcome": "Define automated quality checks, fallbacks, and security controls."},
        {"week": 4, "theme": "Interview Synthesis & Mock Defense", "outcome": "Deliver concise 2-minute executive and deep-dive technical answers."},
    ]
    resources = validate_resource_urls(_pick_resources(clean_topic), check_live=check_urls)

    return {
        "topic": clean_topic,
        "role": clean_role,
        "skill_level": skill_level,
        "learning_objective": f"Master {clean_topic} at {skill_level} depth for {clean_role} technical and architecture interviews.",
        "primer": primer,
        "infographic_steps": infographic_steps,
        "comparison_table": comparison_table,
        "examples": examples,
        "pitfalls": pitfalls,
        "patterns": patterns,
        "qa_list": qa_list,
        "mini_exercise": (
            f"1-Hour Hands-On Lab: Build a minimal prototype or design memo applying {clean_topic} "
            "with (a) input validation, (b) structured logging, (c) one failure fallback, and (d) "
            "a 3-bullet KPI summary. Upload your file to 'Upload & Review' for scored feedback."
        ),
        "syllabus": syllabus,
        "rubric": [
            "Clarity & structure (25%)",
            "Correctness & edge-case handling (25%)",
            "Scalability, cost & security trade-offs (25%)",
            "Interview relevance & concise delivery (25%)",
        ],
        "resources": resources,
    }


def write_training_docx_packs(data_dir: Path, module: dict[str, Any]) -> tuple[Path, Path]:
    """Write TrainingSyllabus_{Topic}.docx and PracticePack_{Topic}.docx under data/Training/."""
    slug = sanitize_segment(module["topic"], max_length=38)
    out_dir = data_dir / "Training" / slug
    out_dir.mkdir(parents=True, exist_ok=True)

    syllabus_path = out_dir / f"TrainingSyllabus_{slug}.docx"
    sdoc = DocxDocument()
    sdoc.add_heading(f"Training Syllabus: {module['topic']}", level=0)
    sdoc.add_paragraph(f"Target Role: {module['role']} | Level: {module['skill_level']}")
    sdoc.add_heading("Learning Objective", level=1)
    sdoc.add_paragraph(module["learning_objective"])
    sdoc.add_heading("Concept Primer", level=1)
    sdoc.add_paragraph(module["primer"])

    if module.get("infographic_steps"):
        sdoc.add_heading("Visual Architecture Flow", level=1)
        flow_line = "  ->  ".join(f"[{s['step']} {s['title']}]" for s in module["infographic_steps"])
        sdoc.add_paragraph(flow_line)
        for s in module["infographic_steps"]:
            sdoc.add_paragraph(f"{s['step']}. {s['title']}: {s['detail']}", style="List Bullet")

    comp = module.get("comparison_table")
    if comp and comp.get("headers") and comp.get("rows"):
        sdoc.add_heading(comp.get("title") or "Comparison Table", level=1)
        headers = comp["headers"]
        rows = comp["rows"]
        table = sdoc.add_table(rows=1 + len(rows), cols=len(headers))
        for ci, h in enumerate(headers):
            table.cell(0, ci).text = str(h)
        for ri, row in enumerate(rows, 1):
            for ci, val in enumerate(row[: len(headers)]):
                table.cell(ri, ci).text = str(val)

    if module.get("examples"):
        sdoc.add_heading("Worked Examples", level=1)
        for ex in module["examples"]:
            sdoc.add_heading(str(ex.get("title") or "Example"), level=2)
            sdoc.add_paragraph(str(ex.get("code") or ""))
            if ex.get("explanation"):
                sdoc.add_paragraph(f"Takeaway: {ex['explanation']}")

    if module.get("pitfalls"):
        sdoc.add_heading("Common Pitfalls & Interview Gotchas", level=1)
        for pf in module["pitfalls"]:
            sdoc.add_paragraph(str(pf), style="List Bullet")

    sdoc.add_heading("Week-by-Week Syllabus", level=1)
    for wk in module["syllabus"]:
        sdoc.add_paragraph(f"Week {wk['week']}: {wk['theme']} — {wk['outcome']}", style="List Bullet")
    sdoc.add_heading("Stack Reference Patterns", level=1)
    for pat in module["patterns"]:
        sdoc.add_paragraph(pat, style="List Bullet")
    sdoc.add_heading("Assessment Rubric", level=1)
    for rb in module["rubric"]:
        sdoc.add_paragraph(rb, style="List Bullet")
    sdoc.add_heading("Cited Resources & Visual References", level=1)
    for res in module["resources"]:
        flag = " (HTTP 200 verified)" if res.get("verified") else ""
        sdoc.add_paragraph(f"{res['title']}: {res['url']}{flag}", style="List Bullet")
    sdoc.save(str(syllabus_path))

    practice_path = out_dir / f"PracticePack_{slug}.docx"
    pdoc = DocxDocument()
    pdoc.add_heading(f"Practice Pack: {module['topic']}", level=0)
    pdoc.add_paragraph(f"Target Role: {module['role']}")
    pdoc.add_heading("1-Hour Hands-On Assignment", level=1)
    pdoc.add_paragraph(module["mini_exercise"])
    pdoc.add_heading("Interview Questions & Model Answers", level=1)
    for idx, qa in enumerate(module["qa_list"], 1):
        pdoc.add_heading(f"Q{idx} [{qa['difficulty']}]: {qa['question']}", level=2)
        pdoc.add_paragraph(f"Model Answer: {qa['model_answer']}")
    pdoc.save(str(practice_path))

    return syllabus_path, practice_path


def parse_uploaded_practice_file(file_name: str, raw_bytes: bytes) -> tuple[str, str]:
    """Safely extract readable text from .py/.sql/.ipynb/.txt/.docx/.pdf/.csv/.json."""
    ext = Path(file_name).suffix.lower()
    if ext not in ALLOWED_PRACTICE_EXTENSIONS:
        raise ValueError(f"Unsupported file type '{ext}'. Allowed: {', '.join(sorted(ALLOWED_PRACTICE_EXTENSIONS))}")
    if not raw_bytes:
        return ext, ""

    if ext in {".py", ".sql", ".txt", ".csv"}:
        return ext, raw_bytes.decode("utf-8-sig", errors="replace")

    if ext == ".json":
        text = raw_bytes.decode("utf-8-sig", errors="replace")
        try:
            return ext, json.dumps(json.loads(text), indent=2)
        except Exception:
            return ext, text

    if ext == ".ipynb":
        try:
            nb = json.loads(raw_bytes.decode("utf-8-sig", errors="replace"))
            cells = nb.get("cells") or []
            parts: list[str] = []
            for cell in cells:
                src = cell.get("source") or []
                body = "".join(src) if isinstance(src, list) else str(src)
                if body.strip():
                    parts.append(f"[{cell.get('cell_type', 'code')}]\n{body}")
            return ext, "\n\n".join(parts)
        except Exception:
            return ext, raw_bytes.decode("utf-8-sig", errors="replace")

    if ext == ".docx":
        import io

        doc = DocxDocument(io.BytesIO(raw_bytes))
        return ext, "\n".join(p.text for p in doc.paragraphs if p.text.strip())

    if ext == ".pdf":
        import io
        from pypdf import PdfReader

        reader = PdfReader(io.BytesIO(raw_bytes))
        return ext, "\n".join((page.extract_text() or "") for page in reader.pages)

    return ext, ""


def evaluate_practice_or_document(
    *,
    file_name: str,
    file_type: str,
    content_text: str,
    review_type: str,
    topic: str = "",
    jd_text: str = "",
) -> tuple[float, str, dict[str, Any]]:
    """Deterministic, non-fabricating reviewer returning (score, status, findings_json)."""
    clean = content_text.strip()
    if len(clean) < 20:
        return (
            0.0,
            "Needs_Manual_Review",
            {
                "summary": "Uploaded file had insufficient readable content to evaluate reliably.",
                "correctness": ["File is empty or too short (< 20 chars)."],
                "readability": [],
                "performance": [],
                "interview_relevance": [],
                "missing_keywords": [],
                "weak_bullets": [],
                "likely_questions": [],
                "improvement_actions": [
                    "Upload a complete code snippet, SQL query, notebook, or prep note (>= 20 chars)."
                ],
            },
        )

    lower = clean.lower()
    correctness: list[str] = []
    readability: list[str] = []
    performance: list[str] = []
    relevance: list[str] = []
    missing_keywords: list[str] = []
    weak_bullets: list[str] = []
    likely_questions: list[str] = []
    score = 72.0

    if review_type == "jd_document_review":
        jd_tokens = sorted(
            {
                tok
                for tok in re.findall(r"\b[a-zA-Z][a-zA-Z0-9\+#\.-]{2,}\b", jd_text.lower())
                if tok
                in {
                    "python", "sql", "azure", "gcp", "databricks", "spark", "power", "bi",
                    "genai", "llm", "rag", "mlops", "docker", "kubernetes", "alteryx", "sas",
                    "snowflake", "bigquery", "fastapi", "airflow", "dbt", "openai", "gemini",
                    "delivery", "architecture", "leadership", "analytics", "governance",
                }
            }
        )
        matched = [t for t in jd_tokens if t in lower]
        missing_keywords = [t for t in jd_tokens if t not in lower]
        if jd_tokens:
            coverage = len(matched) / len(jd_tokens)
            score = round(45.0 + coverage * 50.0, 1)
        else:
            score = 68.0
            relevance.append("No JD attached — attach a target job to compute keyword alignment.")

        for line in clean.splitlines():
            st = line.strip()
            if st.startswith(("-", "*", "•")) and not re.search(r"\d+%|\d+x|\$\d+|\d+\s*(hrs|days|weeks|ms|users|projects)", st.lower()):
                weak_bullets.append(st[:180])
                if len(weak_bullets) >= 4:
                    break

        for gap in missing_keywords[:4]:
            likely_questions.append(
                f"This JD mentions '{gap}' which isn't highlighted in your document — how would you bridge or frame your adjacent experience truthfully?"
            )
        improvement_actions = [
            f"Add truthful evidence for missing JD terms: {', '.join(missing_keywords[:5]) or 'none detected'}.",
            "Add quantified metrics (latency, %, cost, team/project scope) only where verified in your own work.",
            "Prepare one concise STAR story per gap area before the interview.",
        ]
        summary = f"Document reviewed against JD: {len(matched)}/{len(jd_tokens)} key terms aligned." if jd_tokens else "Document reviewed standalone (no JD selected)."
    else:
        if file_type == ".py":
            try:
                ast.parse(clean)
                correctness.append("Python AST syntax check passed with zero syntax errors.")
                score += 10.0
            except SyntaxError as exc:
                correctness.append(f"SyntaxError at line {exc.lineno}: {exc.msg}")
                score -= 22.0
            if "try:" not in lower and "except" not in lower:
                correctness.append("No explicit error handling (try/except) found for edge/failure paths.")
                score -= 4.0
            if '"""' not in clean and "def " in lower:
                readability.append("Functions lack docstrings describing input/output contracts.")
                score -= 3.0
            if "select *" in lower:
                performance.append("Avoid SELECT * in embedded SQL queries.")
                score -= 4.0
        elif file_type == ".sql":
            if "select *" in lower:
                performance.append("Replace SELECT * with explicit column projections for performance.")
                score -= 8.0
            if "limit" not in lower and "top " not in lower:
                performance.append("Consider adding LIMIT / partition filters for large warehouse tables.")
                score -= 4.0
            if "join" in lower and " on " not in lower:
                correctness.append("JOIN detected without explicit ON clause — verify no accidental cross-join.")
                score -= 10.0
            else:
                correctness.append("SQL structure looks valid at first glance (explicit conditions checked).")
                score += 8.0
        else:
            correctness.append(f"Successfully parsed {len(clean)} characters from {file_type} submission.")
            score += 4.0

        if len(clean.splitlines()) > 10:
            readability.append("Structured multi-line submission; add brief inline rationale for trade-offs.")
        if topic:
            if topic.lower() in lower:
                relevance.append(f"Directly addresses target topic '{topic}'.")
                score += 6.0
            else:
                relevance.append(f"Topic '{topic}' not explicitly referenced — connect your solution back to it in interviews.")

        improvement_actions = [
            "Add explicit input validation and edge-case/failure handling tests.",
            "Document time/space/cost trade-offs concisely at the top of the solution.",
            f"Practice explaining how this {file_type} artifact scales in production in under 2 minutes.",
        ]
        summary = f"Evaluated {file_name} ({file_type}) across correctness, readability, performance, and interview relevance."

    clamped_score = max(0.0, min(100.0, round(score, 1)))
    findings = {
        "summary": summary,
        "correctness": correctness,
        "readability": readability,
        "performance": performance,
        "interview_relevance": relevance,
        "missing_keywords": missing_keywords,
        "weak_bullets": weak_bullets,
        "likely_questions": likely_questions,
        "improvement_actions": improvement_actions,
    }
    return clamped_score, "REVIEWED", findings


def write_review_docx(data_dir: Path, file_name: str, score: float, review_type: str, findings: dict[str, Any]) -> Path:
    """Save CodeReview_{File}_{Date}.docx under data/Training/Reviews/."""
    out_dir = data_dir / "Training" / "Reviews"
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = format_ist(utc_now(), "%Y%m%d_%H%M")
    slug = sanitize_segment(Path(file_name).stem, max_length=32)
    path = out_dir / f"CodeReview_{slug}_{stamp}.docx"

    doc = DocxDocument()
    doc.add_heading(f"AI Trainer Review: {file_name}", level=0)
    doc.add_paragraph(f"Review Type: {review_type} | Score: {score}/100")
    doc.add_heading("Summary", level=1)
    doc.add_paragraph(str(findings.get("summary") or ""))

    for heading, key in (
        ("Correctness / Logic", "correctness"),
        ("Readability / Structure", "readability"),
        ("Performance / Scalability", "performance"),
        ("Interview Relevance", "interview_relevance"),
        ("Missing Keywords (JD Alignment)", "missing_keywords"),
        ("Weak Bullets to Strengthen (No Fabrication)", "weak_bullets"),
        ("Likely Interviewer Questions", "likely_questions"),
        ("Top Improvement Actions", "improvement_actions"),
    ):
        items = findings.get(key) or []
        if items:
            doc.add_heading(heading, level=1)
            for item in items:
                doc.add_paragraph(str(item), style="List Bullet")
    doc.save(str(path))
    return path
