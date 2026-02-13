"""Parser for BIM (Tabular Model Scripting Language) JSON files."""

import json
from typing import Union

from parsers.model import (
    SemanticModel, Table, Column, Measure, Hierarchy,
    Partition, CalculationItem, Relationship, Role, TablePermission,
)


def _map_cardinality(from_card: str, to_card: str, behavior: str = "") -> str:
    """Normalize cardinality from BIM JSON to internal format."""
    f = "many" if from_card in ("many", "m") else "one"
    t = "many" if to_card in ("many", "m") else "one"
    return f"{f}To{t[0].upper()}{t[1:]}"


def parse_bim(source: Union[str, dict]) -> SemanticModel:
    """Parse a BIM/TMSL JSON string or dict into a SemanticModel."""
    if isinstance(source, str):
        data = json.loads(source)
    else:
        data = source

    # Navigate to model root
    if "model" in data:
        m = data["model"]
    elif "Model" in data:
        m = data["Model"]
    else:
        m = data

    model = SemanticModel(
        name=m.get("name", m.get("Name", "")),
        compatibility_level=data.get("compatibilityLevel", 0),
        culture=m.get("culture", m.get("Culture", "")),
        source_format="bim",
    )

    # Parse tables
    tables_data = m.get("tables", m.get("Tables", []))
    for td in tables_data:
        table = _parse_table(td)
        if table:
            model.tables.append(table)

    # Parse relationships
    rels_data = m.get("relationships", m.get("Relationships", []))
    for rd in rels_data:
        rel = _parse_relationship(rd)
        if rel:
            model.relationships.append(rel)

    # Parse roles
    roles_data = m.get("roles", m.get("Roles", []))
    for rod in roles_data:
        role = _parse_role(rod)
        if role:
            model.roles.append(role)

    return model


def _parse_table(td: dict) -> Table:
    """Parse a single table definition from BIM JSON."""
    table = Table(
        name=td.get("name", td.get("Name", "")),
        is_hidden=td.get("isHidden", td.get("IsHidden", False)),
        description=td.get("description", td.get("Description", "")),
    )

    # Parse columns
    cols_data = td.get("columns", td.get("Columns", []))
    for cd in cols_data:
        col_type = cd.get("type", cd.get("Type", ""))
        if col_type == "rowNumber":
            continue
        col = Column(
            name=cd.get("name", cd.get("Name", "")),
            data_type=cd.get("dataType", cd.get("DataType", "string")),
            type="calculated" if col_type == "calculated" else "data",
            is_hidden=cd.get("isHidden", cd.get("IsHidden", False)),
            expression=cd.get("expression", cd.get("Expression", None)),
            format_string=cd.get("formatString", cd.get("FormatString", "")),
            sort_by_column=cd.get("sortByColumn", cd.get("SortByColumn", None)),
            display_folder=cd.get("displayFolder", cd.get("DisplayFolder", "")),
            description=cd.get("description", cd.get("Description", "")),
        )
        table.columns.append(col)

    # Parse measures
    measures_data = td.get("measures", td.get("Measures", []))
    for md in measures_data:
        measure = Measure(
            name=md.get("name", md.get("Name", "")),
            expression=md.get("expression", md.get("Expression", "")),
            format_string=md.get("formatString", md.get("FormatString", "")),
            display_folder=md.get("displayFolder", md.get("DisplayFolder", "")),
            description=md.get("description", md.get("Description", "")),
            is_hidden=md.get("isHidden", md.get("IsHidden", False)),
        )
        table.measures.append(measure)

    # Parse hierarchies
    hier_data = td.get("hierarchies", td.get("Hierarchies", []))
    for hd in hier_data:
        levels = []
        for lvl in hd.get("levels", hd.get("Levels", [])):
            levels.append(lvl.get("name", lvl.get("Name", "")))
        hierarchy = Hierarchy(
            name=hd.get("name", hd.get("Name", "")),
            levels=levels,
        )
        table.hierarchies.append(hierarchy)

    # Parse partitions and determine table type
    parts_data = td.get("partitions", td.get("Partitions", []))
    for pd_item in parts_data:
        source = pd_item.get("source", pd_item.get("Source", {}))
        source_type = source.get("type", source.get("Type", ""))

        if source_type in ("m", "powerQuery"):
            p_type = "m"
        elif source_type == "calculated":
            p_type = "calculated"
        elif source_type == "query":
            p_type = "query"
        elif source_type == "entity":
            p_type = "entity"
        else:
            p_type = "unknown"

        expr = source.get("expression", source.get("Expression", ""))
        if isinstance(expr, list):
            expr = "\n".join(expr)

        mode = pd_item.get("mode", pd_item.get("Mode", ""))
        partition = Partition(
            name=pd_item.get("name", pd_item.get("Name", "")),
            type=p_type,
            expression=expr,
            mode=mode,
        )
        table.partitions.append(partition)

        # Determine table type from partition mode
        mode_lower = str(mode).lower()
        if mode_lower == "directquery":
            table.type = "directQuery"
        elif mode_lower == "dual":
            table.type = "dual"

    # If table has calculated type
    if td.get("type", "") == "calculated" or td.get("Type", "") == "calculated":
        table.type = "calculated"

    # Parse calculation groups / items
    calc_group = td.get("calculationGroup", td.get("CalculationGroup", None))
    if calc_group:
        items = calc_group.get("calculationItems", calc_group.get("CalculationItems", []))
        for ci in items:
            calc_item = CalculationItem(
                name=ci.get("name", ci.get("Name", "")),
                expression=ci.get("expression", ci.get("Expression", "")),
                ordinal=ci.get("ordinal", ci.get("Ordinal", 0)),
            )
            table.calculation_items.append(calc_item)

    return table


def _parse_relationship(rd: dict) -> Relationship:
    """Parse a single relationship from BIM JSON."""
    from_card = rd.get("fromCardinality", rd.get("FromCardinality", "many"))
    to_card = rd.get("toCardinality", rd.get("ToCardinality", "one"))

    cross = rd.get("crossFilteringBehavior", rd.get("CrossFilteringBehavior", ""))
    cross_dir = "both" if str(cross).lower() in ("bothdirections", "bothways") else "single"

    return Relationship(
        from_table=rd.get("fromTable", rd.get("FromTable", "")),
        from_column=rd.get("fromColumn", rd.get("FromColumn", "")),
        to_table=rd.get("toTable", rd.get("ToTable", "")),
        to_column=rd.get("toColumn", rd.get("ToColumn", "")),
        cardinality=_map_cardinality(str(from_card), str(to_card)),
        cross_filter_direction=cross_dir,
        is_active=rd.get("isActive", rd.get("IsActive", True)),
    )


def _parse_role(rod: dict) -> Role:
    """Parse a single role from BIM JSON."""
    role = Role(name=rod.get("name", rod.get("Name", "")))

    perms = rod.get("tablePermissions", rod.get("TablePermissions", []))
    for p in perms:
        tp = TablePermission(
            table=p.get("name", p.get("Name", "")),
            filter_expression=p.get("filterExpression", p.get("FilterExpression", "")),
        )
        if isinstance(tp.filter_expression, list):
            tp.filter_expression = "\n".join(tp.filter_expression)
        role.table_permissions.append(tp)

    return role
