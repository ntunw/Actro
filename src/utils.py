"""Shared utility helpers for configuration, timestamps, geometry, and model integrity."""

import hashlib
from pathlib import Path
from typing import Any

import joblib

from src import load_config

DEFAULT_CHECKSUMS_PATH = Path("models/checksums.sha256")


def resolve_config(config: dict[str, Any] | str | Path) -> dict[str, Any]:
    """Load YAML config when a path is provided, or return config dictionary directly."""
    if isinstance(config, dict):
        return config
    return load_config(config)


def compute_file_sha256(file_path: str | Path) -> str:
    """Compute hexadecimal SHA-256 digest for a file on disk."""
    path = Path(file_path)
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _normalize_manifest_key(file_path: Path) -> str:
    """Normalize manifest key as POSIX path relative to cwd when possible."""
    resolved = file_path.resolve()
    try:
        return resolved.relative_to(Path.cwd().resolve()).as_posix()
    except ValueError:
        return file_path.as_posix()


def parse_checksum_manifest(checksums_path: str | Path) -> dict[str, str]:
    """Parse a sha256sum-style manifest mapping normalized path/filename to lowercase digest."""
    manifest_path = Path(checksums_path)
    entries: dict[str, str] = {}
    for raw_line in manifest_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split(maxsplit=1)
        if len(parts) != 2:
            raise ValueError(f"Malformed checksum line in {manifest_path}: {raw_line!r}")
        digest_hex, target = parts[0].strip().lower(), parts[1].strip().lstrip("*")
        entries[Path(target).as_posix()] = digest_hex
    return entries


def write_model_checksums(
    model_paths: list[str | Path],
    checksums_path: str | Path = DEFAULT_CHECKSUMS_PATH,
) -> Path:
    """Write a deterministic SHA-256 manifest for trained model artifacts."""
    manifest_path = Path(checksums_path)
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    lines: list[str] = []
    for mp in sorted((Path(p) for p in model_paths), key=_normalize_manifest_key):
        if not mp.is_file():
            raise FileNotFoundError(f"Model file not found for checksumming: {mp}")
        digest_hex = compute_file_sha256(mp)
        lines.append(f"{digest_hex}  {_normalize_manifest_key(mp)}")
    manifest_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return manifest_path


def load_verified_joblib(
    model_path: str | Path,
    checksums_path: str | Path = DEFAULT_CHECKSUMS_PATH,
    require_manifest: bool = False,
) -> Any:
    """Load a joblib artifact after verifying its SHA-256 digest against the manifest.

    If ``checksums_path`` exists, verification is always enforced strictly and raises
    ``ValueError`` on a missing entry or digest mismatch. When ``require_manifest=True``,
    a missing manifest raises ``FileNotFoundError``.
    """
    path = Path(model_path)
    if not path.is_file():
        raise FileNotFoundError(f"Model artifact not found: {path}")

    manifest_path = Path(checksums_path)
    if manifest_path.is_file():
        entries = parse_checksum_manifest(manifest_path)
        rel_key = _normalize_manifest_key(path)
        expected_hex = entries.get(rel_key) or entries.get(path.as_posix()) or entries.get(path.name)
        if expected_hex is None:
            raise ValueError(
                f"Model {rel_key!r} is missing from checksum manifest {manifest_path}."
            )
        actual_hex = compute_file_sha256(path)
        if actual_hex.lower() != expected_hex.lower():
            raise ValueError(
                f"SHA-256 mismatch for model {path}: expected {expected_hex}, got {actual_hex}."
            )
    elif require_manifest:
        raise FileNotFoundError(f"Required model checksum manifest not found: {manifest_path}")

    return joblib.load(path)
