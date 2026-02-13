"""Semantic Model Explorer - Streamlit Application.

A browser-based tool for analyzing Power BI semantic models.
Drop model files (.bim, .pbit, .pbix, .zip/TMDL), explore their structure,
and export formatted documentation for LLM consumption.
"""

import json
import streamlit as st
import streamlit.components.v1 as components

from parsers.router import parse_file
from parsers.model import SemanticModel, Table, Measure, Relationship, Role
from utils.dax import highlight_dax
from utils.export import (
    model_to_markdown, estimate_tokens, cardinality_label, format_num, PROMPTS,
)

# ---------------------------------------------------------------------------
# Page configuration
# ---------------------------------------------------------------------------
st.set_page_config(
    page_title="Semantic Model Explorer",
    page_icon="SM",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ---------------------------------------------------------------------------
# Custom CSS
# ---------------------------------------------------------------------------
st.markdown("""
<style>
/* DAX syntax highlighting */
.dax-kw { color: #4c86c8; }
.dax-fn { color: #c0a060; }
.dax-str { color: #80c080; }
.dax-cm { color: #707090; font-style: italic; }
.dax-num { color: #d09060; }

.dax-code {
    background: #1d232b;
    border: 1px solid #3e4b5d;
    border-radius: 8px;
    padding: 12px;
    font-family: 'Cascadia Code', 'Fira Code', 'Consolas', monospace;
    font-size: 13px;
    line-height: 1.6;
    white-space: pre-wrap;
    word-break: break-word;
    overflow-x: auto;
    color: #e8edf3;
}

/* Detail section styling */
.detail-title {
    font-size: 1.4em;
    font-weight: 600;
    margin-bottom: 4px;
    color: #e8edf3;
}
.detail-subtitle {
    color: #bac4d0;
    font-size: 0.85em;
    margin-bottom: 16px;
}
.detail-section-title {
    font-size: 0.85em;
    font-weight: 600;
    color: #60c0a0;
    text-transform: uppercase;
    letter-spacing: 0.5px;
    margin-top: 16px;
    margin-bottom: 6px;
}
.badge {
    font-size: 11px;
    padding: 2px 8px;
    border-radius: 4px;
    background: #2d3743;
    color: #bac4d0;
    font-family: monospace;
    display: inline-block;
    margin-right: 4px;
}
.badge-calc { background: rgba(160,128,208,0.2); color: #7a67c7; }
.badge-type { background: rgba(96,144,208,0.15); color: #4c86c8; }
.badge-hidden { opacity: 0.5; }
.badge-warn { background: rgba(200,138,54,0.2); color: #c88a36; }

/* Metric cards */
.metric-row {
    display: flex;
    gap: 12px;
    margin-bottom: 16px;
    flex-wrap: wrap;
}
.metric-card {
    background: #1d232b;
    border: 1px solid #3e4b5d;
    border-radius: 10px;
    padding: 12px 18px;
    flex: 1;
    min-width: 120px;
}
.metric-label {
    font-size: 11px;
    color: #8c99a8;
    text-transform: uppercase;
    letter-spacing: 0.5px;
}
.metric-value {
    font-size: 1.5em;
    font-weight: 600;
    color: #60c0a0;
}

/* Landing page */
.landing-container {
    max-width: 720px;
    margin: 0 auto;
    padding: 40px 20px;
}
.landing-header {
    display: flex;
    justify-content: space-between;
    align-items: center;
    margin-bottom: 14px;
    padding: 16px 18px;
    border: 1px solid #313b48;
    border-radius: 14px;
    background: rgba(23, 27, 32, 0.9);
    flex-wrap: wrap;
    gap: 12px;
}
.logo {
    display: flex;
    align-items: center;
    gap: 14px;
}
.logo-icon {
    width: 40px;
    height: 40px;
    background: linear-gradient(135deg, #3a7e76, #60c0a0);
    border-radius: 10px;
    display: flex;
    align-items: center;
    justify-content: center;
    font-weight: 700;
    font-size: 15px;
    color: #0b1020;
    flex-shrink: 0;
}
.privacy-badge {
    display: flex;
    align-items: center;
    gap: 6px;
    padding: 6px 14px;
    background: rgba(96,192,160,0.12);
    border: 1px solid rgba(96,192,160,0.35);
    border-radius: 20px;
    font-size: 11.5px;
    color: #60c0a0;
    font-weight: 500;
}

/* Tree item styling */
.tree-item {
    padding: 4px 8px;
    border-radius: 6px;
    cursor: pointer;
    font-size: 13px;
    display: flex;
    align-items: center;
    gap: 6px;
}
.tree-item:hover {
    background: #252d37;
}
.tree-item-meta {
    color: #8c99a8;
    font-size: 11px;
    margin-left: auto;
    font-family: monospace;
}

/* Sidebar clean up */
section[data-testid="stSidebar"] {
    background: #1d232b;
}
section[data-testid="stSidebar"] .stRadio > label {
    font-size: 13px;
}

/* Token badge */
.token-badge {
    display: inline-block;
    font-size: 12px;
    color: #8c99a8;
    font-family: monospace;
    padding: 2px 8px;
    background: #252d37;
    border-radius: 4px;
}

/* Data table styling */
div[data-testid="stDataFrame"] {
    font-size: 13px;
}
</style>
""", unsafe_allow_html=True)

# ---------------------------------------------------------------------------
# Session state initialization
# ---------------------------------------------------------------------------
if "model" not in st.session_state:
    st.session_state.model = None
if "selected_key" not in st.session_state:
    st.session_state.selected_key = None
if "uploaded_name" not in st.session_state:
    st.session_state.uploaded_name = None
if "parse_error" not in st.session_state:
    st.session_state.parse_error = None
if "show_hidden" not in st.session_state:
    st.session_state.show_hidden = False


# ---------------------------------------------------------------------------
# Helper functions
# ---------------------------------------------------------------------------

def _get_all_item_keys(model: SemanticModel) -> list:
    """Build a flat list of (display_label, key) tuples for navigation."""
    items = []
    for t in model.tables:
        if not st.session_state.show_hidden and t.is_hidden:
            continue
        items.append((f"{t.name}", f"table:{t.name}"))
    return items


def _get_measure_keys(model: SemanticModel) -> list:
    items = []
    for t in model.tables:
        for m in t.measures:
            if not st.session_state.show_hidden and m.is_hidden:
                continue
            items.append((f"{t.name} > {m.name}", f"measure:{t.name}:{m.name}"))
    return items


def _get_rel_keys(model: SemanticModel) -> list:
    items = []
    for r in model.relationships:
        label = f"{r.from_table}[{r.from_column}] -> {r.to_table}[{r.to_column}]"
        key = f"rel:{r.from_table}:{r.from_column}:{r.to_table}:{r.to_column}"
        items.append((label, key))
    return items


def _get_role_keys(model: SemanticModel) -> list:
    items = []
    for role in model.roles:
        items.append((role.name, f"role:{role.name}"))
    return items


def _find_table(model: SemanticModel, name: str):
    for t in model.tables:
        if t.name == name:
            return t
    return None


def _find_measure(model: SemanticModel, table_name: str, measure_name: str):
    t = _find_table(model, table_name)
    if t:
        for m in t.measures:
            if m.name == measure_name:
                return m, t
    return None, None


def _find_relationship(model: SemanticModel, from_t, from_c, to_t, to_c):
    for r in model.relationships:
        if r.from_table == from_t and r.from_column == from_c and r.to_table == to_t and r.to_column == to_c:
            return r
    return None


def _find_role(model: SemanticModel, name: str):
    for role in model.roles:
        if role.name == name:
            return role
    return None


# ---------------------------------------------------------------------------
# Landing page
# ---------------------------------------------------------------------------

def render_landing():
    """Render the landing/upload page."""
    st.markdown("""
    <div class="landing-container">
        <div class="landing-header">
            <div class="logo">
                <div class="logo-icon">SM</div>
                <div>
                    <div style="font-size: 19px; font-weight: 600;">Semantic Model Explorer</div>
                    <div style="font-size: 12.5px; color: #8c99a8;">Explore Power BI semantic models</div>
                </div>
            </div>
            <div class="privacy-badge">
                🔒 100% local processing
            </div>
        </div>
    </div>
    """, unsafe_allow_html=True)

    col1, col2, col3 = st.columns([1, 2, 1])
    with col2:
        st.markdown("### Upload a Power BI model file")
        st.markdown(
            "Drop or browse for a `.bim`, `.pbit`, `.pbix`, or `.zip` (TMDL) file to explore its structure."
        )

        uploaded = st.file_uploader(
            "Choose a file",
            type=["bim", "pbit", "pbix", "zip", "pbip", "tmdl"],
            label_visibility="collapsed",
        )

        if uploaded:
            _handle_upload(uploaded)

        st.markdown("---")
        st.markdown(
            '<div style="color: #6e7b8c; font-size: 12px;">'
            "Supported formats: <code>.bim</code> <code>.pbit</code> "
            "<code>.pbix</code> <code>.zip</code> (TMDL) <code>.pbip</code>"
            "</div>",
            unsafe_allow_html=True,
        )


def _handle_upload(uploaded):
    """Parse an uploaded file and store in session state."""
    if st.session_state.uploaded_name == uploaded.name:
        return  # Already parsed

    with st.spinner("Parsing model..."):
        try:
            model = parse_file(uploaded)
            st.session_state.model = model
            st.session_state.uploaded_name = uploaded.name
            st.session_state.selected_key = None
            st.session_state.parse_error = None
            st.rerun()
        except Exception as e:
            st.session_state.parse_error = str(e)
            st.session_state.model = None
            st.error(f"Failed to parse file: {e}")


# ---------------------------------------------------------------------------
# Sidebar navigation
# ---------------------------------------------------------------------------

def render_sidebar(model: SemanticModel):
    """Render the sidebar with navigation controls."""
    with st.sidebar:
        # Model info header
        st.markdown(
            f'<div style="font-size: 16px; font-weight: 600; margin-bottom: 4px;">{model.name or "Unnamed Model"}</div>',
            unsafe_allow_html=True,
        )
        badge_parts = []
        if model.source_format:
            badge_parts.append(f'<span class="badge">{model.source_format}</span>')
        if model.compatibility_level:
            badge_parts.append(f'<span class="badge">{model.compatibility_level}</span>')
        if badge_parts:
            st.markdown(" ".join(badge_parts), unsafe_allow_html=True)

        st.markdown(
            f"<div style='font-size: 12px; color: #8c99a8; margin-bottom: 12px;'>"
            f"{len(model.tables)} tables · {model.total_measures} measures · "
            f"{len(model.relationships)} relationships</div>",
            unsafe_allow_html=True,
        )

        # Token estimate
        md = model_to_markdown(model)
        tokens = estimate_tokens(md)
        st.markdown(
            f'<span class="token-badge">~{format_num(tokens)} tokens</span>',
            unsafe_allow_html=True,
        )

        st.divider()

        # New file button
        if st.button("Open New File", use_container_width=True):
            st.session_state.model = None
            st.session_state.uploaded_name = None
            st.session_state.selected_key = None
            st.rerun()

        st.divider()

        # Show hidden toggle
        st.session_state.show_hidden = st.checkbox(
            "Show hidden objects", value=st.session_state.show_hidden,
        )

        # Search
        search = st.text_input("Search", placeholder="Filter tables, measures...", label_visibility="collapsed")
        search_lower = search.lower() if search else ""

        # Category selector
        categories = ["Tables", "Measures", "Relationships"]
        if model.roles:
            categories.append("Roles")

        category = st.radio("Section", categories, label_visibility="collapsed", horizontal=True)

        # Item selection based on category
        if category == "Tables":
            items = _get_all_item_keys(model)
            if search_lower:
                items = [(label, key) for label, key in items if search_lower in label.lower()]

            if items:
                labels = [f"{label} ({len(_find_table(model, label).columns)}c, {len(_find_table(model, label).measures)}m)" for label, key in items]
                # Find current index
                current_keys = [key for _, key in items]
                default_idx = 0
                if st.session_state.selected_key in current_keys:
                    default_idx = current_keys.index(st.session_state.selected_key)
                selected_idx = st.radio(
                    "Select table",
                    range(len(labels)),
                    format_func=lambda i: labels[i],
                    index=default_idx,
                    label_visibility="collapsed",
                )
                if selected_idx is not None:
                    st.session_state.selected_key = items[selected_idx][1]
            else:
                st.caption("No tables found")

        elif category == "Measures":
            items = _get_measure_keys(model)
            if search_lower:
                items = [(label, key) for label, key in items if search_lower in label.lower()]

            if items:
                labels = [label for label, key in items]
                current_keys = [key for _, key in items]
                default_idx = 0
                if st.session_state.selected_key in current_keys:
                    default_idx = current_keys.index(st.session_state.selected_key)
                selected_idx = st.radio(
                    "Select measure",
                    range(len(labels)),
                    format_func=lambda i: labels[i],
                    index=default_idx,
                    label_visibility="collapsed",
                )
                if selected_idx is not None:
                    st.session_state.selected_key = items[selected_idx][1]
            else:
                st.caption("No measures found")

        elif category == "Relationships":
            items = _get_rel_keys(model)
            if search_lower:
                items = [(label, key) for label, key in items if search_lower in label.lower()]

            if items:
                labels = [label for label, key in items]
                current_keys = [key for _, key in items]
                default_idx = 0
                if st.session_state.selected_key in current_keys:
                    default_idx = current_keys.index(st.session_state.selected_key)
                selected_idx = st.radio(
                    "Select relationship",
                    range(len(labels)),
                    format_func=lambda i: labels[i],
                    index=default_idx,
                    label_visibility="collapsed",
                )
                if selected_idx is not None:
                    st.session_state.selected_key = items[selected_idx][1]
            else:
                st.caption("No relationships found")

        elif category == "Roles":
            items = _get_role_keys(model)
            if search_lower:
                items = [(label, key) for label, key in items if search_lower in label.lower()]

            if items:
                labels = [label for label, key in items]
                current_keys = [key for _, key in items]
                default_idx = 0
                if st.session_state.selected_key in current_keys:
                    default_idx = current_keys.index(st.session_state.selected_key)
                selected_idx = st.radio(
                    "Select role",
                    range(len(labels)),
                    format_func=lambda i: labels[i],
                    index=default_idx,
                    label_visibility="collapsed",
                )
                if selected_idx is not None:
                    st.session_state.selected_key = items[selected_idx][1]
            else:
                st.caption("No roles found")


# ---------------------------------------------------------------------------
# Detail renderers
# ---------------------------------------------------------------------------

def render_detail(model: SemanticModel, key: str):
    """Render the detail panel for a selected item."""
    if not key:
        st.markdown(
            '<div style="color: #8c99a8; text-align: center; padding-top: 40px;">'
            "Select an item from the sidebar to view details</div>",
            unsafe_allow_html=True,
        )
        return

    parts = key.split(":", 1)
    item_type = parts[0]

    if item_type == "table":
        table_name = parts[1]
        table = _find_table(model, table_name)
        if table:
            _render_table_detail(table)
        else:
            st.warning(f"Table '{table_name}' not found")

    elif item_type == "measure":
        rest = parts[1]
        idx = rest.index(":")
        table_name = rest[:idx]
        measure_name = rest[idx + 1:]
        measure, table = _find_measure(model, table_name, measure_name)
        if measure:
            _render_measure_detail(measure, table_name)
        else:
            st.warning(f"Measure '{measure_name}' not found")

    elif item_type == "rel":
        rest = parts[1]
        rel_parts = rest.split(":")
        if len(rel_parts) == 4:
            rel = _find_relationship(model, *rel_parts)
            if rel:
                _render_relationship_detail(rel)
            else:
                st.warning("Relationship not found")

    elif item_type == "role":
        role_name = parts[1]
        role = _find_role(model, role_name)
        if role:
            _render_role_detail(role)
        else:
            st.warning(f"Role '{role_name}' not found")


def _render_table_detail(table: Table):
    """Render detail panel for a table."""
    # Title
    badges = []
    if table.type != "import":
        badges.append(f'<span class="badge badge-type">{table.type}</span>')
    if table.is_hidden:
        badges.append('<span class="badge badge-hidden">hidden</span>')

    st.markdown(
        f'<div class="detail-title">{table.name} {"".join(badges)}</div>',
        unsafe_allow_html=True,
    )

    if table.description:
        st.markdown(f"> {table.description}")

    # Stats row
    st.markdown(f"""
    <div class="metric-row">
        <div class="metric-card">
            <div class="metric-label">Columns</div>
            <div class="metric-value">{len(table.columns)}</div>
        </div>
        <div class="metric-card">
            <div class="metric-label">Measures</div>
            <div class="metric-value">{len(table.measures)}</div>
        </div>
        <div class="metric-card">
            <div class="metric-label">Hierarchies</div>
            <div class="metric-value">{len(table.hierarchies)}</div>
        </div>
        <div class="metric-card">
            <div class="metric-label">Partitions</div>
            <div class="metric-value">{len(table.partitions)}</div>
        </div>
    </div>
    """, unsafe_allow_html=True)

    # Columns
    if table.columns:
        st.markdown('<div class="detail-section-title">Columns</div>', unsafe_allow_html=True)
        col_data = []
        for col in table.columns:
            row = {
                "Name": col.name,
                "Type": col.data_type,
                "Calculated": "Yes" if col.type == "calculated" else "",
                "Hidden": "Yes" if col.is_hidden else "",
                "Format": col.format_string or "",
            }
            if col.description:
                row["Description"] = col.description
            col_data.append(row)
        st.dataframe(col_data, use_container_width=True, hide_index=True)

    # Measures
    if table.measures:
        st.markdown('<div class="detail-section-title">Measures</div>', unsafe_allow_html=True)
        for m in table.measures:
            with st.expander(f"{m.name}" + (" [hidden]" if m.is_hidden else "")):
                if m.description:
                    st.caption(m.description)
                if m.format_string:
                    st.markdown(f"Format: `{m.format_string}`")
                if m.display_folder:
                    st.markdown(f"Folder: `{m.display_folder}`")
                _render_dax_code(m.expression)

    # Hierarchies
    if table.hierarchies:
        st.markdown('<div class="detail-section-title">Hierarchies</div>', unsafe_allow_html=True)
        for h in table.hierarchies:
            st.markdown(f"**{h.name}**: {' > '.join(h.levels)}")

    # Partitions
    if table.partitions:
        st.markdown('<div class="detail-section-title">Partitions</div>', unsafe_allow_html=True)
        for p in table.partitions:
            label = f"{p.name}" if p.name else "Partition"
            type_info = f" ({p.type})" if p.type != "unknown" else ""
            mode_info = f" [{p.mode}]" if p.mode else ""
            with st.expander(f"{label}{type_info}{mode_info}"):
                if p.expression:
                    if p.type == "m":
                        st.code(p.expression, language="python")
                    else:
                        _render_dax_code(p.expression)

    # Calculation items
    if table.calculation_items:
        st.markdown('<div class="detail-section-title">Calculation Items</div>', unsafe_allow_html=True)
        for ci in sorted(table.calculation_items, key=lambda x: x.ordinal):
            with st.expander(f"{ci.name} (ordinal: {ci.ordinal})"):
                _render_dax_code(ci.expression)

    # Calculated column expressions
    calc_cols = [c for c in table.columns if c.type == "calculated" and c.expression]
    if calc_cols:
        st.markdown('<div class="detail-section-title">Calculated Column Expressions</div>', unsafe_allow_html=True)
        for col in calc_cols:
            with st.expander(col.name):
                _render_dax_code(col.expression)


def _render_measure_detail(measure: Measure, table_name: str):
    """Render detail panel for a measure."""
    badges = []
    if measure.is_hidden:
        badges.append('<span class="badge badge-hidden">hidden</span>')

    st.markdown(
        f'<div class="detail-title">{measure.name} {"".join(badges)}</div>',
        unsafe_allow_html=True,
    )
    st.markdown(
        f'<div class="detail-subtitle">Table: {table_name}</div>',
        unsafe_allow_html=True,
    )

    if measure.description:
        st.markdown(f"> {measure.description}")

    # Properties
    props = {}
    if measure.format_string:
        props["Format String"] = measure.format_string
    if measure.display_folder:
        props["Display Folder"] = measure.display_folder

    if props:
        st.markdown('<div class="detail-section-title">Properties</div>', unsafe_allow_html=True)
        for k, v in props.items():
            st.markdown(f"**{k}:** `{v}`")

    # Expression
    st.markdown('<div class="detail-section-title">Expression</div>', unsafe_allow_html=True)
    _render_dax_code(measure.expression)


def _render_relationship_detail(rel: Relationship):
    """Render detail panel for a relationship."""
    active_badge = "" if rel.is_active else ' <span class="badge badge-warn">inactive</span>'
    st.markdown(
        f'<div class="detail-title">Relationship{active_badge}</div>',
        unsafe_allow_html=True,
    )

    col1, col2 = st.columns(2)
    with col1:
        st.markdown("**From**")
        st.markdown(f"`{rel.from_table}`[{rel.from_column}]")
    with col2:
        st.markdown("**To**")
        st.markdown(f"`{rel.to_table}`[{rel.to_column}]")

    st.markdown(f"""
    <div class="metric-row">
        <div class="metric-card">
            <div class="metric-label">Cardinality</div>
            <div class="metric-value">{cardinality_label(rel.cardinality)}</div>
        </div>
        <div class="metric-card">
            <div class="metric-label">Cross-Filter</div>
            <div class="metric-value">{rel.cross_filter_direction}</div>
        </div>
        <div class="metric-card">
            <div class="metric-label">Active</div>
            <div class="metric-value">{"Yes" if rel.is_active else "No"}</div>
        </div>
    </div>
    """, unsafe_allow_html=True)


def _render_role_detail(role: Role):
    """Render detail panel for a role."""
    st.markdown(
        f'<div class="detail-title">{role.name}</div>',
        unsafe_allow_html=True,
    )

    if role.table_permissions:
        st.markdown('<div class="detail-section-title">Table Permissions</div>', unsafe_allow_html=True)
        for tp in role.table_permissions:
            with st.expander(tp.table):
                if tp.filter_expression:
                    _render_dax_code(tp.filter_expression)
                else:
                    st.caption("No filter expression")
    else:
        st.caption("No table permissions defined")


def _render_dax_code(code: str):
    """Render DAX code with syntax highlighting."""
    if not code:
        st.caption("(empty)")
        return
    highlighted = highlight_dax(code)
    st.markdown(f'<div class="dax-code">{highlighted}</div>', unsafe_allow_html=True)


# ---------------------------------------------------------------------------
# Diagram tab
# ---------------------------------------------------------------------------

def render_diagram(model: SemanticModel):
    """Render an interactive relationship diagram using vis.js."""
    tables = model.tables
    rels = model.relationships

    if not st.session_state.show_hidden:
        visible_names = {t.name for t in tables if not t.is_hidden}
        tables = [t for t in tables if not t.is_hidden]
        rels = [r for r in rels if r.from_table in visible_names and r.to_table in visible_names]

    if not rels:
        st.info("No relationships to display in the diagram.")
        return

    # Build nodes and edges for vis.js
    nodes_js = []
    for t in tables:
        # Color by type
        if t.type == "directQuery":
            color = {"border": "#d0a040", "background": "#3a3a28"}
        elif t.type == "calculated":
            color = {"border": "#a080d0", "background": "#2e2840"}
        elif t.type == "dual":
            color = {"border": "#6090d0", "background": "#283040"}
        else:
            color = {"border": "#60c0a0", "background": "#2d4a3e"}

        opacity = 0.5 if t.is_hidden else 1.0
        label = f"{t.name}\\n{len(t.columns)}c, {len(t.measures)}m"
        nodes_js.append({
            "id": t.name,
            "label": label,
            "color": color,
            "font": {"color": "#e8edf3", "size": 12},
            "shape": "box",
            "borderWidth": 2,
            "opacity": opacity,
            "margin": {"top": 10, "bottom": 10, "left": 12, "right": 12},
        })

    edges_js = []
    for r in rels:
        card = cardinality_label(r.cardinality)
        edge = {
            "from": r.from_table,
            "to": r.to_table,
            "label": card,
            "font": {"color": "#8c99a8", "size": 10, "strokeWidth": 0},
            "color": {"color": "#4da888" if r.cross_filter_direction == "both" else "#3e4b5d"},
            "arrows": {"to": {"enabled": True, "scaleFactor": 0.7}},
            "smooth": {"type": "curvedCW", "roundness": 0.15},
        }
        if r.cross_filter_direction == "both":
            edge["arrows"]["from"] = {"enabled": True, "scaleFactor": 0.7}
        if not r.is_active:
            edge["dashes"] = True
            edge["color"] = {"color": "#3e4b5d", "opacity": 0.4}
        edges_js.append(edge)

    nodes_json = json.dumps(nodes_js)
    edges_json = json.dumps(edges_js)

    html_content = f"""
    <!DOCTYPE html>
    <html>
    <head>
        <script src="https://unpkg.com/vis-network@9.1.6/standalone/umd/vis-network.min.js"></script>
        <style>
            body {{ margin: 0; padding: 0; background: #171b20; overflow: hidden; }}
            #network {{ width: 100%; height: 600px; }}
            #controls {{
                position: absolute; top: 10px; right: 10px; display: flex; gap: 6px; z-index: 10;
            }}
            .ctrl-btn {{
                padding: 6px 12px; border-radius: 6px; border: 1px solid #3e4b5d;
                background: #252d37; color: #e8edf3; font-size: 12px; cursor: pointer;
                font-family: sans-serif;
            }}
            .ctrl-btn:hover {{ background: #2d3743; }}
            #search {{
                padding: 6px 12px; border-radius: 6px; border: 1px solid #3e4b5d;
                background: #171b20; color: #e8edf3; font-size: 12px; width: 200px;
                font-family: sans-serif;
            }}
            #search:focus {{ outline: none; border-color: #60c0a0; }}
            #info-panel {{
                display: none; position: absolute; top: 10px; left: 10px;
                background: #1d232b; border: 1px solid #3e4b5d; border-radius: 10px;
                padding: 12px 16px; color: #e8edf3; font-size: 13px; font-family: sans-serif;
                max-width: 300px; z-index: 10; max-height: 500px; overflow-y: auto;
            }}
            #info-panel h3 {{ margin: 0 0 8px 0; font-size: 14px; color: #60c0a0; }}
            #info-panel .close {{ cursor: pointer; float: right; color: #8c99a8; }}
            #info-panel .close:hover {{ color: #e8edf3; }}
        </style>
    </head>
    <body>
        <div id="controls">
            <input type="text" id="search" placeholder="Search tables...">
            <button class="ctrl-btn" onclick="network.fit()">Fit</button>
            <button class="ctrl-btn" onclick="network.moveTo({{scale: network.getScale() * 1.3}})">+</button>
            <button class="ctrl-btn" onclick="network.moveTo({{scale: network.getScale() / 1.3}})">-</button>
        </div>
        <div id="info-panel"></div>
        <div id="network"></div>
        <script>
            var nodes = new vis.DataSet({nodes_json});
            var edges = new vis.DataSet({edges_json});
            var container = document.getElementById('network');
            var data = {{ nodes: nodes, edges: edges }};
            var options = {{
                physics: {{
                    enabled: true,
                    solver: 'forceAtlas2Based',
                    forceAtlas2Based: {{
                        gravitationalConstant: -80,
                        centralGravity: 0.01,
                        springLength: 150,
                        springConstant: 0.04,
                        damping: 0.5,
                    }},
                    stabilization: {{ iterations: 200 }},
                }},
                interaction: {{
                    hover: true,
                    zoomView: true,
                    dragView: true,
                }},
                layout: {{ improvedLayout: true }},
            }};
            var network = new vis.Network(container, data, options);

            // Search
            document.getElementById('search').addEventListener('input', function(e) {{
                var term = e.target.value.toLowerCase();
                nodes.forEach(function(node) {{
                    if (!term || node.label.toLowerCase().includes(term)) {{
                        nodes.update({{id: node.id, opacity: 1.0}});
                    }} else {{
                        nodes.update({{id: node.id, opacity: 0.15}});
                    }}
                }});
            }});

            // Click handler for info panel
            network.on('click', function(params) {{
                var panel = document.getElementById('info-panel');
                if (params.nodes.length > 0) {{
                    var nodeId = params.nodes[0];
                    var node = nodes.get(nodeId);
                    panel.innerHTML = '<span class="close" onclick="document.getElementById(\\'info-panel\\').style.display=\\'none\\'">✕</span><h3>' + nodeId + '</h3><div>' + node.label.replace('\\\\n', '<br>') + '</div>';
                    panel.style.display = 'block';
                }} else if (params.edges.length > 0) {{
                    var edgeId = params.edges[0];
                    var edge = edges.get(edgeId);
                    panel.innerHTML = '<span class="close" onclick="document.getElementById(\\'info-panel\\').style.display=\\'none\\'">✕</span><h3>Relationship</h3><div>' + edge.from + ' → ' + edge.to + '<br>Cardinality: ' + edge.label + '</div>';
                    panel.style.display = 'block';
                }} else {{
                    panel.style.display = 'none';
                }}
            }});
        </script>
    </body>
    </html>
    """
    components.html(html_content, height=620)


# ---------------------------------------------------------------------------
# Export tab
# ---------------------------------------------------------------------------

def render_export(model: SemanticModel):
    """Render the Markdown export tab."""

    col1, col2 = st.columns([1, 1])

    with col1:
        prompt_options = {
            "none": "No prompt",
            "analyze": "Analyze for best practices",
            "document": "Generate documentation",
            "optimize": "Suggest optimizations",
            "explain": "Explain in plain language",
            "roast": "Roast this model",
        }
        prompt_key = st.selectbox(
            "LLM Prompt",
            options=list(prompt_options.keys()),
            format_func=lambda k: prompt_options[k],
        )

    with col2:
        export_scope = st.radio(
            "Export scope",
            ["Full model", "Visible tables only"],
            horizontal=True,
        )

    # Generate markdown
    selected = None
    if export_scope == "Visible tables only":
        selected = set()
        for t in model.tables:
            if not t.is_hidden:
                selected.add(f"table:{t.name}")
                for m in t.measures:
                    if not m.is_hidden:
                        selected.add(f"measure:{t.name}:{m.name}")
        for r in model.relationships:
            selected.add(f"rel:{r.from_table}:{r.from_column}:{r.to_table}:{r.to_column}")
        for role in model.roles:
            selected.add(f"role:{role.name}")

    markdown = model_to_markdown(model, selected, prompt_key)
    tokens = estimate_tokens(markdown)

    st.markdown(
        f'<span class="token-badge">~{format_num(tokens)} tokens</span>',
        unsafe_allow_html=True,
    )

    # Copy button + download
    col_a, col_b = st.columns([1, 1])
    with col_a:
        st.download_button(
            "Download Markdown",
            data=markdown,
            file_name=f"{model.name or 'model'}_export.md",
            mime="text/markdown",
            use_container_width=True,
        )
    with col_b:
        if st.button("Copy to Clipboard", use_container_width=True):
            # Use JS to copy to clipboard
            components.html(
                f"""<script>
                navigator.clipboard.writeText({json.dumps(markdown)}).then(function() {{
                    window.parent.postMessage({{type: 'streamlit:toast', message: 'Copied to clipboard!'}}, '*');
                }});
                </script>""",
                height=0,
            )
            st.toast("Copied to clipboard!")

    # Preview
    with st.expander("Preview Markdown", expanded=True):
        st.code(markdown, language="markdown")


# ---------------------------------------------------------------------------
# Main app
# ---------------------------------------------------------------------------

def render_app(model: SemanticModel):
    """Render the main application after a model is loaded."""
    render_sidebar(model)

    # Main content tabs
    tab_model, tab_diagram, tab_export = st.tabs(["Model", "Diagram", "Export"])

    with tab_model:
        render_detail(model, st.session_state.selected_key)

    with tab_diagram:
        render_diagram(model)

    with tab_export:
        render_export(model)


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main():
    model = st.session_state.model

    if st.session_state.parse_error:
        st.error(st.session_state.parse_error)

    if model is None:
        render_landing()
    else:
        render_app(model)


if __name__ == "__main__":
    main()
else:
    main()
