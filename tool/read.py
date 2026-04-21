from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


JsonObject = dict[str, Any]
MAX_LINE_LENGTH = 2000
DEFAULT_LINE_LIMIT = 2000
MAX_READ_BYTES = 128 * 1024

READ_SCHEMA: JsonObject = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "mode": {
            "type": "string",
            "enum": ["auto", "file", "directory", "wiki_page"],
            "default": "auto",
        },
        "path": {
            "type": "string",
            "description": "Workspace-relative path, absolute workspace path, or wiki page title.",
        },
        "offset": {
            "type": "integer",
            "minimum": 1,
            "default": 1,
            "description": "1-indexed line or directory-entry offset.",
        },
        "limit": {
            "type": "integer",
            "minimum": 1,
            "default": DEFAULT_LINE_LIMIT,
            "description": "Maximum lines or directory entries to return.",
        },
        "recursive": {
            "type": "boolean",
            "default": False,
            "description": "When reading a directory, include descendant entries.",
        },
    },
    "required": ["path"],
}


@dataclass(frozen=True)
class ReadResult:
    title: str
    output: str
    metadata: JsonObject = field(default_factory=dict)

    def observation(self) -> JsonObject:
        return {
            "title": self.title,
            "output": self.output,
            "metadata": self.metadata,
        }


class ReadTool:
    id = "read"
    parameters = READ_SCHEMA

    def __init__(self, workspace: Any) -> None:
        self.workspace = workspace

    def execute(self, args: JsonObject) -> ReadResult:
        workspace = self.workspace
        mode = str(args.get("mode", "auto"))
        offset = _positive_int(args.get("offset", 1), "offset")
        limit = _positive_int(args.get("limit", DEFAULT_LINE_LIMIT), "limit")
        recursive = bool(args.get("recursive", False))
        raw_path = str(args.get("path", "")).strip()
        if not raw_path:
            raise ValueError("read.path is required")

        if mode == "wiki_page":
            path = _resolve_wiki_page(workspace, raw_path)
            return _read_file(workspace, path, offset=offset, limit=limit, read_mode=mode)

        path = workspace.resolve_read_path(raw_path)
        if not path.exists():
            raise FileNotFoundError(f"path does not exist: {workspace.relative(path)}")

        if mode == "auto":
            mode = "directory" if path.is_dir() else "file"
        if mode == "directory":
            if not path.is_dir():
                raise ValueError(f"read mode directory requires a directory: {workspace.relative(path)}")
            return _read_directory(workspace, path, offset=offset, limit=limit, recursive=recursive)
        if mode == "file":
            if not path.is_file():
                raise ValueError(f"read mode file requires a file: {workspace.relative(path)}")
            return _read_file(workspace, path, offset=offset, limit=limit, read_mode=mode)

        raise ValueError(f"unsupported read mode: {mode}")


