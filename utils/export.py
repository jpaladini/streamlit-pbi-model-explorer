"""Markdown export and token estimation for semantic models."""

from typing import Optional, Set

from parsers.model import SemanticModel


def estimate_tokens(text: str) -> int:
    """Estimate token count (~4 chars per token for English/code)."""
    return round(len(text) / 4)


def format_num(n: int) -> str:
    """Format number with locale-style separators."""
    return f"{n:,}"


def _esc_md_table(s: str) -> str:
    """Escape pipe characters for Markdown table cells."""
    if not s:
        return ""
    return str(s).replace("|", "\\|").replace("\n", " ")


def cardinality_label(c: str) -> str:
    """Convert cardinality string to compact label."""
    mapping = {
        "manyToOne": "*:1",
        "oneToMany": "1:*",
        "oneToOne": "1:1",
        "manyToMany": "*:*",
    }
    return mapping.get(c, c)


PROMPTS = {
    "none": "",
    "analyze": (
        "You are a Power BI expert. Review this semantic model for best practices, "
        "naming conventions, relationship design, and potential issues. "
        "Provide specific, actionable recommendations.\n\n"
    ),
    "document": (
        "Generate comprehensive documentation for this Power BI semantic model. "
        "Describe the purpose of each table, key measures, and relationships. "
        "Write in clear, professional language suitable for a technical audience.\n\n"
    ),
    "optimize": (
        "Analyze this Power BI semantic model and suggest performance optimizations. "
        "Look for expensive DAX patterns, unnecessary columns, relationship issues, "
        "and opportunities to improve query performance.\n\n"
    ),
    "explain": (
        "Explain what this Power BI model does in plain, non-technical language. "
        "Describe the data it contains, what questions it can answer, and how the "
        "different tables relate to each other.\n\n"
    ),
    "roast": (
        "Roast this Power BI semantic model. Be brutally honest and funny about "
        "bad naming conventions, questionable design decisions, and anything that "
        "makes you cringe. But also give genuine constructive feedback.\n\n"
    ),
}


