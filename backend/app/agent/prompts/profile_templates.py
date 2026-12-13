"""Role archetype templates for JD-scoped resume transformation and interview prep."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ProfileTemplate:
    key: str
    label: str
    focus_angle: str
    headline_prefix: str
    design_focus: str


TEMPLATES: dict[str, ProfileTemplate] = {
    "genai_architect": ProfileTemplate(
        key="genai_architect",
        label="GenAI Solution Architect",
        focus_angle="LLM/RAG architecture, multi-cloud AI governance, and scalable production inference",
        headline_prefix="Generative AI & Cloud Solution Architect",
        design_focus="RAG pipelines, vector retrieval, guardrails, latency/cost optimization",
    ),
    "lead_data_scientist": ProfileTemplate(
        key="lead_data_scientist",
        label="Lead Data Scientist",
        focus_angle="Applied ML/GenAI experimentation, feature pipelines, and measurable business lift",
        headline_prefix="Lead Data Scientist & Applied AI Leader",
        design_focus="ML lifecycle, MLflow tracking, model evaluation, online A/B experimentation",
    ),
    "delivery_manager": ProfileTemplate(
        key="delivery_manager",
        label="AI / Data Engineering & Delivery Manager",
        focus_angle="Concurrent multi-project execution, cross-functional engineering leadership, and SLAs",
        headline_prefix="AI & Data Delivery Manager",
        design_focus="Lakehouse governance, CI/CD for ML/data, stakeholder alignment, risk mitigation",
    ),
    "analytics_manager": ProfileTemplate(
        key="analytics_manager",
        label="BI & Analytics Manager",
        focus_angle="Enterprise BI modernization, SQL/SAS/Alteryx migration, and executive telemetry",
        headline_prefix="Analytics & BI Platform Leader",
        design_focus="Semantic layers, Power BI performance, governed self-service analytics",
    ),
}


def select_profile_template(job_title: str) -> ProfileTemplate:
    """Choose the closest role archetype template from the target JD title."""
    title_low = job_title.lower()
    if any(k in title_low for k in ("genai", "generative", "llm", "architect", "ai solution")):
        return TEMPLATES["genai_architect"]
    if any(k in title_low for k in ("data scientist", "ml scientist", "applied scientist")):
        return TEMPLATES["lead_data_scientist"]
    if any(k in title_low for k in ("power bi", "bi ", "analytics", "sas", "alteryx")):
        return TEMPLATES["analytics_manager"]
    if any(k in title_low for k in ("manager", "head", "delivery", "director")):
        return TEMPLATES["delivery_manager"]
    return TEMPLATES["genai_architect"]
