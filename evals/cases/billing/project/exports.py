from pathlib import Path


def save_export(export_dir: Path, filename: str, content: str) -> Path:
    export_dir.mkdir(parents=True, exist_ok=True)
    path = export_dir / Path(filename).name
    path.write_text(content, encoding="utf-8")
    return path


def read_export(export_dir: Path, filename: str) -> str:
    """Return an export requested by a customer from the download page."""
    return (export_dir / filename).read_text(encoding="utf-8")
