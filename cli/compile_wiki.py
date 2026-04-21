from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT_DIR))

from agent.compiler import CompileSettings, WikiCompiler, tool_schemas
from agent.llm import OpenAICompatibleLLM


def main() -> None:
    parser = argparse.ArgumentParser(description="Compile raw sources into the Memoria wiki with a read/write-only V1 agent.")
    parser.add_argument("--model", help="LLM model name. Defaults to MEMORIA_LLM_MODEL.")
    parser.add_argument("--base-url", help="OpenAI-compatible base URL. Defaults to MEMORIA_LLM_BASE_URL or OpenAI.")
    parser.add_argument("--max-rounds", type=int, default=2, help="Maximum write rounds, including repair.")
    parser.add_argument("--repair-rounds", type=int, default=1, help="Maximum repair rounds after the compile round.")
    parser.add_argument("--source-line-limit", type=int, default=2000, help="Maximum lines to read from each raw source.")
    parser.add_argument("--timeout", type=int, help="LLM request timeout in seconds. Defaults to MEMORIA_LLM_TIMEOUT or 120.")
    parser.add_argument("--json", action="store_true", help="Print the compile report as JSON.")
    parser.add_argument("--print-tool-schemas", action="store_true", help="Print the read/write tool parameter schemas and exit.")
    args = parser.parse_args()

    if args.print_tool_schemas:
        print(json.dumps(tool_schemas(), indent=2, ensure_ascii=False))
        return

    llm = OpenAICompatibleLLM.from_env(model=args.model, base_url=args.base_url, timeout=args.timeout)
    compiler = WikiCompiler(
        ROOT_DIR,
        llm,
        settings=CompileSettings(
            max_rounds=args.max_rounds,
            repair_rounds=args.repair_rounds,
            source_line_limit=args.source_line_limit,
        ),
    )
    report = compiler.compile()
    if args.json:
        print(json.dumps(report.to_json(), indent=2, ensure_ascii=False))
        return

    print(f"Memoria compile stopped: {report.stop_reason}")
    print(f"Rounds: {report.rounds}")
    print(f"Sources: {len(report.source_paths)}")
    changed = sum(1 for record in report.writes if record.changed)
    failed = sum(1 for record in report.writes if not record.ok)
    print(f"Writes: {changed} changed, {failed} failed")
    if report.checks.issues:
        print("Checks:")
        for issue in report.checks.issues:
            print(f"- {issue.severity} {issue.code} {issue.path}: {issue.message}")
    else:
        print("Checks: passed")

    if not report.passed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