def _positive_int(value: Any, name: str) -> int:
    try:
        result = int(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be a positive integer") from exc
    if result < 1:
        raise ValueError(f"{name} must be a positive integer")
    return result


def _read_directory(
    workspace: Any,
    path: Path,
    *,
    offset: int,
    limit: int,
    recursive: bool,
) -> ReadResult:
    if recursive:
        entries = [
            _format_directory_entry(path, item)
            for item in sorted(path.rglob("*"), key=lambda value: value.relative_to(path).as_posix())
        ]
    else:
        entries = [_format_directory_entry(path, item) for item in sorted(path.iterdir(), key=lambda value: value.name)]

    start = offset - 1
    selected = entries[start : start + limit]
    truncated = start + len(selected) < len(entries)
    rel = workspace.relative(path)
    output = "\n".join(
        [
            f"<path>{rel}</path>",
            "<type>directory</type>",
            "<entries>",
            *selected,
            "</entries>",
            f"({len(selected)} of {len(entries)} entries; offset={offset}; truncated={str(truncated).lower()})",
        ]
    )
    return ReadResult(
        title=rel,
        output=output,
        metadata={
            "mode": "directory",
            "path": rel,
            "entries": selected,
            "truncated": truncated,
        },
    )


def _format_directory_entry(base: Path, item: Path) -> str:
    suffix = "/" if item.is_dir() else ""
    return item.relative_to(base).as_posix() + suffix


def _read_file(workspace: Any, path: Path, *, offset: int, limit: int, read_mode: str) -> ReadResult:
    rel = workspace.relative(path)
    raw_lines = path.read_text(encoding="utf-8").splitlines()
    if offset > len(raw_lines) and not (offset == 1 and not raw_lines):
        raise ValueError(f"offset {offset} is outside file range for {rel} ({len(raw_lines)} lines)")

    start = offset - 1
    selected: list[str] = []
    bytes_used = 0
    byte_cut = False
    for line in raw_lines[start:]:
        if len(selected) >= limit:
            break
        display = line
        if len(display) > MAX_LINE_LENGTH:
            display = display[:MAX_LINE_LENGTH] + f"... (line truncated to {MAX_LINE_LENGTH} chars)"
        line_bytes = len(display.encode("utf-8")) + 1
        if bytes_used + line_bytes > MAX_READ_BYTES:
            byte_cut = True
            break
        selected.append(display)
        bytes_used += line_bytes

    rendered = [f"{index}: {line}" for index, line in enumerate(selected, start=offset)]
    more_lines = start + len(selected) < len(raw_lines)
    truncated = more_lines or byte_cut
    output = "\n".join(
        [
            f"<path>{rel}</path>",
            "<type>file</type>",
            "<content>",
            *rendered,
            "</content>",
            f"({len(selected)} of {len(raw_lines)} lines; offset={offset}; truncated={str(truncated).lower()})",
        ]
    )
    return ReadResult(
        title=rel,
        output=output,
        metadata={
            "mode": read_mode,
            "path": rel,
            "lines": len(raw_lines),
            "truncated": truncated,
        },
    )


def _resolve_wiki_page(workspace: Any, target: str) -> Path:
    direct = Path(target)
    candidates: list[Path] = []
    if direct.is_absolute():
        candidates.append(direct)
    else:
        stripped = target[5:] if target.startswith("wiki/") else target
        candidates.append(workspace.wiki / stripped)
        if not stripped.endswith(".md"):
            candidates.append(workspace.wiki / f"{stripped}.md")

    for candidate in candidates:
        try:
            resolved = workspace.ensure_inside_root(candidate)
        except ValueError:
            continue
        if resolved.exists() and resolved.is_file():
            try:
                resolved.relative_to(workspace.wiki)
            except ValueError:
                continue
            return resolved

    normalized = _normalize_lookup_key(target)
    for page in workspace.wiki_markdown():
        text = page.read_text(encoding="utf-8")
        keys = {
            _normalize_lookup_key(page.stem),
            _normalize_lookup_key(page.relative_to(workspace.wiki).with_suffix("").as_posix()),
            _normalize_lookup_key(workspace.relative(page)),
            _normalize_lookup_key(_frontmatter_title(text)),
        }
        keys.update(_normalize_lookup_key(alias) for alias in _frontmatter_aliases(text))
        if normalized in keys:
            return page
    raise FileNotFoundError(f"wiki page not found: {target}")


def _frontmatter_title(text: str) -> str:
    match = re.search(r"^title:\s*(.+?)\s*$", text, flags=re.MULTILINE)
    if not match:
        h1 = re.search(r"^#\s+(.+?)\s*$", text, flags=re.MULTILINE)
        return h1.group(1).strip() if h1 else ""
    value = match.group(1).strip()
    return value.strip("\"'")


def _frontmatter_aliases(text: str) -> list[str]:
    block = _frontmatter_block(text)
    if not block:
        return []
    aliases: list[str] = []
    lines = block.splitlines()
    for index, line in enumerate(lines):
        if not re.match(r"^aliases:\s*", line):
            continue
        inline = line.split(":", 1)[1].strip()
        if inline.startswith("[") and inline.endswith("]"):
            return [item.strip().strip("\"'") for item in inline[1:-1].split(",") if item.strip()]
        for child in lines[index + 1 :]:
            if child and not child.startswith((" ", "\t")):
                break
            stripped = child.strip()
            if stripped.startswith("- "):
                aliases.append(stripped[2:].strip().strip("\"'"))
        break
    return aliases


def _frontmatter_block(text: str) -> str:
    match = re.match(r"^---\n(.*?)\n---\n", text, flags=re.DOTALL)
    return match.group(1) if match else ""


def _normalize_lookup_key(value: str) -> str:
    value = value.strip().lower()
    value = re.sub(r"\.md$", "", value)
    value = value.removeprefix("wiki/")
    value = re.sub(r"[^a-z0-9/ -]+", "", value)
    value = re.sub(r"\s+", " ", value)
    return value
