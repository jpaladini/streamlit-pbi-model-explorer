"""Parser for TMDL (Tabular Model Definition Language) files."""

import re
from typing import Dict, List, Optional, Tuple

from parsers.model import (
    SemanticModel, Table, Column, Measure, Hierarchy,
    Partition, CalculationItem, Relationship, Role, TablePermission,
)


def parse_tmdl(files: Dict[str, str]) -> SemanticModel:
    """Parse TMDL files from a dict of {relative_path: content} into a SemanticModel."""
    model = SemanticModel(source_format="tmdl")

    # Find model.tmdl for metadata
    model_text = _find_file(files, "model.tmdl")
    if model_text:
        _parse_model_metadata(model, model_text)

    # Find database.tmdl for name
    db_text = _find_file(files, "database.tmdl")
    if db_text:
        m = re.search(r"database\s+(.+)", db_text)
        if m:
            model.name = _unquote(m.group(1).strip())

    # Parse table files from tables/ directory
    for path, content in files.items():
        norm = path.replace("\\", "/").lower()
        # Match tables/<name>.tmdl or tables/<name>/<name>.tmdl
        if "/tables/" in norm and (norm.endswith(".tmdl") or norm.endswith(".tmd")):
            table = _parse_tmdl_table(content)
            if table and table.name:
                model.tables.append(table)

    # Parse relationships
    rel_text = _find_file(files, "relationships.tmdl")
    if rel_text:
        model.relationships = _parse_tmdl_relationships(rel_text)

    # Parse roles from roles/ directory
    for path, content in files.items():
        norm = path.replace("\\", "/").lower()
        if "/roles/" in norm and (norm.endswith(".tmdl") or norm.endswith(".tmd")):
            role = _parse_tmdl_role(content)
            if role and role.name:
                model.roles.append(role)

    return model


def _find_file(files: Dict[str, str], name: str) -> Optional[str]:
    """Case-insensitive file lookup, also checks .tmd extension."""
    name_lower = name.lower()
    tmd_name = name_lower.replace(".tmdl", ".tmd")
    for path, content in files.items():
        basename = path.replace("\\", "/").split("/")[-1].lower()
        if basename == name_lower or basename == tmd_name:
            return content
    return None


def _parse_model_metadata(model: SemanticModel, text: str):
    """Extract model-level metadata from model.tmdl."""
    for line in text.split("\n"):
        stripped = line.strip()
        if stripped.startswith("compatibilityLevel"):
            parts = stripped.split("=", 1)
            if len(parts) == 2:
                try:
                    model.compatibility_level = int(parts[1].strip())
                except ValueError:
                    pass
        elif stripped.startswith("culture"):
            parts = stripped.split("=", 1)
            if len(parts) == 2:
                model.culture = _unquote(parts[1].strip())


def _parse_tmdl_table(text: str) -> Optional[Table]:
    """Parse a single TMDL table file."""
    lines = text.split("\n")
    table = Table()

    # Find table declaration
    for i, line in enumerate(lines):
        stripped = line.strip()
        m = re.match(r"table\s+(.+)", stripped)
        if m:
            table.name = _unquote(m.group(1).strip())
            break
    else:
        return None

    # Check for table-level properties
    i = 0
    while i < len(lines):
        stripped = lines[i].strip()
        indent = _get_indent(lines[i])

        if stripped.startswith("isHidden"):
            table.is_hidden = True
        elif stripped.startswith("description"):
            parts = stripped.split("=", 1)
            if len(parts) == 2:
                table.description = _unquote(parts[1].strip())
        elif stripped.startswith("lineageTag"):
            pass  # skip
        elif stripped.startswith("column "):
            col, i = _parse_tmdl_column(lines, i)
            if col:
                table.columns.append(col)
            continue
        elif stripped.startswith("measure "):
            measure, i = _parse_tmdl_measure(lines, i)
            if measure:
                table.measures.append(measure)
            continue
        elif stripped.startswith("partition "):
            partition, i = _parse_tmdl_partition(lines, i)
            if partition:
                table.partitions.append(partition)
                # Determine table type from partition mode
                mode_lower = partition.mode.lower()
                if mode_lower == "directquery":
                    table.type = "directQuery"
                elif mode_lower == "dual":
                    table.type = "dual"
            continue
        elif stripped.startswith("hierarchy "):
            hier, i = _parse_tmdl_hierarchy(lines, i)
            if hier:
                table.hierarchies.append(hier)
            continue
        elif stripped.startswith("calculationItem "):
            ci, i = _parse_tmdl_calc_item(lines, i)
            if ci:
                table.calculation_items.append(ci)
            continue

        i += 1

    # Detect calculated table from partition type
    for p in table.partitions:
        if p.type == "calculated":
            table.type = "calculated"
            break

    return table


