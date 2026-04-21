from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from agent.compiler import CompileSettings, WikiCompiler
from agent.llm import ScriptedLLM


SOURCE_PAGE = """---
title: Idea Source
type: source
aliases: []
created: 2026-04-17
updated: 2026-04-17
sources:
  - raw/md/idea.md
related:
  - "[[Alpha]]"
tags:
  - source
status: absorbed
source_path: raw/md/idea.md
---

# Idea Source

## Source Summary

The raw source `raw/md/idea.md` introduces Alpha.
"""

CONCEPT_PAGE = """---
title: Alpha
type: concept
aliases: []
created: 2026-04-17
updated: 2026-04-17
sources:
  - raw/md/idea.md
related:
  - "[[Idea Source]]"
tags:
  - concept
---

# Alpha

## Definition

Alpha is the durable concept from `raw/md/idea.md`.
"""


class CompilerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "raw" / "md").mkdir(parents=True)
        (self.root / "wiki" / "sources").mkdir(parents=True)
        (self.root / "wiki" / "concepts").mkdir(parents=True)
        (self.root / "skill").mkdir(parents=True)
        (self.root / "raw" / "md" / "idea.md").write_text("# Idea\n\nAlpha matters.\n", encoding="utf-8")
        (self.root / "skill" / "wikigenerate_skill.md").write_text("Compile with read/write only.", encoding="utf-8")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_compile_runs_one_repair_round(self) -> None:
        llm = ScriptedLLM(
            [
                json.dumps(
                    {
                        "sources": [
                            {
                                "path": "raw/md/idea.md",
                                "summary": "Alpha matters.",
                                "key_concepts": ["Alpha"],
                                "possible_links": ["[[Alpha]]"],
                                "source_page_title": "Idea Source",
                            }
                        ]
                    }
                ),
                json.dumps(
                    {
                        "writes": [
                            {
                                "mode": "create",
                                "path": "wiki/sources/idea-source.md",
                                "content": SOURCE_PAGE,
                            },
                            {
                                "mode": "create",
                                "path": "wiki/concepts/alpha.md",
                                "content": CONCEPT_PAGE,
                            },
                        ]
                    }
                ),
                json.dumps(
                    {
                        "writes": [
                            {
                                "mode": "create",
                                "path": "wiki/index.md",
                                "content": "# Memoria Wiki Index\n\n- [[Idea Source]]\n- [[Alpha]]\n\nSources: `raw/md/idea.md`\n",
                            }
                        ]
                    }
                ),
            ]
        )
        compiler = WikiCompiler(self.root, llm, settings=CompileSettings(max_rounds=2, repair_rounds=1))
        report = compiler.compile()

        self.assertEqual("done_after_repair", report.stop_reason)
        self.assertTrue(report.passed)
        self.assertEqual(2, report.rounds)
        self.assertTrue((self.root / "wiki" / "index.md").exists())
        self.assertEqual(3, sum(1 for record in report.writes if record.changed))

    def test_no_change_round_stops(self) -> None:
        llm = ScriptedLLM(
            [
                json.dumps({"sources": []}),
                json.dumps({"writes": []}),
            ]
        )
        compiler = WikiCompiler(self.root, llm, settings=CompileSettings(max_rounds=2, repair_rounds=1))
        report = compiler.compile()

        self.assertEqual("no_changes", report.stop_reason)
        self.assertFalse(report.passed)
        self.assertEqual(1, report.rounds)


if __name__ == "__main__":
    unittest.main()
