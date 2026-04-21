from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .llm import LLMClient, Message
from tool.read import READ_SCHEMA, ReadTool
from tool.write import WRITE_SCHEMA, WriteTool


JsonObject = dict[str, Any]
WIKILINK_RE = re.compile(r"\[\[([^\]|#]+)(?:#[^\]|]+)?(?:\|[^\]]+)?\]\]")


@dataclass(frozen=True)
class CompileSettings:
    max_rounds: int = 2
    repair_rounds: int = 1
    source_line_limit: int = 2000


@dataclass(frozen=True)
class WikiIssue:
    severity: str
    code: str
    message: str
    path: str = ""

    def to_json(self) -> JsonObject:
        return {
            "severity": self.severity,
            "code": self.code,
            "path": self.path,
            "message": self.message,
        }


@dataclass(frozen=True)
class WikiCheckResult:
    issues: list[WikiIssue]

    @property
    def passed(self) -> bool:
        return not any(issue.severity == "error" for issue in self.issues)

    def to_json(self) -> JsonObject:
        return {
            "passed": self.passed,
            "issues": [issue.to_json() for issue in self.issues],
        }


@dataclass(frozen=True)
class WriteRecord:
    phase: str
    path: str
    mode: str
    changed: bool
    ok: bool
    message: str

    def to_json(self) -> JsonObject:
        return {
            "phase": self.phase,
            "path": self.path,
            "mode": self.mode,
            "changed": self.changed,
            "ok": self.ok,
            "message": self.message,
        }


@dataclass
class CompileReport:
    rounds: int = 0
    stop_reason: str = ""
    source_paths: list[str] = field(default_factory=list)
    writes: list[WriteRecord] = field(default_factory=list)
    checks: WikiCheckResult = field(default_factory=lambda: WikiCheckResult([]))

    @property
    def passed(self) -> bool:
        return self.checks.passed

    def to_json(self) -> JsonObject:
        return {
            "rounds": self.rounds,
            "stop_reason": self.stop_reason,
            "source_paths": self.source_paths,
            "writes": [record.to_json() for record in self.writes],
            "checks": self.checks.to_json(),
        }


class Workspace:
    def __init__(self, root: Path | str) -> None:
        self.root = Path(root).expanduser().resolve()
        self.raw = self.root / "raw"
        self.wiki = self.root / "wiki"

    def relative(self, path: Path) -> str:
        try:
            return path.resolve().relative_to(self.root).as_posix()
        except ValueError:
            return path.as_posix()

    def ensure_inside_root(self, path: Path) -> Path:
        resolved = path.expanduser().resolve()
        try:
            resolved.relative_to(self.root)
        except ValueError as exc:
            raise ValueError(f"path is outside the Memoria workspace: {path}") from exc
        return resolved

    def resolve_read_path(self, raw_path: str) -> Path:
        candidate = Path(raw_path).expanduser()
        if not candidate.is_absolute():
            candidate = self.root / candidate
        return self.ensure_inside_root(candidate)

    def resolve_wiki_write_path(self, raw_path: str) -> Path:
        path = raw_path.strip()
        if path.startswith("wiki/"):
            path = path[5:]
        candidate = Path(path)
        if candidate.is_absolute():
            resolved = self.ensure_inside_root(candidate)
        else:
            resolved = (self.wiki / candidate).resolve()
        try:
            resolved.relative_to(self.wiki)
        except ValueError as exc:
            raise ValueError(f"write path must stay under wiki/: {raw_path}") from exc
        if resolved.suffix not in {".md", ".json"}:
            raise ValueError("write path must end in .md or .json")
        return resolved

    def raw_sources(self) -> list[Path]:
        if not self.raw.exists():
            return []
        return sorted(
            path
            for path in self.raw.rglob("*")
            if path.is_file() and path.suffix.lower() in {".md", ".json"}
        )

    def wiki_markdown(self) -> list[Path]:
        if not self.wiki.exists():
            return []
        return sorted(
            path
            for path in self.wiki.rglob("*.md")
            if path.is_file() and path.name not in {"_index.md", "_log.md"}
        )

    def ensure_layout(self) -> None:
        for path in [
            self.raw / "md",
            self.raw / "json",
            self.wiki / "sources",
            self.wiki / "concepts",
            self.wiki / "entities",
            self.wiki / "projects",
            self.wiki / "timelines",
            self.wiki / "analyses",
        ]:
            path.mkdir(parents=True, exist_ok=True)


