from __future__ import annotations

import argparse
import hashlib
import json
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


ROOT_DIR = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT_DIR / "raw"
WIKI_DIR = ROOT_DIR / "wiki"

PAGE_DIRS = {
    "source": WIKI_DIR / "sources",
    "entity": WIKI_DIR / "entities",
    "concept": WIKI_DIR / "concepts",
    "project": WIKI_DIR / "projects",
    "timeline": WIKI_DIR / "timelines",
    "analysis": WIKI_DIR / "analyses",
}


@dataclass
class Page:
    path: Path
    metadata: dict[str, Any]
    body: str
    text: str

    @property
    def rel_root(self) -> str:
        return self.path.relative_to(ROOT_DIR).as_posix()

    @property
    def rel_wiki(self) -> str:
        return self.path.relative_to(WIKI_DIR).as_posix()

    @property
    def title(self) -> str:
        title = self.metadata.get("title")
        if isinstance(title, str) and title.strip():
            return title.strip()
        return self.path.stem.replace("-", " ").title()

    @property
    def page_type(self) -> str:
        page_type = self.metadata.get("type")
        if isinstance(page_type, str) and page_type.strip():
            return page_type.strip()
        return "unknown"

    @property
    def aliases(self) -> list[str]:
        return list_value(self.metadata.get("aliases"))

    @property
    def tags(self) -> list[str]:
        return list_value(self.metadata.get("tags"))

    @property
    def links(self) -> set[str]:
        return find_wikilinks(self.text)


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def today() -> str:
    return datetime.now(timezone.utc).date().isoformat()


def ensure_layout() -> None:
    for path in [RAW_DIR / "md", RAW_DIR / "json", RAW_DIR / "assets", *PAGE_DIRS.values()]:
        path.mkdir(parents=True, exist_ok=True)


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not content.endswith("\n"):
        content += "\n"
    path.write_text(content, encoding="utf-8")


def root_relative(path: Path) -> str:
    try:
        return path.resolve().relative_to(ROOT_DIR).as_posix()
    except ValueError:
        return path.as_posix()


def slugify(value: str) -> str:
    normalized = value.strip().lower()
    normalized = re.sub(r"[^a-z0-9]+", "-", normalized)
    normalized = re.sub(r"-+", "-", normalized).strip("-")
    return normalized or "untitled"


def sha1_file(path: Path) -> str:
    digest = hashlib.sha1()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _strip_quotes(value: str) -> str:
    value = value.strip()
    if (value.startswith('"') and value.endswith('"')) or (value.startswith("'") and value.endswith("'")):
        return value[1:-1]
    return value


def _parse_value(value: str) -> Any:
    value = value.strip()
    if not value:
        return ""
    if value == "[]":
        return []
    if value.startswith("[") and value.endswith("]"):
        inner = value[1:-1].strip()
        if not inner:
            return []
        return [_strip_quotes(part.strip()) for part in inner.split(",") if part.strip()]
    return _strip_quotes(value)


def parse_frontmatter(raw: str) -> tuple[dict[str, Any], str]:
    if not raw.startswith("---\n"):
        return {}, raw
    end = raw.find("\n---\n", 4)
    if end == -1:
        return {}, raw

    metadata: dict[str, Any] = {}
    current_key: str | None = None
    for line in raw[4:end].splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        stripped = line.strip()
        if stripped.startswith("- ") and current_key:
            existing = metadata.setdefault(current_key, [])
            if not isinstance(existing, list):
                existing = [existing]
                metadata[current_key] = existing
            existing.append(_parse_value(stripped[2:].strip()))
            continue
        match = re.match(r"^([A-Za-z0-9_-]+):\s*(.*)$", line)
        if not match:
            continue
        key, value = match.groups()
        if value == "":
            metadata[key] = []
            current_key = key
        else:
            metadata[key] = _parse_value(value)
            current_key = key if isinstance(metadata[key], list) else None

    return metadata, raw[end + 5 :]


def _yaml_scalar(value: Any) -> str:
    raw = str(value)
    if raw == "":
        return '""'
    if re.match(r"^[A-Za-z0-9_./ -]+$", raw):
        return raw
    return json.dumps(raw, ensure_ascii=False)


def format_frontmatter(metadata: dict[str, Any]) -> str:
    preferred = [
        "title",
        "type",
        "aliases",
        "created",
        "updated",
        "sources",
        "related",
        "tags",
        "status",
        "source_path",
        "source_hash",
    ]
    keys = [key for key in preferred if key in metadata]
    keys.extend(sorted(key for key in metadata if key not in keys))

    lines = ["---"]
    for key in keys:
        value = metadata[key]
        if isinstance(value, list):
            if not value:
                lines.append(f"{key}: []")
            else:
                lines.append(f"{key}:")
                lines.extend(f"  - {_yaml_scalar(item)}" for item in value)
        else:
            lines.append(f"{key}: {_yaml_scalar(value)}")
    lines.append("---")
    return "\n".join(lines)


