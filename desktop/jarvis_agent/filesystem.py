"""Scoped file operations that reject traversal and sensitive locations."""

from __future__ import annotations

import os
import shutil
from pathlib import Path
from typing import Any

MAX_TEXT_BYTES = 2 * 1024 * 1024
PROTECTED_NAMES = {
    ".ssh", ".gnupg", ".config", ".mozilla", ".pki", ".aws", ".azure",
    ".kube", "keyrings", "credentials", "passwords", "login data",
}


class FileScopeError(PermissionError):
    pass


def _is_within(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
        return True
    except ValueError:
        return False


class ScopedFiles:
    def __init__(self, roots: list[str]) -> None:
        self.roots = [Path(value).expanduser().resolve() for value in roots]

    def resolve(self, raw: str, *, must_exist: bool = False) -> Path:
        candidate = Path(raw).expanduser()
        if not candidate.is_absolute():
            raise FileScopeError("Use a full path inside an approved directory")
        try:
            resolved = candidate.resolve(strict=must_exist)
        except FileNotFoundError:
            raise FileScopeError("The requested path does not exist") from None
        if not any(_is_within(resolved, root) for root in self.roots):
            raise FileScopeError("The path is outside approved directories")
        if any(part.lower() in PROTECTED_NAMES for part in resolved.parts):
            raise FileScopeError("Sensitive locations are outside JARVIS file access")
        if must_exist and not resolved.exists():
            raise FileScopeError("The requested path does not exist")
        return resolved

    def list(self, path: str) -> list[dict[str, Any]]:
        folder = self.resolve(path, must_exist=True)
        if not folder.is_dir():
            raise FileScopeError("The path is not a directory")
        entries: list[dict[str, Any]] = []
        for child in sorted(folder.iterdir(), key=lambda item: item.name.lower())[:500]:
            try:
                resolved = self.resolve(str(child), must_exist=True)
                stat = resolved.stat()
            except (OSError, FileScopeError):
                continue
            entries.append({"name": child.name, "path": str(resolved), "directory": resolved.is_dir(), "size": stat.st_size, "modified_at": stat.st_mtime})
        return entries

    def search(self, root: str, query: str, max_results: int = 100) -> list[dict[str, Any]]:
        start = self.resolve(root, must_exist=True)
        if not start.is_dir():
            raise FileScopeError("The search root is not a directory")
        needle = query.casefold().strip()
        if not needle or len(needle) > 128:
            raise ValueError("Search text must be 1 to 128 characters")
        results = []
        for current, dirs, files in os.walk(start, followlinks=False):
            dirs[:] = [name for name in dirs if name.lower() not in PROTECTED_NAMES]
            for name in dirs + files:
                if needle in name.casefold():
                    path = Path(current) / name
                    try:
                        resolved = self.resolve(str(path), must_exist=True)
                    except (FileScopeError, OSError):
                        continue
                    results.append({"name": name, "path": str(resolved), "directory": resolved.is_dir()})
                    if len(results) >= min(max_results, 500):
                        return results
        return results

    def read_text(self, path: str) -> str:
        target = self.resolve(path, must_exist=True)
        if not target.is_file() or target.stat().st_size > MAX_TEXT_BYTES:
            raise FileScopeError("Only ordinary text files up to 2 MiB can be read")
        raw = target.read_bytes()
        if b"\0" in raw:
            raise FileScopeError("Binary files are not available through the text reader")
        return raw.decode("utf-8")

    def create_text(self, path: str, content: str) -> dict[str, Any]:
        target = self.resolve(path)
        if target.exists():
            raise FileScopeError("The destination already exists")
        encoded = content.encode("utf-8")
        if len(encoded) > MAX_TEXT_BYTES:
            raise FileScopeError("The file is larger than 2 MiB")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(encoded)
        return {"path": str(target), "bytes": len(encoded), "created": target.is_file()}

    def copy(self, source: str, destination: str) -> dict[str, Any]:
        src = self.resolve(source, must_exist=True)
        dst = self.resolve(destination)
        if dst.exists():
            raise FileScopeError("The destination already exists")
        if src.is_dir():
            shutil.copytree(src, dst, symlinks=True)
        else:
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst, follow_symlinks=False)
        return {"source": str(src), "destination": str(dst), "verified": dst.exists()}

    def move(self, source: str, destination: str) -> dict[str, Any]:
        src = self.resolve(source, must_exist=True)
        dst = self.resolve(destination)
        if dst.exists():
            raise FileScopeError("The destination already exists")
        if src.is_dir() and _is_within(dst, src):
            raise FileScopeError("A directory cannot be moved inside itself")
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(src), str(dst))
        return {"source": str(src), "destination": str(dst), "verified": dst.exists() and not src.exists()}

    def delete(self, path: str) -> dict[str, Any]:
        target = self.resolve(path, must_exist=True)
        if target.is_dir():
            raise FileScopeError("Folder deletion is disabled; delete individual files only")
        target.unlink()
        return {"path": str(target), "deleted": not target.exists()}