def tool_schemas() -> JsonObject:
    return {
        "read": READ_SCHEMA,
        "write": WRITE_SCHEMA,
    }


class WikiCompiler:
    def __init__(
        self,
        root: Path | str,
        llm: LLMClient,
        *,
        settings: CompileSettings | None = None,
    ) -> None:
        self.workspace = Workspace(root)
        self.workspace.ensure_layout()
        self.llm = llm
        self.settings = settings or CompileSettings()
        self.read = ReadTool(self.workspace)
        self.write = WriteTool(self.workspace)

    def compile(self) -> CompileReport:
        report = CompileReport()
        source_packet = self._read_source_packet()
        report.source_paths = list(source_packet["source_paths"])

        understanding = self._ask_json(
            [
                self._system_message(),
                {
                    "role": "user",
                    "content": self._pass1_prompt(source_packet),
                },
            ]
        )
        wiki_context = self._read_wiki_context()
        planned = self._ask_json(
            [
                self._system_message(),
                {
                    "role": "user",
                    "content": self._pass2_prompt(
                        source_packet=source_packet,
                        understanding=understanding,
                        wiki_context=wiki_context,
                    ),
                },
            ]
        )

        report.rounds = 1
        compile_writes = self._apply_writes(planned, phase="compile")
        report.writes.extend(compile_writes)
        report.checks = self.check_wiki()

        if report.checks.passed:
            report.stop_reason = "done"
            return report
        if not any(record.changed for record in compile_writes):
            report.stop_reason = "no_changes"
            return report
        if report.rounds >= self.settings.max_rounds or self.settings.repair_rounds <= 0:
            report.stop_reason = "max_rounds"
            return report

        for repair_index in range(self.settings.repair_rounds):
            if report.rounds >= self.settings.max_rounds:
                report.stop_reason = "max_rounds"
                break
            repair_plan = self._ask_json(
                [
                    self._system_message(),
                    {
                        "role": "user",
                        "content": self._repair_prompt(
                            source_packet=source_packet,
                            understanding=understanding,
                            wiki_context=self._read_wiki_context(),
                            checks=report.checks,
                            repair_index=repair_index,
                        ),
                    },
                ]
            )
            repair_writes = self._apply_writes(repair_plan, phase="repair")
            report.rounds += 1
            report.writes.extend(repair_writes)
            report.checks = self.check_wiki()

            if not any(record.changed for record in repair_writes):
                report.stop_reason = "no_changes"
                break
            if report.checks.passed:
                report.stop_reason = "done_after_repair"
                break
            report.stop_reason = "compile_and_repair_done"
            break

        if not report.stop_reason:
            report.stop_reason = "compile_and_repair_done"
        return report

    def check_wiki(self) -> WikiCheckResult:
        issues: list[WikiIssue] = []
        raw_sources = self.workspace.raw_sources()
        wiki_pages = self.workspace.wiki_markdown()
        wiki_text = "\n".join(_read_text(page) for page in wiki_pages)

        index_path = self.workspace.wiki / "index.md"
        if not index_path.exists():
            issues.append(
                WikiIssue(
                    "error",
                    "missing_index",
                    "wiki/index.md is required for V1 compiler completion.",
                    "wiki/index.md",
                )
            )

        for source in raw_sources:
            rel = self.workspace.relative(source)
            if rel not in wiki_text:
                issues.append(
                    WikiIssue(
                        "error",
                        "uncovered_source",
                        f"Raw source is not referenced by any wiki markdown page: {rel}",
                        rel,
                    )
                )

        if not any(page.parent.name == "sources" for page in wiki_pages):
            issues.append(WikiIssue("error", "missing_source_pages", "At least one wiki source page is required.", "wiki/sources"))
        if not any(page.parent.name == "concepts" for page in wiki_pages):
            issues.append(WikiIssue("error", "missing_concept_pages", "At least one wiki concept page is required.", "wiki/concepts"))

        lookup = _build_page_lookup(self.workspace, wiki_pages)
        for page in wiki_pages:
            text = _read_text(page)
            for target in sorted(set(WIKILINK_RE.findall(text))):
                if _normalize_link(target) not in lookup:
                    issues.append(
                        WikiIssue(
                            "error",
                            "broken_wikilink",
                            f"Unresolved wikilink: [[{target}]]",
                            self.workspace.relative(page),
                        )
                    )

        titles: dict[str, list[str]] = {}
        for page in wiki_pages:
            title = _page_title(page)
            key = _normalize_link(title)
            if key:
                titles.setdefault(key, []).append(self.workspace.relative(page))
        for key, paths in titles.items():
            if len(paths) > 1:
                issues.append(
                    WikiIssue(
                        "warn",
                        "duplicate_title",
                        f"Multiple wiki pages share the title key `{key}`: {', '.join(paths)}",
                        paths[0],
                    )
                )

        return WikiCheckResult(issues)

    def _read_source_packet(self) -> JsonObject:
        raw_tree = self.read.execute({"mode": "directory", "path": "raw", "recursive": True}).observation()
        sources: list[JsonObject] = []
        for source in self.workspace.raw_sources():
            result = self.read.execute(
                {
                    "mode": "file",
                    "path": self.workspace.relative(source),
                    "limit": self.settings.source_line_limit,
                }
            )
            sources.append({"path": self.workspace.relative(source), "read": result.observation()})
        return {
            "raw_tree": raw_tree,
            "source_paths": [item["path"] for item in sources],
            "sources": sources,
        }

    def _read_wiki_context(self) -> JsonObject:
        wiki_dir = self.workspace.wiki
        wiki_dir.mkdir(parents=True, exist_ok=True)
        context: JsonObject = {
            "wiki_tree": self.read.execute({"mode": "directory", "path": "wiki", "recursive": True}).observation(),
            "index": None,
        }
        index_path = self.workspace.root / "wiki/index.md"
        if index_path.exists():
            context["index"] = self.read.execute({"mode": "file", "path": "wiki/index.md", "limit": 800}).observation()
        return context

    def _apply_writes(self, data: JsonObject, *, phase: str) -> list[WriteRecord]:
        records: list[WriteRecord] = []
        for action in _extract_write_actions(data):
            args = action.get("args", action)
            path = str(args.get("path", ""))
            mode = str(args.get("mode", ""))
            try:
                result = self.write.execute(args)
            except Exception as exc:
                records.append(
                    WriteRecord(
                        phase=phase,
                        path=path,
                        mode=mode,
                        changed=False,
                        ok=False,
                        message=str(exc),
                    )
                )
                continue
            records.append(
                WriteRecord(
                    phase=phase,
                    path=str(result.metadata.get("path", path)),
                    mode=mode,
                    changed=bool(result.metadata.get("changed", False)),
                    ok=True,
                    message=result.output,
                )
            )
        return records

    def _ask_json(self, messages: list[Message]) -> JsonObject:
        return _parse_json_object(self.llm.complete(messages))

    def _system_message(self) -> Message:
        return {
            "role": "system",
            "content": (
                "You are the Memoria V1 wiki compiler. You can only produce JSON instructions "
                "for the read/write-only framework. Follow this skill exactly:\n\n"
                + self._skill_text()
            ),
        }

    def _skill_text(self) -> str:
        skill_path = self.workspace.root / "skill" / "wikigenerate_skill.md"
        if skill_path.exists():
            text = skill_path.read_text(encoding="utf-8").strip()
            if text:
                return text
        schema_path = self.workspace.root / "schema" / "wiki.md"
        if schema_path.exists():
            return schema_path.read_text(encoding="utf-8")
        return "Compile raw markdown/json sources into an interlinked wiki."

    def _pass1_prompt(self, source_packet: JsonObject) -> str:
        return (
            "Pass 1: read raw sources and produce intermediate understanding only. "
            "Do not ask to write files in this pass.\n\n"
            "Return JSON with this shape:\n"
            '{"sources":[{"path":"raw/md/example.md","summary":"...","key_concepts":["..."],'
            '"possible_links":["..."],"source_page_title":"..."}]}\n\n'
            f"Source packet:\n{json.dumps(source_packet, indent=2, ensure_ascii=False)}"
        )

    def _pass2_prompt(
        self,
        *,
        source_packet: JsonObject,
        understanding: JsonObject,
        wiki_context: JsonObject,
    ) -> str:
        return (
            "Pass 2 and Pass 3: plan the wiki pages, then return write actions. "
            "Use only the write tool modes create, overwrite, append, replace_section. "
            "The completion standard requires wiki/index.md, at least one source page, at least one concept page, "
            "and every raw source path referenced in wiki markdown.\n\n"
            "Return JSON with this shape:\n"
            '{"writes":[{"mode":"create","path":"wiki/index.md","content":"# Memoria Wiki Index\\n..."},'
            '{"mode":"replace_section","path":"wiki/concepts/example.md","heading":"Evidence","content":"- ..."}]}\n\n'
            f"Raw source paths:\n{json.dumps(source_packet['source_paths'], indent=2, ensure_ascii=False)}\n\n"
            f"Intermediate understanding:\n{json.dumps(understanding, indent=2, ensure_ascii=False)}\n\n"
            f"Existing wiki context:\n{json.dumps(wiki_context, indent=2, ensure_ascii=False)}"
        )

    def _repair_prompt(
        self,
        *,
        source_packet: JsonObject,
        understanding: JsonObject,
        wiki_context: JsonObject,
        checks: WikiCheckResult,
        repair_index: int,
    ) -> str:
        return (
            f"Pass 4 repair round {repair_index + 1}: fix only the listed check issues. "
            "Do not redesign the whole wiki. Return write actions only; if no useful change is possible, return {\"writes\":[]}.\n\n"
            f"Checks:\n{json.dumps(checks.to_json(), indent=2, ensure_ascii=False)}\n\n"
            f"Raw source paths:\n{json.dumps(source_packet['source_paths'], indent=2, ensure_ascii=False)}\n\n"
            f"Intermediate understanding:\n{json.dumps(understanding, indent=2, ensure_ascii=False)}\n\n"
            f"Current wiki context:\n{json.dumps(wiki_context, indent=2, ensure_ascii=False)}"
        )