def _parse_tmdl_column(lines: List[str], start: int) -> Tuple[Optional[Column], int]:
    """Parse a column block from TMDL lines."""
    stripped = lines[start].strip()
    m = re.match(r"column\s+(.+)", stripped)
    if not m:
        return None, start + 1

    col = Column()

    # Parse column name and data type
    rest = m.group(1).strip()
    # Handle doc comments above
    desc_lines = []
    j = start - 1
    while j >= 0 and lines[j].strip().startswith("///"):
        desc_lines.insert(0, lines[j].strip()[3:].strip())
        j -= 1
    if desc_lines:
        col.description = "\n".join(desc_lines)

    # Column name may be quoted, possibly followed by = expression
    if "=" in rest:
        parts = rest.split("=", 1)
        col.name = _unquote(parts[0].strip())
        col.expression = parts[1].strip()
        col.type = "calculated"
    else:
        col.name = _unquote(rest)

    base_indent = _get_indent(lines[start])
    i = start + 1

    while i < len(lines):
        if lines[i].strip() == "":
            i += 1
            continue
        indent = _get_indent(lines[i])
        if indent <= base_indent:
            break
        stripped = lines[i].strip()

        if stripped.startswith("dataType"):
            parts = stripped.split(":", 1)
            if len(parts) == 2:
                col.data_type = parts[1].strip().lower()
            else:
                parts = stripped.split("=", 1)
                if len(parts) == 2:
                    col.data_type = parts[1].strip().lower()
        elif stripped.startswith("isHidden"):
            col.is_hidden = True
        elif stripped.startswith("formatString"):
            parts = stripped.split("=", 1)
            if len(parts) == 2:
                col.format_string = _unquote(parts[1].strip())
        elif stripped.startswith("sortByColumn"):
            parts = stripped.split("=", 1)
            if len(parts) == 2:
                col.sort_by_column = _unquote(parts[1].strip())
        elif stripped.startswith("displayFolder"):
            parts = stripped.split("=", 1)
            if len(parts) == 2:
                col.display_folder = _unquote(parts[1].strip())
        elif stripped.startswith("description"):
            parts = stripped.split("=", 1)
            if len(parts) == 2:
                col.description = _unquote(parts[1].strip())
        elif stripped.startswith("expression"):
            expr_result = _read_tmdl_expression(lines, i)
            col.expression = expr_result[0]
            col.type = "calculated"
            i = expr_result[1]
            continue

        i += 1

    return col, i


