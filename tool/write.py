from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any


JsonObject = dict[str, Any]

WRITE_SCHEMA: JsonObject = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "mode": {
            "type": "string",
            "enum": ["create", "overwrite", "append", "replace_section"],
        },
        "path": {
            "type": "string",
            "description": "Path under wiki/. Both wiki/foo.md and foo.md are accepted.",
        },
        "content": {
            "type": "string",
            "description": "Full page content, appended text, or replacement section body.",
        },
        "heading": {
            "type": "string",
            "description": "Markdown heading to replace when mode is replace_section.",
        },
        "create_if_missing": {
            "type": "boolean",
            "default": True,
            "description": "For replace_section, append the section if the heading is missing.",
        },
    },
    "required": ["mode", "path", "content"],
}


@dataclass(frozen=True)
class WriteResult:
    title: str
    output: str
    metadata: JsonObject = field(default_factory=dict)


class WriteTool:
    id = "write"
    parameters = WRITE_SCHEMA

    def __init__(self, workspace: Any) -> None:
        self.workspace = workspace

    def execute(self, args: JsonObject) -> WriteResult:
        workspace = self.workspace
        mode = str(args.get("mode", "")).strip()
        raw_content = args.get("content")
        if mode not in {"create", "overwrite", "append", "replace_section"}:
            raise ValueError(f"unsupported write mode: {mode}")
        if not isinstance(raw_content, str):
            raise ValueError("write.content must be a string")
        path = workspace.resolve_wiki_write_path(str(args.get("path", "")))
        before = path.read_text(encoding="utf-8") if path.exists() else None

        if mode == "create":
            if path.exists():
                raise FileExistsError(f"wiki page already exists: {workspace.relative(path)}")
            after = _ensure_trailing_newline(raw_content)
        elif mode == "overwrite":
            after = _ensure_trailing_newline(raw_content)
        elif mode == "append":
            prefix = before or ""
            separator = "" if not prefix or prefix.endswith("\n") else "\n"
            after = _ensure_trailing_newline(prefix + separator + raw_content)
        else:
            if before is None:
                raise FileNotFoundError(f"replace_section requires an existing page: {workspace.relative(path)}")
            heading = str(args.get("heading", "")).strip()
            if not heading:
                raise ValueError("write.heading is required for replace_section")
            after = _replace_section(
                before,
                heading=heading,
                content=raw_content,
                create_if_missing=bool(args.get("create_if_missing", True)),
            )

        changed = before != after
        if changed:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(after, encoding="utf-8")

        return WriteResult(
            title=workspace.relative(path),
            output="Wrote wiki file." if changed else "No changes; wiki file already matched.",
            metadata={
                "mode": mode,
                "path": workspace.relative(path),
                "changed": changed,
                "existed": before is not None,
                "bytes": len(after.encode("utf-8")),
            },
        )


def _ensure_trailing_newline(content: str) -> str:
    return content if content.endswith("\n") else content + "\n"


HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")


def _replace_section(text: str, *, heading: str, content: str, create_if_missing: bool) -> str:
    lines = text.splitlines()
    target = _normalize_heading(heading)
    start: int | None = None
    level = 0

    for index, line in enumerate(lines):
        parsed = _parse_heading(line)
        if not parsed:
            continue
        current_level, current_text = parsed
        if _normalize_heading(current_text) == target or _normalize_heading(line) == target:
            start = index
            level = current_level
            break

    if start is None:
        if not create_if_missing:
            raise ValueError(f"section heading not found: {heading}")
        new_heading = heading if heading.lstrip().startswith("#") else f"## {heading}"
        body = _ensure_trailing_newline(content).rstrip("\n")
        suffix = "\n" if text.endswith("\n") else "\n\n"
        return _ensure_trailing_newline(text.rstrip("\n") + suffix + new_heading + "\n\n" + body)

    end = len(lines)
    for index in range(start + 1, len(lines)):
        parsed = _parse_heading(lines[index])
        if parsed and parsed[0] <= level:
            end = index
            break

    replacement_text = content.rstrip("\n")
    if replacement_text.lstrip().startswith("#"):
        replacement = replacement_text.splitlines()
    else:
        replacement = [lines[start], "", *replacement_text.splitlines()]
    merged = [*lines[:start], *replacement, *lines[end:]]
    return _ensure_trailing_newline("\n".join(merged))


def _parse_heading(line: str) -> tuple[int, str] | None:
    match = HEADING_RE.match(line.strip())
    if not match:
        return None
    return len(match.group(1)), match.group(2).strip()


def _normalize_heading(value: str) -> str:
    parsed = _parse_heading(value)
    if parsed:
        value = parsed[1]
    value = value.strip().lower()
    value = re.sub(r"\s+", " ", value)
    return value