def list_value(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, list):
        return [str(item) for item in value if str(item).strip()]
    if isinstance(value, str) and value.strip():
        return [value.strip()]
    return []


def iter_wiki_markdown() -> list[Path]:
    if not WIKI_DIR.exists():
        return []
    return [
        path
        for path in sorted(WIKI_DIR.rglob("*.md"))
        if not path.name.startswith("_") and not any(part.startswith(".") for part in path.parts)
    ]


def scan_pages() -> list[Page]:
    pages: list[Page] = []
    for path in iter_wiki_markdown():
        raw = read_text(path)
        metadata, body = parse_frontmatter(raw)
        pages.append(Page(path=path, metadata=metadata, body=body, text=raw))
    return pages


WIKILINK_RE = re.compile(r"\[\[([^\]|#]+)(?:#[^\]|]+)?(?:\|[^\]]+)?\]\]")


def find_wikilinks(text: str) -> set[str]:
    return {match.strip() for match in WIKILINK_RE.findall(text) if match.strip()}


def normalize_link(value: str) -> str:
    value = value.strip().replace("\\", "/")
    value = re.sub(r"\.md$", "", value, flags=re.IGNORECASE)
    if value.startswith("wiki/"):
        value = value[5:]
    return re.sub(r"\s+", " ", value).strip().lower()


def page_keys(page: Page) -> set[str]:
    values = {
        page.title,
        page.path.stem,
        page.rel_wiki.removesuffix(".md"),
        page.rel_root.removesuffix(".md"),
        *page.aliases,
    }
    keys: set[str] = set()
    for value in values:
        normalized = normalize_link(value)
        if normalized:
            keys.add(normalized)
            keys.add(slugify(normalized))
    return keys


def build_page_lookup(pages: list[Page]) -> dict[str, Page]:
    lookup: dict[str, Page] = {}
    for page in pages:
        for key in page_keys(page):
            lookup.setdefault(key, page)
    return lookup


def resolve_link(target: str, lookup: dict[str, Page]) -> Page | None:
    normalized = normalize_link(target)
    return lookup.get(normalized) or lookup.get(slugify(normalized))


def append_log(message: str) -> None:
    ensure_layout()
    log_path = WIKI_DIR / "_log.md"
    if not log_path.exists():
        write_text(log_path, "# Memoria Log\n")
    with log_path.open("a", encoding="utf-8") as handle:
        handle.write(f"- {utc_now()} {message}\n")


def render_index(
    pages: list[Page],
    backlinks: dict[str, list[str]],
    unresolved_links: list[dict[str, str]],
) -> str:
    lines = [
        "# Memoria Wiki Index",
        "",
        f"Generated: {utc_now()}",
        "",
        "Use this file as the first stop for query routing.",
        "",
    ]
    groups: dict[str, list[Page]] = {}
    for page in pages:
        groups.setdefault(page.page_type, []).append(page)

    order = ["project", "concept", "entity", "timeline", "analysis", "source", "unknown"]
    ordered_types = [page_type for page_type in order if page_type in groups]
    ordered_types.extend(sorted(page_type for page_type in groups if page_type not in ordered_types))

    for page_type in ordered_types:
        lines.extend([f"## {page_type.title()} Pages", ""])
        for page in sorted(groups[page_type], key=lambda item: item.title.lower()):
            tags = ", ".join(page.tags) if page.tags else "none"
            backlink_count = len(backlinks.get(page.rel_root, []))
            lines.append(f"- [{page.title}]({page.rel_wiki}) - `{page.rel_root}`; backlinks: {backlink_count}; tags: {tags}")
        lines.append("")

    if unresolved_links:
        lines.extend(["## Unresolved Wikilinks", ""])
        for item in sorted(unresolved_links, key=lambda value: (value["target"], value["from"])):
            lines.append(f"- `[[{item['target']}]]` from `{item['from']}`")
        lines.append("")
    return "\n".join(lines)


def rebuild_controls() -> dict[str, int]:
    ensure_layout()
    pages = scan_pages()
    lookup = build_page_lookup(pages)
    outlinks: dict[str, list[str]] = {page.rel_root: [] for page in pages}
    backlinks: dict[str, list[str]] = {page.rel_root: [] for page in pages}
    unresolved_links: list[dict[str, str]] = []

    for page in pages:
        for target in sorted(page.links):
            resolved = resolve_link(target, lookup)
            if resolved is None:
                unresolved_links.append({"from": page.rel_root, "target": target})
                continue
            if resolved.rel_root == page.rel_root:
                continue
            outlinks[page.rel_root].append(resolved.rel_root)
            backlinks.setdefault(resolved.rel_root, []).append(page.rel_root)

    for key in outlinks:
        outlinks[key] = sorted(set(outlinks[key]))
    for key in backlinks:
        backlinks[key] = sorted(set(backlinks[key]))

    data = {
        "generated_at": utc_now(),
        "pages": {
            page.rel_root: {
                "title": page.title,
                "type": page.page_type,
                "outlinks": outlinks.get(page.rel_root, []),
                "backlinks": backlinks.get(page.rel_root, []),
            }
            for page in sorted(pages, key=lambda item: item.rel_root)
        },
        "unresolved_links": unresolved_links,
    }
    write_text(WIKI_DIR / "_backlinks.json", json.dumps(data, indent=2, ensure_ascii=False))
    write_text(WIKI_DIR / "_index.md", render_index(pages, backlinks, unresolved_links))
    return {"pages": len(pages), "unresolved_links": len(unresolved_links)}


