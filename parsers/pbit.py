"""Parser for PBIT (Power BI Template) files."""

import zipfile
import io

from parsers.model import SemanticModel
from parsers.bim import parse_bim


def parse_pbit(data: bytes) -> SemanticModel:
    """Parse a .pbit file (ZIP containing DataModelSchema as UTF-16LE JSON)."""
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        schema_name = None
        for name in zf.namelist():
            if name.lower() == "datamodelschema":
                schema_name = name
                break

        if schema_name is None:
            raise ValueError("No DataModelSchema found in PBIT file")

        raw = zf.read(schema_name)

        # Decode UTF-16LE with BOM stripping
        text = raw.decode("utf-16-le", errors="replace")
        if text and text[0] == "\ufeff":
            text = text[1:]

        model = parse_bim(text)
        model.source_format = "pbit"
        return model
