from __future__ import annotations

import argparse
import json

from rebuild_index import search_pages


def main() -> None:
    parser = argparse.ArgumentParser(description="Search the compiled Memoria wiki.")
    parser.add_argument("query", nargs="+", help="query text")
    parser.add_argument("--top-k", type=int, default=8, help="number of wiki pages to return")
    parser.add_argument("--json", action="store_true", help="print machine-readable JSON")
    args = parser.parse_args()

    query = " ".join(args.query)
    results = search_pages(query, top_k=args.top_k)

    if args.json:
        print(json.dumps({"query": query, "results": results}, indent=2, ensure_ascii=False))
        return

    print(f"# Search: {query}\n")
    if not results:
        print("No matching wiki pages. Ingest sources or rebuild the wiki index first.")
        return

    for index, result in enumerate(results, start=1):
        print(f"{index}. {result['title']} ({result['type']})")
        print(f"   path: {result['path']}")
        print(f"   score: {result['score']}")
        if result["excerpt"]:
            print(f"   excerpt: {result['excerpt']}")
        print()


if __name__ == "__main__":
    main()
