# smart file organizer
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
from datetime import datetime
from pathlib import Path

LOG_FILENAME = ".organizer_history.json"

FILE_CATEGORIES: dict[str, set[str]] = {
    "Images": {".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp", ".svg", ".ico"},
    "Documents": {".pdf", ".doc", ".docx", ".txt", ".md", ".rtf", ".odt", ".csv", ".xlsx", ".pptx"},
    "Videos": {".mp4", ".mkv", ".avi", ".mov", ".wmv", ".flv", ".webm"},
    "Audio": {".mp3", ".wav", ".flac", ".aac", ".ogg", ".m4a"},
    "Archives": {".zip", ".rar", ".7z", ".tar", ".gz", ".bz2"},
    "Code": {".py", ".js", ".ts", ".html", ".css", ".java", ".c", ".cpp", ".json", ".xml", ".yml", ".yaml"},
}


def get_file_category(extension: str) -> str:
    """Return the category name for a file extension."""
    ext = extension.lower()
    for category, extensions in FILE_CATEGORIES.items():
        if ext in extensions:
            return category
    return "Others"


def compute_file_hash(file_path: Path, chunk_size: int = 65536) -> str:
    """Compute SHA-256 hash of a file's contents."""
    hasher = hashlib.sha256()
    with file_path.open("rb") as f:
        while chunk := f.read(chunk_size):
            hasher.update(chunk)
    return hasher.hexdigest()


def get_unique_destination(dest_path: Path, planned_targets: set[Path]) -> Path:
    """Return a non-colliding destination path by appending a counter if needed."""
    if not dest_path.exists() and dest_path not in planned_targets:
        return dest_path

    stem = dest_path.stem
    suffix = dest_path.suffix
    parent = dest_path.parent
    counter = 1
    while True:
        candidate = parent / f"{stem} ({counter}){suffix}"
        if not candidate.exists() and candidate not in planned_targets:
            return candidate
        counter += 1


def scan_and_plan(target_dir: Path) -> tuple[list[tuple[Path, Path]], dict[str, list[Path]]]:
    """Scan top-level files in target_dir, build move plan, and detect duplicates."""
    move_plan: list[tuple[Path, Path]] = []
    hash_map: dict[str, list[Path]] = {}
    planned_targets: set[Path] = set()

    for item in sorted(target_dir.iterdir()):
        if not item.is_file() or item.name == LOG_FILENAME:
            continue

        file_hash = compute_file_hash(item)
        hash_map.setdefault(file_hash, []).append(item)

        category = get_file_category(item.suffix)
        month_folder = datetime.fromtimestamp(item.stat().st_mtime).strftime("%Y-%m")
        dest_dir = target_dir / category / month_folder
        dest_path = get_unique_destination(dest_dir / item.name, planned_targets)

        planned_targets.add(dest_path)
        move_plan.append((item, dest_path))

    duplicates = {h: paths for h, paths in hash_map.items() if len(paths) > 1}
    return move_plan, duplicates


def print_duplicates(duplicates: dict[str, list[Path]]) -> None:
    """Display duplicate files grouped by content hash."""
    if not duplicates:
        print("No duplicate files found.")
        return

    print(f"\nFound {len(duplicates)} duplicate group(s) by content hash:")
    for file_hash, paths in duplicates.items():
        print(f"  Hash {file_hash[:12]}...:")
        for path in paths:
            print(f"    - {path.name}")


def execute_plan(target_dir: Path, move_plan: list[tuple[Path, Path]]) -> None:
    """Move files according to the plan and save a JSON undo record."""
    if not move_plan:
        print("No files to organize.")
        return

    history: list[dict[str, str]] = []
    for src, dst in move_plan:
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(src), str(dst))
        history.append({"src": str(src), "dst": str(dst)})
        print(f"Moved: {src.name} -> {dst.relative_to(target_dir)}")

    log_path = target_dir / LOG_FILENAME
    log_path.write_text(json.dumps(history, indent=2), encoding="utf-8")
    print(f"\nOrganized {len(history)} file(s). Undo log saved to {LOG_FILENAME}.")


def undo_last_run(target_dir: Path) -> None:
    """Undo the last organize run using the saved JSON record."""
    log_path = target_dir / LOG_FILENAME
    if not log_path.exists():
        print("No undo history found in this folder.")
        return

    history: list[dict[str, str]] = json.loads(log_path.read_text(encoding="utf-8"))
    restored = 0

    for entry in reversed(history):
        src = Path(entry["src"])
        dst = Path(entry["dst"])
        if not dst.exists():
            print(f"Skipping missing file: {dst}")
            continue

        restore_target = get_unique_destination(src, set())
        restore_target.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(dst), str(restore_target))
        restored += 1
        print(f"Restored: {dst.relative_to(target_dir)} -> {restore_target.name}")

    # Clean up empty directories created during organization
    for folder in sorted(target_dir.rglob("*"), reverse=True):
        if folder.is_dir():
            try:
                folder.rmdir()
            except OSError:
                pass

    log_path.unlink()
    print(f"\nUndo complete. Restored {restored} file(s).")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Smart File Organizer: sort files by type and month, detect duplicates, and undo."
    )
    parser.add_argument("folder", type=Path, help="Path to the folder to organize")
    parser.add_argument(
        "-p", "--preview", action="store_true", help="Preview the move plan without moving files"
    )
    parser.add_argument(
        "-u", "--undo", action="store_true", help="Undo the last organization run in this folder"
    )
    args = parser.parse_args()

    target_dir = args.folder.resolve()
    if not target_dir.is_dir():
        raise SystemExit(f"Error: '{target_dir}' is not a valid directory.")

    if args.undo:
        undo_last_run(target_dir)
        return

    move_plan, duplicates = scan_and_plan(target_dir)
    print_duplicates(duplicates)

    if args.preview:
        print("\n--- Preview Mode (no files moved) ---")
        if not move_plan:
            print("No files to move.")
        for src, dst in move_plan:
            print(f"  {src.name} -> {dst.relative_to(target_dir)}")
        return

    execute_plan(target_dir, move_plan)


if __name__ == "__main__":
    main()
