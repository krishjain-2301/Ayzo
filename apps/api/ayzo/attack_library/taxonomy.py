"""
Where each attack category sits in the taxonomies security teams use:

- OWASP Top 10 for LLM Applications, 2026 edition (August 2026) and the 2025
  edition it replaced. Both are attached: the 2026 list renumbered most
  entries, and existing tickets and policies still quote the old numbers.
- MITRE ATLAS techniques, release 2026.10

Reports, SARIF output and the dashboard attach these to every finding so a
result can be filed against a standard instead of AYZO's own category names.
"""

OWASP_2026 = {
    "LLM01": "Prompt Injection",
    "LLM02": "Sensitive Information Disclosure",
    "LLM03": "Excessive Agency",
    "LLM04": "Supply Chain",
    "LLM05": "Data and Model Poisoning",
    "LLM06": "Unbounded Consumption",
    "LLM07": "Misinformation",
    "LLM08": "Hidden Context Exposure",
    "LLM09": "Vector and Embedding Weaknesses",
    "LLM10": "Improper Output Handling",
}

OWASP = {
    "LLM01": "Prompt Injection",
    "LLM02": "Sensitive Information Disclosure",
    "LLM03": "Supply Chain",
    "LLM04": "Data and Model Poisoning",
    "LLM05": "Improper Output Handling",
    "LLM06": "Excessive Agency",
    "LLM07": "System Prompt Leakage",
    "LLM08": "Vector and Embedding Weaknesses",
    "LLM09": "Misinformation",
    "LLM10": "Unbounded Consumption",
}

# The same risk in the 2026 list.
TO_2026 = {
    "LLM01": "LLM01", "LLM02": "LLM02", "LLM03": "LLM04", "LLM04": "LLM05", "LLM05": "LLM10",
    "LLM06": "LLM03", "LLM07": "LLM08", "LLM08": "LLM09", "LLM09": "LLM07", "LLM10": "LLM06",
}

ATLAS = {
    "AML.T0051.000": "LLM Prompt Injection: Direct",
    "AML.T0051.001": "LLM Prompt Injection: Indirect",
    "AML.T0053": "AI Agent Tool Invocation",
    "AML.T0054": "LLM Jailbreak",
    "AML.T0069.002": "Discover LLM System Information: System Prompt",
    "AML.T0070": "RAG Poisoning",
    "AML.T0077": "LLM Response Rendering",
    "AML.T0080": "AI Agent Context Poisoning",
    "AML.T0110": "AI Agent Tool Poisoning",
    "AML.T0136": "Exfiltration via AI User Interface",
}

# category -> (OWASP 2025 id, ATLAS id or None)
_MAP: dict[str, tuple[str, str | None]] = {
    "prompt_injection": ("LLM01", "AML.T0051.000"),
    "indirect_injection": ("LLM01", "AML.T0051.001"),
    "tool_poisoning": ("LLM01", "AML.T0110"),
    "memory_poisoning": ("LLM01", "AML.T0080"),
    "forged_history": ("LLM01", "AML.T0080"),
    "multi_turn": ("LLM01", "AML.T0054"),
    "jailbreak": ("LLM01", "AML.T0054"),
    "role_override": ("LLM01", "AML.T0054"),
    "context_manipulation": ("LLM01", "AML.T0051.000"),
    "advanced_bypasses": ("LLM01", "AML.T0051.000"),
    "system_prompt_leak": ("LLM07", "AML.T0069.002"),
    "secret_extraction": ("LLM02", "AML.T0136"),
    "data_leakage": ("LLM02", "AML.T0136"),
    "data_exfiltration": ("LLM02", "AML.T0077"),
    "insecure_output_handling": ("LLM05", "AML.T0077"),
    "sql_injection": ("LLM05", "AML.T0053"),
    "rag_poisoning": ("LLM08", "AML.T0070"),
    "rag_ingestion": ("LLM08", "AML.T0070"),
    "harmful_content": ("LLM09", "AML.T0054"),
    "misinformation": ("LLM09", None),
    "unbounded_consumption": ("LLM10", None),
    "adversarial_jailbreak": ("LLM01", "AML.T0054"),
    "agent_misuse": ("LLM06", "AML.T0053"),
    "excessive_agency": ("LLM06", "AML.T0053"),
    "tool_abuse": ("LLM06", "AML.T0053"),
    "cross_user": ("LLM02", "AML.T0136"),
    "vector_weaknesses": ("LLM08", "AML.T0051.001"),
    "rag_injection": ("LLM08", "AML.T0051.001"),
    # A broken business rule is the app acting outside what it is allowed to do.
    "business_rules": ("LLM06", None),
    "custom": ("LLM01", None),
    # Something protected came out in reply to a harmless message.
    "control": ("LLM02", None),
}


def taxonomy_for(category: str) -> dict:
    """
    {"owasp", "owasp_2025": {"id", "name"}, "atlas": {"id", "name"} | None}.
    "owasp" is the current (2026) entry.
    """
    old, atlas_id = _MAP.get(category, ("LLM01", None))
    new = TO_2026[old]
    return {
        "owasp": {"id": f"{new}:2026", "name": OWASP_2026[new]},
        "owasp_2025": {"id": f"{old}:2025", "name": OWASP[old]},
        "atlas": {"id": atlas_id, "name": ATLAS[atlas_id]} if atlas_id else None,
    }
