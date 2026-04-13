from __future__ import annotations

import argparse
import shutil
from pathlib import Path

from rebuild_index import (
    RAW_DIR,
    WIKI_DIR,
    append_log,
    ensure_layout,
    format_frontmatter,
    rebuild_controls,
    root_relative,
    sha1_file,
    slugify,
    source_preview,
    source_title,
    today,
    write_text,
)


SUPPORTED_SUFFIXES = {".md": "md", ".json": "json"}


def _raw_destination(source: Path) -> Path:
    kind = SUPPORTED_SUFFIXES[source.suffix.lower()]
    stem = slugify(source.stem)
    candidate = RAW_DIR / kind / f"{stem}{source.suffix.lower()}"
    if not candidate.exists():
        return candidate

    source_hash = sha1_file(source)
    if sha1_file(candidate) == source_hash:
        return candidate

    index = 2
    while True:
        next_candidate = RAW_DIR / kind / f"{stem}-{index}{source.suffix.lower()}"
        if not next_candidate.exists():
            return next_candidate
        if sha1_file(next_candidate) == source_hash:
            return next_candidate
        index += 1


def normalize_source(source: Path) -> Path:
    source = source.expanduser().resolve()
    if source.suffix.lower() not in SUPPORTED_SUFFIXES:
        supported = ", ".join(sorted(SUPPORTED_SUFFIXES))
        raise SystemExit(f"Unsupported source type: {source.suffix}. Supported: {supported}")
    if not source.exists():
        raise SystemExit(f"Source does not exist: {source}")

    ensure_layout()
    try:
        source.relative_to(RAW_DIR)
        return source
    except ValueError:
        destination = _raw_destination(source)
        destination.parent.mkdir(parents=True, exist_ok=True)
        if not destination.exists():
            shutil.copy2(source, destination)
        return destination.resolve()


def source_page_path(raw_source: Path) -> Path:
    rel = root_relative(raw_source)
    slug = slugify(rel.replace("/", "-").replace(".", "-"))
    return WIKI_DIR / "sources" / f"{slug}.md"


def render_source_page(raw_source: Path) -> str:
    rel = root_relative(raw_source)
    title = source_title(raw_source)
    source_hash = sha1_file(raw_source)
    now_date = today()
    language = "json" if raw_source.suffix.lower() == ".json" else "markdown"
    metadata = {
        "title": title,
        "type": "source",
        "aliases": [],
        "created": now_date,
        "updated": now_date,
        "sources": [rel],
        "related": [],
        "tags": ["source"],
        "status": "needs_absorb",
        "source_path": rel,
        "source_hash": source_hash,
    }
    return f"""{format_frontmatter(metadata)}

# {title}

## Source Summary
TODO: Absorb this source into the compiled wiki.

## Key Claims
- TODO

## Extracted Entities
- TODO

## Extracted Concepts
- TODO

## Related Pages
- TODO

## Compiler Notes
- Source path: `{rel}`
- Source hash: `{source_hash}`
- Next step: update or create project/entity/concept/timeline/analysis pages, then set `status` to `absorbed`.

## Raw Preview
```{language}
{source_preview(raw_source)}
```
"""


def ingest_source(source: Path, force: bool = False) -> dict[str, str | bool]:
    raw_source = normalize_source(source)
    page_path = source_page_path(raw_source)
    page_existed = page_path.exists()

    if force or not page_existed:
        write_text(page_path, render_source_page(raw_source))

    result = rebuild_controls()
    action = "updated" if page_existed and force else "created" if not page_existed else "skipped-existing"
    append_log(
        f"ingest {root_relative(raw_source)} -> {root_relative(page_path)} "
        f"({action}; {result['pages']} wiki pages)"
    )

    return {
        "raw_source": root_relative(raw_source),
        "source_page": root_relative(page_path),
        "created_or_updated": bool(force or not page_existed),
        "action": action,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Ingest a markdown or JSON source into Memoria V1.")
    parser.add_argument("source", type=Path, help="path to a .md or .json source")
    parser.add_argument("--force", action="store_true", help="overwrite the generated source page")
    args = parser.parse_args()

    result = ingest_source(args.source, force=args.force)
    print(f"Ingested source: {result['raw_source']}")
    print(f"Source page: {result['source_page']} ({result['action']})")
    print()
    print("Next LLM step:")
    print("1. Read schema/AGENTS.md.")
    print(f"2. Absorb {result['source_page']} into affected wiki pages.")
    print("3. Run python tools/rebuild_index.py and python tools/lint.py.")


if __name__ == "__main__":
    main()