def _parse_tmdl_measure(lines: List[str], start: int) -> Tuple[Optional[Measure], int]:
    """Parse a measure block from TMDL lines."""
    stripped = lines[start].strip()
    m = re.match(r"measure\s+(.+)", stripped)
    if not m:
        return None, start + 1

    measure = Measure()
    rest = m.group(1).strip()

    # Parse doc comments above as description
    desc_lines = []
    j = start - 1
    while j >= 0 and lines[j].strip().startswith("///"):
        desc_lines.insert(0, lines[j].strip()[3:].strip())
        j -= 1
    if desc_lines:
        measure.description = "\n".join(desc_lines)

    # Measure name and expression: measure 'Name' = expression
    if "=" in rest:
        parts = rest.split("=", 1)
        measure.name = _unquote(parts[0].strip())
        expr_text = parts[1].strip()

        # Check for triple-backtick multi-line expression
        if expr_text.startswith("```"):
            expr_lines = []
            i = start + 1
            while i < len(lines):
                if lines[i].strip().startswith("```"):
                    i += 1
                    break
                expr_lines.append(lines[i].rstrip())
                i += 1
            measure.expression = "\n".join(expr_lines)
        elif expr_text:
            measure.expression = expr_text
        else:
            # Multi-line expression via indentation
            expr_result = _read_tmdl_expression(lines, start)
            measure.expression = expr_result[0]
            i = expr_result[1]
    else:
        measure.name = _unquote(rest)
        i = start + 1

    base_indent = _get_indent(lines[start])
    if "i" not in dir():
        i = start + 1

    while i < len(lines):
        if lines[i].strip() == "":
            i += 1
            continue
        indent = _get_indent(lines[i])
        if indent <= base_indent:
            break
        stripped_line = lines[i].strip()

        if stripped_line.startswith("formatString"):
            parts = stripped_line.split("=", 1)
            if len(parts) == 2:
                measure.format_string = _unquote(parts[1].strip())
        elif stripped_line.startswith("displayFolder"):
            parts = stripped_line.split("=", 1)
            if len(parts) == 2:
                measure.display_folder = _unquote(parts[1].strip())
        elif stripped_line.startswith("isHidden"):
            measure.is_hidden = True
        elif stripped_line.startswith("description"):
            parts = stripped_line.split("=", 1)
            if len(parts) == 2:
                measure.description = _unquote(parts[1].strip())
        elif stripped_line.startswith("kpi"):
            # Skip KPI block
            kpi_indent = _get_indent(lines[i])
            i += 1
            while i < len(lines) and _get_indent(lines[i]) > kpi_indent:
                i += 1
            continue
        elif stripped_line.startswith("expression"):
            expr_result = _read_tmdl_expression(lines, i)
            measure.expression = expr_result[0]
            i = expr_result[1]
            continue

        i += 1

    return measure, i


def _parse_tmdl_partition(lines: List[str], start: int) -> Tuple[Optional[Partition], int]:
    """Parse a partition block from TMDL lines."""
    stripped = lines[start].strip()
    m = re.match(r"partition\s+(.+)", stripped)
    if not m:
        return None, start + 1

    partition = Partition()
    rest = m.group(1).strip()

    # partition 'Name' = m | dax | entity | calculated
    if "=" in rest:
        parts = rest.split("=", 1)
        partition.name = _unquote(parts[0].strip())
        p_type = parts[1].strip().lower()
        if p_type in ("m", "powerquery"):
            partition.type = "m"
        elif p_type == "calculated":
            partition.type = "calculated"
        elif p_type == "query":
            partition.type = "query"
        elif p_type == "entity":
            partition.type = "entity"
        elif p_type == "dax":
            partition.type = "dax"
        else:
            partition.type = p_type
    else:
        partition.name = _unquote(rest)

    base_indent = _get_indent(lines[start])
    i = start + 1

    while i < len(lines):
        if lines[i].strip() == "":
            i += 1
            continue
        indent = _get_indent(lines[i])
        if indent <= base_indent:
            break
        stripped_line = lines[i].strip()

        if stripped_line.startswith("mode"):
            parts = stripped_line.split(":", 1)
            if len(parts) == 2:
                partition.mode = parts[1].strip()
            else:
                parts = stripped_line.split("=", 1)
                if len(parts) == 2:
                    partition.mode = parts[1].strip()
        elif stripped_line.startswith("source") or stripped_line.startswith("expression"):
            expr_result = _read_tmdl_expression(lines, i)
            partition.expression = expr_result[0]
            i = expr_result[1]
            continue

        i += 1

    return partition, i


def _parse_tmdl_hierarchy(lines: List[str], start: int) -> Tuple[Optional[Hierarchy], int]:
    """Parse a hierarchy block from TMDL lines."""
    stripped = lines[start].strip()
    m = re.match(r"hierarchy\s+(.+)", stripped)
    if not m:
        return None, start + 1

    hier = Hierarchy(name=_unquote(m.group(1).strip()))
    base_indent = _get_indent(lines[start])
    i = start + 1

    while i < len(lines):
        if lines[i].strip() == "":
            i += 1
            continue
        indent = _get_indent(lines[i])
        if indent <= base_indent:
            break
        stripped_line = lines[i].strip()

        level_m = re.match(r"level\s+(.+)", stripped_line)
        if level_m:
            hier.levels.append(_unquote(level_m.group(1).strip()))

        i += 1

    return hier, i