def model_to_markdown(
    model: SemanticModel,
    selected_items: Optional[Set[str]] = None,
    prompt_key: str = "none",
) -> str:
    """Generate a Markdown document from a SemanticModel.

    Args:
        model: The semantic model to export
        selected_items: Optional set of item keys to include (None = all)
        prompt_key: Key from PROMPTS dict to prepend

    Returns:
        Complete Markdown string
    """
    lines = []

    # Prepend prompt if selected
    prompt = PROMPTS.get(prompt_key, "")
    if prompt:
        lines.append(prompt)

    # Header
    lines.append(f"# Model: {model.name}")
    lines.append("")

    meta_parts = []
    if model.compatibility_level:
        meta_parts.append(f"Compatibility Level: {model.compatibility_level}")
    if model.culture:
        meta_parts.append(f"Culture: {model.culture}")
    meta_parts.append(f"Tables: {len(model.tables)}")
    meta_parts.append(f"Measures: {model.total_measures}")
    meta_parts.append(f"Relationships: {len(model.relationships)}")
    lines.append(" | ".join(meta_parts))
    lines.append("")

    # Determine which items to include
    include_all = selected_items is None

    # Tables section
    included_tables = []
    for t in model.tables:
        key = f"table:{t.name}"
        if include_all or key in selected_items:
            included_tables.append(t)

    if included_tables:
        lines.append("## Tables")
        lines.append("")

        for table in included_tables:
            type_badge = f" `[{table.type}]`" if table.type != "import" else ""
            hidden_badge = " `[hidden]`" if table.is_hidden else ""
            lines.append(f"### {table.name}{type_badge}{hidden_badge}")
            lines.append("")

            if table.description:
                lines.append(f"> {table.description}")
                lines.append("")

            # Columns table
            if table.columns:
                lines.append("| Column | Type | Hidden | Calculated | Format |")
                lines.append("|--------|------|--------|------------|--------|")
                for col in table.columns:
                    hidden = "Yes" if col.is_hidden else ""
                    calc = "Yes" if col.type == "calculated" else ""
                    fmt = _esc_md_table(col.format_string)
                    lines.append(
                        f"| {_esc_md_table(col.name)} | {col.data_type} | {hidden} | {calc} | {fmt} |"
                    )
                lines.append("")

            # Partition source (M expression)
            for p in table.partitions:
                if p.expression and p.type == "m":
                    lines.append("**M Source:**")
                    lines.append("```powerquery")
                    lines.append(p.expression)
                    lines.append("```")
                    lines.append("")

            # Calculated column expressions
            calc_cols = [c for c in table.columns if c.type == "calculated" and c.expression]
            if calc_cols:
                for col in calc_cols:
                    lines.append(f"**Calculated Column: {col.name}**")
                    lines.append("```dax")
                    lines.append(col.expression)
                    lines.append("```")
                    lines.append("")

    # Measures section
    included_measures = []
    for t in model.tables:
        for m in t.measures:
            key = f"measure:{t.name}:{m.name}"
            if include_all or key in selected_items:
                included_measures.append((t.name, m))

    if included_measures:
        lines.append("## Measures")
        lines.append("")

        # Group by table
        current_table = None
        for table_name, measure in included_measures:
            if table_name != current_table:
                current_table = table_name
                lines.append(f"### {table_name}")
                lines.append("")

            hidden_badge = " `[hidden]`" if measure.is_hidden else ""
            lines.append(f"**{measure.name}**{hidden_badge}")
            if measure.format_string:
                lines.append(f"Format: `{measure.format_string}`")
            if measure.description:
                lines.append(f"> {measure.description}")
            lines.append("")
            lines.append("```dax")
            lines.append(measure.expression)
            lines.append("```")
            lines.append("")

    # Calculation Groups
    calc_tables = [t for t in model.tables if t.calculation_items]
    included_calc = []
    for t in calc_tables:
        key = f"table:{t.name}"
        if include_all or key in selected_items:
            included_calc.append(t)

    if included_calc:
        lines.append("## Calculation Groups")
        lines.append("")
        for t in included_calc:
            lines.append(f"### {t.name}")
            lines.append("")
            for ci in sorted(t.calculation_items, key=lambda x: x.ordinal):
                lines.append(f"**{ci.name}** (ordinal: {ci.ordinal})")
                if ci.expression:
                    lines.append("```dax")
                    lines.append(ci.expression)
                    lines.append("```")
                lines.append("")

    # Relationships section
    included_rels = []
    for r in model.relationships:
        key = f"rel:{r.from_table}:{r.from_column}:{r.to_table}:{r.to_column}"
        if include_all or key in selected_items:
            included_rels.append(r)

    if included_rels:
        lines.append("## Relationships")
        lines.append("")
        lines.append("| From | To | Cardinality | Direction | Active |")
        lines.append("|------|----|-------------|-----------|--------|")
        for r in included_rels:
            from_str = f"{r.from_table}[{r.from_column}]"
            to_str = f"{r.to_table}[{r.to_column}]"
            card = cardinality_label(r.cardinality)
            active = "Yes" if r.is_active else "No"
            lines.append(
                f"| {_esc_md_table(from_str)} | {_esc_md_table(to_str)} | {card} | {r.cross_filter_direction} | {active} |"
            )
        lines.append("")

    # Roles section
    included_roles = []
    for role in model.roles:
        key = f"role:{role.name}"
        if include_all or key in selected_items:
            included_roles.append(role)

    if included_roles:
        lines.append("## Roles")
        lines.append("")
        for role in included_roles:
            lines.append(f"### {role.name}")
            lines.append("")
            for tp in role.table_permissions:
                lines.append(f"- **{tp.table}**: `{tp.filter_expression}`")
            lines.append("")

    return "\n".join(lines)
