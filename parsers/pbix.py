"""Parser for PBIX (Power BI Desktop) files.

Supports PBIX files containing DataModelSchema (JSON metadata).
Files with only binary DataModel (XPress9 compressed VertiPaq) are not
currently supported due to the proprietary compression format.
"""

import zipfile
import io

from parsers.model import SemanticModel
from parsers.bim import parse_bim


def parse_pbix(data: bytes) -> SemanticModel:
    """Parse a .pbix file.

    First checks for DataModelSchema (JSON path, same as PBIT).
    Falls back with an error if only binary DataModel is available.
    """
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        names_lower = {n.lower(): n for n in zf.namelist()}

        # Try DataModelSchema first (JSON path)
        if "datamodelschema" in names_lower:
            raw = zf.read(names_lower["datamodelschema"])
            text = raw.decode("utf-16-le", errors="replace")
            if text and text[0] == "\ufeff":
                text = text[1:]
            model = parse_bim(text)
            model.source_format = "pbix"
            return model

        # Check for binary DataModel
        if "datamodel" in names_lower:
            raise ValueError(
                "This PBIX file uses a binary DataModel (XPress9 compressed VertiPaq). "
                "Only PBIX files with embedded DataModelSchema JSON are currently supported. "
                "Try saving the model as a .bim file from Power BI Desktop or Tabular Editor."
            )

        raise ValueError(
            "No DataModelSchema or DataModel found in PBIX file. "
            "The file may be corrupted or in an unsupported format."
        )
