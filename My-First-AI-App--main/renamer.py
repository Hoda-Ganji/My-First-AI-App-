"""Core logic for scanning and renaming Revit family (.rfa) files."""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum
from pathlib import Path

RFA_EXTENSION = ".rfa"
NORMALIZE_PATTERN = re.compile(r"[\s\-–—−]+")


class RenameStatus(str, Enum):
    UNCHANGED = "unchanged"
    WILL_RENAME = "will_rename"
    COLLISION = "collision"
    TARGET_EXISTS = "target_exists"


@dataclass
class RenameEntry:
    original_path: Path
    original_name: str
    proposed_name: str
    status: RenameStatus

    @property
    def will_change(self) -> bool:
        return self.status == RenameStatus.WILL_RENAME


@dataclass
class ApplyResult:
    original_name: str
    new_name: str
    status: str
    error: str | None = None


def normalize_name(stem: str) -> str:
    """Replace spaces and dash-like characters with underscores."""
    return NORMALIZE_PATTERN.sub("_", stem)


def _is_rfa_file(path: Path) -> bool:
    return path.is_file() and path.suffix.lower() == RFA_EXTENSION


def scan_rfa_files(folder: str | Path, include_subfolders: bool = False) -> list[Path]:
    """Return .rfa files in the given folder."""
    root = Path(folder)
    if not root.is_dir():
        raise NotADirectoryError(f"Folder not found or not a directory: {folder}")

    if include_subfolders:
        files = [p for p in root.rglob("*") if _is_rfa_file(p)]
    else:
        files = [p for p in root.iterdir() if _is_rfa_file(p)]

    return sorted(files, key=lambda p: p.name.lower())


def build_rename_plan(
    folder: str | Path,
    include_subfolders: bool = False,
) -> list[RenameEntry]:
    """Build a rename plan for all .rfa files in the folder."""
    files = scan_rfa_files(folder, include_subfolders=include_subfolders)
    existing_names = {p.name for p in files}

    entries: list[RenameEntry] = []
    proposed_targets: dict[str, list[Path]] = {}

    for path in files:
        original_name = path.name
        stem = path.stem
        proposed_stem = normalize_name(stem)
        proposed_name = proposed_stem + RFA_EXTENSION

        if original_name == proposed_name:
            status = RenameStatus.UNCHANGED
        else:
            proposed_targets.setdefault(proposed_name, []).append(path)
            if proposed_name in existing_names and proposed_name != original_name:
                status = RenameStatus.TARGET_EXISTS
            else:
                status = RenameStatus.WILL_RENAME

        entries.append(
            RenameEntry(
                original_path=path,
                original_name=original_name,
                proposed_name=proposed_name,
                status=status,
            )
        )

    for entry in entries:
        if entry.status != RenameStatus.WILL_RENAME:
            continue
        sources = proposed_targets.get(entry.proposed_name, [])
        if len(sources) > 1:
            entry.status = RenameStatus.COLLISION

    return entries


def has_blocking_issues(entries: list[RenameEntry]) -> bool:
    """Return True if any entry has a collision or target-exists conflict."""
    return any(
        e.status in (RenameStatus.COLLISION, RenameStatus.TARGET_EXISTS)
        for e in entries
    )


def get_renames_to_apply(entries: list[RenameEntry]) -> list[RenameEntry]:
    """Return only entries that are safe to rename."""
    return [e for e in entries if e.status == RenameStatus.WILL_RENAME]


def apply_renames(entries: list[RenameEntry]) -> list[ApplyResult]:
    """Rename files in place. Stops on first failure."""
    to_apply = get_renames_to_apply(entries)
    results: list[ApplyResult] = []

    for entry in to_apply:
        src = entry.original_path
        dst = src.with_name(entry.proposed_name)
        try:
            src.rename(dst)
            results.append(
                ApplyResult(
                    original_name=entry.original_name,
                    new_name=entry.proposed_name,
                    status="renamed",
                )
            )
        except OSError as exc:
            results.append(
                ApplyResult(
                    original_name=entry.original_name,
                    new_name=entry.proposed_name,
                    status="failed",
                    error=str(exc),
                )
            )
            break

    return results