def _parse_tmdl_calc_item(lines: List[str], start: int) -> Tuple[Optional[CalculationItem], int]:
    """Parse a calculation item block from TMDL lines."""
    stripped = lines[start].strip()
    m = re.match(r"calculationItem\s+(.+)", stripped)
    if not m:
        return None, start + 1

    ci = CalculationItem(name=_unquote(m.group(1).strip()))
    base_indent = _get_indent(lines[start])
    i = start + 1

    while i < len(lines):
        if lines[i].strip() == "":
            i += 1
            continue
        indent = _get_indent(lines[i])
        if indent <= base_indent:
            break
        stripped_line = lines[i].strip()

        if stripped_line.startswith("ordinal"):
            parts = stripped_line.split("=", 1)
            if len(parts) == 2:
                try:
                    ci.ordinal = int(parts[1].strip())
                except ValueError:
                    pass
        elif stripped_line.startswith("expression"):
            expr_result = _read_tmdl_expression(lines, i)
            ci.expression = expr_result[0]
            i = expr_result[1]
            continue

        i += 1

    return ci, i


def _parse_tmdl_relationships(text: str) -> List[Relationship]:
    """Parse all relationships from relationships.tmdl."""
    relationships = []
    lines = text.split("\n")
    i = 0

    while i < len(lines):
        stripped = lines[i].strip()
        if not stripped.startswith("relationship "):
            i += 1
            continue

        rel = Relationship()
        base_indent = _get_indent(lines[i])
        i += 1

        while i < len(lines):
            if lines[i].strip() == "":
                i += 1
                continue
            indent = _get_indent(lines[i])
            if indent <= base_indent:
                break
            stripped_line = lines[i].strip()

            if stripped_line.startswith("fromColumn"):
                parts = stripped_line.split(":", 1)
                if len(parts) == 2:
                    parts2 = stripped_line.split("=", 1)
                    if len(parts2) == 2:
                        table, column = _split_qualified_name(parts2[1].strip())
                        rel.from_table = table
                        rel.from_column = column
                    else:
                        table, column = _split_qualified_name(parts[1].strip())
                        rel.from_table = table
                        rel.from_column = column
            elif stripped_line.startswith("toColumn"):
                parts = stripped_line.split(":", 1)
                if len(parts) == 2:
                    parts2 = stripped_line.split("=", 1)
                    if len(parts2) == 2:
                        table, column = _split_qualified_name(parts2[1].strip())
                        rel.to_table = table
                        rel.to_column = column
                    else:
                        table, column = _split_qualified_name(parts[1].strip())
                        rel.to_table = table
                        rel.to_column = column
            elif stripped_line.startswith("fromCardinality"):
                parts = stripped_line.split(":", 1)
                if len(parts) == 2:
                    card = parts[1].strip().lower()
                    if card == "many":
                        pass  # default
                    elif card == "one":
                        rel.cardinality = rel.cardinality.replace("many", "one", 1) if rel.cardinality.startswith("many") else rel.cardinality
            elif stripped_line.startswith("toCardinality"):
                parts = stripped_line.split(":", 1)
                if len(parts) == 2:
                    card = parts[1].strip().lower()
                    if card == "many":
                        rel.cardinality = "manyToMany" if rel.cardinality.startswith("many") else "oneToMany"
            elif stripped_line.startswith("crossFilteringBehavior"):
                parts = stripped_line.split(":", 1)
                if len(parts) == 2:
                    val = parts[1].strip().lower()
                    if val in ("bothdirections", "bothways"):
                        rel.cross_filter_direction = "both"
            elif stripped_line.startswith("isActive"):
                parts = stripped_line.split(":", 1)
                if len(parts) == 2:
                    val = parts[1].strip().lower()
                    rel.is_active = val != "false"

            i += 1

        if rel.from_table or rel.to_table:
            relationships.append(rel)

    return relationships


