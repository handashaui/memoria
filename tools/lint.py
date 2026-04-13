from __future__ import annotations

import argparse
import json

from rebuild_index import (
    ROOT_DIR,
    build_page_lookup,
    rebuild_controls,
    resolve_link,
    scan_pages,
    utc_now,
)


REQUIRED_KEYS = {"title", "type", "created", "updated", "sources", "related", "tags"}
EXPECTED_DIR = {
    "source": "sources",
    "entity": "entities",
    "concept": "concepts",
    "project": "projects",
    "timeline": "timelines",
    "analysis": "analyses",
}


def _issue(severity: str, page: str, message: str, suggestion: str) -> dict[str, str]:
    return {
        "severity": severity,
        "page": page,
        "message": message,
        "suggestion": suggestion,
    }


def lint_wiki() -> list[dict[str, str]]:
    rebuild_controls()
    pages = scan_pages()
    lookup = build_page_lookup(pages)
    incoming: dict[str, int] = {page.rel_root: 0 for page in pages}
    outgoing: dict[str, int] = {page.rel_root: 0 for page in pages}
    issues: list[dict[str, str]] = []

    for page in pages:
        missing = sorted(key for key in REQUIRED_KEYS if key not in page.metadata)
        if missing:
            issues.append(
                _issue(
                    "error",
                    page.rel_root,
                    f"Missing frontmatter keys: {', '.join(missing)}",
                    "Add the required page schema fields before relying on this page for query answers.",
                )
            )

        expected_dir = EXPECTED_DIR.get(page.page_type)
        if expected_dir and page.path.parent.name != expected_dir:
            issues.append(
                _issue(
                    "warn",
                    page.rel_root,
                    f"Page type `{page.page_type}` usually belongs in wiki/{expected_dir}/.",
                    "Move the page or fix its `type` frontmatter.",
                )
            )

        sources = page.metadata.get("sources", [])
        if isinstance(sources, str):
            sources = [sources]
        if page.page_type != "source" and not sources:
            issues.append(
                _issue(
                    "warn",
                    page.rel_root,
                    "No sources listed.",
                    "Every compiled page should point back to one or more raw sources or source pages.",
                )
            )
        if isinstance(sources, list):
            for source in sources:
                if not isinstance(source, str) or source.startswith("[["):
                    continue
                source_path = (ROOT_DIR / source).resolve()
                if not source_path.exists():
                    issues.append(
                        _issue(
                            "error",
                            page.rel_root,
                            f"Source path does not exist: {source}",
                            "Fix the `sources` entry or ingest the missing raw file.",
                        )
                    )

        if "TODO" in page.text or "needs_absorb" in page.text:
            issues.append(
                _issue(
                    "info",
                    page.rel_root,
                    "Page still contains TODO or needs_absorb markers.",
                    "Finish the LLM absorb pass or keep the marker if this is intentionally queued.",
                )
            )

        for target in page.links:
            resolved = resolve_link(target, lookup)
            if resolved is None:
                issues.append(
                    _issue(
                        "warn",
                        page.rel_root,
                        f"Unresolved wikilink: [[{target}]]",
                        "Create the missing page, rename the link, or add an alias to the intended page.",
                    )
                )
            elif resolved.rel_root != page.rel_root:
                incoming[resolved.rel_root] = incoming.get(resolved.rel_root, 0) + 1
                outgoing[page.rel_root] = outgoing.get(page.rel_root, 0) + 1

    for page in pages:
        if page.page_type != "source" and incoming.get(page.rel_root, 0) == 0 and outgoing.get(page.rel_root, 0) == 0:
            issues.append(
                _issue(
                    "warn",
                    page.rel_root,
                    "Orphan page: no incoming or outgoing wikilinks.",
                    "Add `related` entries and body links, or merge/delete the page if it is not useful.",
                )
            )

    return issues


def render_report(issues: list[dict[str, str]]) -> str:
    lines = ["# Memoria Wiki Lint", "", f"Generated: {utc_now()}", ""]
    if not issues:
        lines.append("No lint issues found.")
        return "\n".join(lines)

    for severity in ["error", "warn", "info"]:
        severity_issues = [issue for issue in issues if issue["severity"] == severity]
        if not severity_issues:
            continue
        lines.extend([f"## {severity.title()}", ""])
        for issue in severity_issues:
            lines.append(f"- `{issue['page']}`: {issue['message']}")
            lines.append(f"  Suggestion: {issue['suggestion']}")
        lines.append("")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="Lint the compiled Memoria wiki.")
    parser.add_argument("--json", action="store_true", help="print machine-readable JSON")
    parser.add_argument("--strict", action="store_true", help="exit non-zero on errors or warnings")
    args = parser.parse_args()

    issues = lint_wiki()

    if args.json:
        print(json.dumps({"issues": issues}, indent=2, ensure_ascii=False))
    else:
        print(render_report(issues))

    if args.strict and any(issue["severity"] in {"error", "warn"} for issue in issues):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