def _extract_write_actions(data: JsonObject) -> list[JsonObject]:
    raw_actions: Any
    if "writes" in data:
        raw_actions = data["writes"]
    elif "actions" in data:
        raw_actions = data["actions"]
    elif "tool_calls" in data:
        raw_actions = [
            item.get("args", item)
            for item in data["tool_calls"]
            if isinstance(item, dict) and item.get("tool") == "write"
        ]
    else:
        raw_actions = []
    if not isinstance(raw_actions, list):
        raise ValueError("LLM JSON must contain a list under writes/actions/tool_calls")
    return [item for item in raw_actions if isinstance(item, dict)]


def _parse_json_object(text: str) -> JsonObject:
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        fenced = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, flags=re.DOTALL)
        if fenced:
            data = json.loads(fenced.group(1))
        else:
            start = text.find("{")
            end = text.rfind("}")
            if start == -1 or end == -1 or end <= start:
                raise
            data = json.loads(text[start : end + 1])
    if not isinstance(data, dict):
        raise ValueError("LLM response must be a JSON object")
    return data


def _read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _build_page_lookup(workspace: Workspace, pages: list[Path]) -> set[str]:
    lookup: set[str] = set()
    for page in pages:
        text = _read_text(page)
        rel_wiki = page.relative_to(workspace.wiki).as_posix()
        rel_root = workspace.relative(page)
        title = _page_title_from_text(page, text)
        values = [
            title,
            page.stem,
            rel_wiki,
            rel_wiki.removesuffix(".md"),
            rel_root,
            rel_root.removesuffix(".md"),
            *_page_aliases(text),
        ]
        for value in values:
            key = _normalize_link(value)
            if key:
                lookup.add(key)
    return lookup