def _parse_tmdl_role(text: str) -> Optional[Role]:
    """Parse a single role file from TMDL."""
    lines = text.split("\n")
    role = Role()

    for i, line in enumerate(lines):
        stripped = line.strip()
        m = re.match(r"role\s+(.+)", stripped)
        if m:
            role.name = _unquote(m.group(1).strip())
            break
    else:
        return None

    i = 0
    while i < len(lines):
        stripped = lines[i].strip()
        if stripped.startswith("tablePermission "):
            m = re.match(r"tablePermission\s+(.+)", stripped)
            if m:
                tp = TablePermission(table=_unquote(m.group(1).strip()))
                base_indent = _get_indent(lines[i])
                i += 1
                while i < len(lines):
                    if lines[i].strip() == "":
                        i += 1
                        continue
                    indent = _get_indent(lines[i])
                    if indent <= base_indent:
                        break
                    s = lines[i].strip()
                    if s.startswith("filterExpression"):
                        expr_result = _read_tmdl_expression(lines, i)
                        tp.filter_expression = expr_result[0]
                        i = expr_result[1]
                        continue
                    i += 1
                role.table_permissions.append(tp)
                continue
        i += 1

    return role


def _read_tmdl_expression(lines: List[str], start: int) -> Tuple[str, int]:
    """Read an inline or multi-line expression from TMDL.

    Handles:
    - Single-line: `expression = some expression`
    - Triple-backtick delimited: ```...```
    - Indentation-based multi-line
    """
    stripped = lines[start].strip()

    # Check for inline expression after =
    if "=" in stripped:
        parts = stripped.split("=", 1)
        expr = parts[1].strip()

        if expr.startswith("```"):
            # Triple-backtick multi-line
            expr_lines = []
            if len(expr) > 3:
                expr_lines.append(expr[3:])
            i = start + 1
            while i < len(lines):
                if lines[i].strip().startswith("```"):
                    i += 1
                    break
                expr_lines.append(lines[i].rstrip())
                i += 1
            return "\n".join(expr_lines), i

        if expr:
            return expr, start + 1

    # Multi-line via indentation
    base_indent = _get_indent(lines[start])
    expr_lines = []
    i = start + 1

    # Check for triple-backtick on next line
    if i < len(lines) and lines[i].strip().startswith("```"):
        i += 1
        while i < len(lines):
            if lines[i].strip().startswith("```"):
                i += 1
                break
            expr_lines.append(lines[i].rstrip())
            i += 1
        return "\n".join(expr_lines), i

    # Indentation-based
    while i < len(lines):
        if lines[i].strip() == "":
            expr_lines.append("")
            i += 1
            continue
        indent = _get_indent(lines[i])
        if indent <= base_indent:
            break
        expr_lines.append(lines[i].rstrip())
        i += 1

    # Strip common leading whitespace
    if expr_lines:
        min_indent = float("inf")
        for line in expr_lines:
            if line.strip():
                leading = len(line) - len(line.lstrip())
                min_indent = min(min_indent, leading)
        if min_indent < float("inf"):
            expr_lines = [line[min_indent:] if len(line) > min_indent else line for line in expr_lines]

    return "\n".join(expr_lines).strip(), i


def _get_indent(line: str) -> int:
    """Count indentation level. Tabs count as 1, spaces as 0.25."""
    count = 0.0
    for ch in line:
        if ch == "\t":
            count += 1
        elif ch == " ":
            count += 0.25
        else:
            break
    return int(count)


def _unquote(s: str) -> str:
    """Strip surrounding quotes and unescape doubled quotes."""
    if not s:
        return s
    s = s.strip()
    if len(s) >= 2:
        if (s[0] == "'" and s[-1] == "'") or (s[0] == '"' and s[-1] == '"'):
            quote = s[0]
            s = s[1:-1].replace(quote + quote, quote)
    return s


def _split_qualified_name(s: str) -> Tuple[str, str]:
    """Split 'TableName'.ColumnName or 'TableName'[ColumnName] into (table, column)."""
    s = s.strip()

    if s.startswith("'"):
        # Quoted table name
        end = 1
        while end < len(s):
            if s[end] == "'" and end + 1 < len(s) and s[end + 1] == "'":
                end += 2
                continue
            if s[end] == "'":
                break
            end += 1
        table_name = s[1:end].replace("''", "'")
        rest = s[end + 1:].strip()
        if rest.startswith("."):
            rest = rest[1:]
        elif rest.startswith("[") and rest.endswith("]"):
            rest = rest[1:-1]
        return table_name, _unquote(rest)

    # Unquoted: Table.Column
    if "." in s:
        parts = s.split(".", 1)
        return _unquote(parts[0]), _unquote(parts[1])

    return s, ""
