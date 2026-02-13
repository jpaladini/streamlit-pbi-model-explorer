"""Auto-detect file format and dispatch to the appropriate parser."""

import io
import json
import zipfile

from parsers.model import SemanticModel
from parsers.bim import parse_bim
from parsers.pbit import parse_pbit
from parsers.pbix import parse_pbix
from parsers.tmdl import parse_tmdl


def parse_file(uploaded_file) -> SemanticModel:
    """Parse an uploaded file, auto-detecting the format.

    Args:
        uploaded_file: A Streamlit UploadedFile object with .name and .read()/.getvalue()

    Returns:
        A parsed SemanticModel

    Raises:
        ValueError: If the file format is not supported
    """
    name = uploaded_file.name.lower()
    data = uploaded_file.getvalue()

    # Check file extension first
    if name.endswith(".bim"):
        text = data.decode("utf-8-sig", errors="replace")
        return parse_bim(text)

    if name.endswith(".pbit"):
        return parse_pbit(data)

    if name.endswith(".pbix"):
        return parse_pbix(data)

    # For .zip files or other extensions, inspect contents
    if name.endswith(".zip") or name.endswith(".pbip"):
        return _parse_zip(data)

    # Try to detect by content
    # Check if it's a ZIP file (magic bytes PK)
    if len(data) >= 2 and data[0] == 0x50 and data[1] == 0x4B:
        return _parse_zip(data)

    # Try JSON parsing (could be a .bim without extension)
    try:
        text = data.decode("utf-8-sig", errors="replace")
        return parse_bim(text)
    except (json.JSONDecodeError, ValueError):
        pass

    # Try TMDL (single file)
    if name.endswith(".tmdl") or name.endswith(".tmd"):
        text = data.decode("utf-8", errors="replace")
        files = {name: text}
        return parse_tmdl(files)

    raise ValueError(
        f"Unsupported file format: {name}. "
        "Supported formats: .bim, .pbit, .pbix, .zip (TMDL), .pbip"
    )


def _parse_zip(data: bytes) -> SemanticModel:
    """Parse a ZIP file, detecting whether it's PBIT, PBIX, TMDL, or contains a .bim."""
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        names = zf.namelist()
        names_lower = {n.lower(): n for n in names}

        # Check for PBIT/PBIX (DataModelSchema or DataModel)
        if "datamodelschema" in names_lower:
            return parse_pbit(data)

        if "datamodel" in names_lower or "connections" in names_lower:
            return parse_pbix(data)

        # Check for TMDL files
        tmdl_files = {}
        has_tmdl = False
        for name in names:
            name_lower = name.lower()
            if name_lower.endswith(".tmdl") or name_lower.endswith(".tmd"):
                has_tmdl = True
                text = zf.read(name).decode("utf-8", errors="replace")
                tmdl_files[name] = text

        if has_tmdl:
            return parse_tmdl(tmdl_files)

        # Check for model.bim
        for name in names:
            basename = name.split("/")[-1].lower()
            if basename in ("model.bim", "database.json"):
                text = zf.read(name).decode("utf-8-sig", errors="replace")
                return parse_bim(text)

        raise ValueError(
            "ZIP file does not contain recognized Power BI model files. "
            "Expected: .tmdl files, DataModelSchema, or model.bim"
        )
