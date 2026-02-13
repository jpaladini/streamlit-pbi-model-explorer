"""Data classes for Power BI semantic model representation."""

from dataclasses import dataclass, field
from typing import List, Optional


@dataclass
class Column:
    name: str = ""
    data_type: str = "string"
    type: str = "data"  # 'data' or 'calculated'
    is_hidden: bool = False
    expression: Optional[str] = None
    format_string: str = ""
    sort_by_column: Optional[str] = None
    display_folder: str = ""
    description: str = ""


@dataclass
class Measure:
    name: str = ""
    expression: str = ""
    format_string: str = ""
    display_folder: str = ""
    description: str = ""
    is_hidden: bool = False


@dataclass
class Hierarchy:
    name: str = ""
    levels: List[str] = field(default_factory=list)


@dataclass
class Partition:
    name: str = ""
    type: str = "unknown"  # 'unknown', 'm', 'calculated', 'query', 'entity', 'dax'
    expression: str = ""
    mode: str = ""


@dataclass
class CalculationItem:
    name: str = ""
    expression: str = ""
    ordinal: int = 0


@dataclass
class Relationship:
    from_table: str = ""
    from_column: str = ""
    to_table: str = ""
    to_column: str = ""
    cardinality: str = "manyToOne"
    cross_filter_direction: str = "single"
    is_active: bool = True


@dataclass
class TablePermission:
    table: str = ""
    filter_expression: str = ""


@dataclass
class Role:
    name: str = ""
    table_permissions: List[TablePermission] = field(default_factory=list)


@dataclass
class Table:
    name: str = ""
    type: str = "import"  # 'import', 'directQuery', 'dual', 'calculated'
    is_hidden: bool = False
    description: str = ""
    columns: List[Column] = field(default_factory=list)
    measures: List[Measure] = field(default_factory=list)
    hierarchies: List[Hierarchy] = field(default_factory=list)
    partitions: List[Partition] = field(default_factory=list)
    calculation_items: List[CalculationItem] = field(default_factory=list)


@dataclass
class SemanticModel:
    name: str = ""
    compatibility_level: int = 0
    culture: str = ""
    tables: List[Table] = field(default_factory=list)
    relationships: List[Relationship] = field(default_factory=list)
    roles: List[Role] = field(default_factory=list)
    source_format: str = ""

    @property
    def total_columns(self) -> int:
        return sum(len(t.columns) for t in self.tables)

    @property
    def total_measures(self) -> int:
        return sum(len(t.measures) for t in self.tables)

    @property
    def visible_tables(self) -> List[Table]:
        return [t for t in self.tables if not t.is_hidden]