def load_backlink_counts() -> dict[str, int]:
    path = WIKI_DIR / "_backlinks.json"
    if not path.exists():
        rebuild_controls()
    try:
        data = json.loads(read_text(path))
    except json.JSONDecodeError:
        return {}
    pages = data.get("pages", {})
    if not isinstance(pages, dict):
        return {}
    return {
        rel_path: len(page_data.get("backlinks", []))
        for rel_path, page_data in pages.items()
        if isinstance(page_data, dict)
    }


def source_title(path: Path) -> str:
    if path.suffix.lower() == ".md":
        metadata, body = parse_frontmatter(read_text(path))
        title = metadata.get("title")
        if isinstance(title, str) and title.strip():
            return title.strip()
        for line in body.splitlines():
            if line.startswith("# "):
                return line[2:].strip()
    if path.suffix.lower() == ".json":
        try:
            data = json.loads(read_text(path))
            if isinstance(data, dict):
                for key in ("title", "name", "id"):
                    value = data.get(key)
                    if isinstance(value, str) and value.strip():
                        return value.strip()
        except json.JSONDecodeError:
            pass
    return path.stem.replace("-", " ").title()


def source_preview(path: Path, max_chars: int = 1400) -> str:
    if path.suffix.lower() == ".json":
        try:
            text = json.dumps(json.loads(read_text(path)), indent=2, ensure_ascii=False)
        except json.JSONDecodeError:
            text = read_text(path)
    else:
        text = read_text(path)
    text = text.replace("```", "` ` `")
    if len(text) > max_chars:
        return f"{text[:max_chars].rstrip()}\n..."
    return text


TOKEN_RE = re.compile(r"[\w]+", re.UNICODE)


def tokenize(text: str) -> list[str]:
    return [token.lower() for token in TOKEN_RE.findall(text) if token.strip()]


def _excerpt(body: str, terms: list[str], radius: int = 180) -> str:
    lower = body.lower()
    positions = [lower.find(term) for term in terms if lower.find(term) >= 0]
    if not positions:
        return re.sub(r"\s+", " ", body).strip()[: radius * 2]
    pos = min(positions)
    start = max(0, pos - radius)
    end = min(len(body), pos + radius)
    return ("..." if start else "") + re.sub(r"\s+", " ", body[start:end]).strip() + ("..." if end < len(body) else "")


def search_pages(query: str, top_k: int = 8) -> list[dict[str, Any]]:
    terms = tokenize(query)
    if not terms:
        return []
    phrase = query.strip().lower()
    backlink_counts = load_backlink_counts()
    results: list[dict[str, Any]] = []

    for page in scan_pages():
        title = page.title.lower()
        metadata_text = json.dumps(page.metadata, ensure_ascii=False).lower()
        body = page.body.lower()
        rel = page.rel_root.lower()
        score = 0.0
        for term in terms:
            if term in title:
                score += 8
            if term in metadata_text:
                score += 4
            if term in rel:
                score += 3
            score += min(body.count(term), 8)
        if phrase and phrase in body:
            score += 8
        if phrase and phrase in title:
            score += 12
        score += min(backlink_counts.get(page.rel_root, 0), 10) * 0.25
        if score > 0:
            results.append(
                {
                    "title": page.title,
                    "type": page.page_type,
                    "path": page.rel_root,
                    "score": round(score, 3),
                    "excerpt": _excerpt(page.body, terms),
                    "tags": page.tags,
                }
            )

    results.sort(key=lambda item: (-item["score"], item["title"]))
    return results[:top_k]


def main() -> None:
    parser = argparse.ArgumentParser(description="Rebuild Memoria wiki index and backlinks.")
    parser.add_argument("--log", action="store_true", help="append a rebuild entry to wiki/_log.md")
    args = parser.parse_args()

    result = rebuild_controls()
    if args.log:
        append_log(f"rebuild index/backlinks ({result['pages']} pages, {result['unresolved_links']} unresolved links)")
    print(f"Rebuilt wiki controls: {result['pages']} pages, {result['unresolved_links']} unresolved wikilinks.")


if __name__ == "__main__":
    main()