def _page_title(path: Path) -> str:
    text = _read_text(path)
    return _page_title_from_text(path, text)


def _page_title_from_text(path: Path, text: str) -> str:
    frontmatter = re.search(r"^---\n(.*?)\n---\n", text, flags=re.DOTALL)
    if frontmatter:
        match = re.search(r"^title:\s*(.+?)\s*$", frontmatter.group(1), flags=re.MULTILINE)
        if match:
            return match.group(1).strip().strip("\"'")
    h1 = re.search(r"^#\s+(.+?)\s*$", text, flags=re.MULTILINE)
    if h1:
        return h1.group(1).strip()
    return path.stem.replace("-", " ").title()


def _page_aliases(text: str) -> list[str]:
    frontmatter = re.search(r"^---\n(.*?)\n---\n", text, flags=re.DOTALL)
    if not frontmatter:
        return []
    aliases: list[str] = []
    lines = frontmatter.group(1).splitlines()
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


def _normalize_link(value: str) -> str:
    value = value.strip().replace("\\", "/")
    value = re.sub(r"\.md$", "", value, flags=re.IGNORECASE)
    if value.startswith("wiki/"):
        value = value[5:]
    value = value.lower()
    value = re.sub(r"[^a-z0-9/ -]+", "", value)
    value = re.sub(r"\s+", " ", value)
    return value
