from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from agent.compiler import Workspace
from tool.read import ReadTool
from tool.write import WriteTool


class AgentToolTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "raw" / "md").mkdir(parents=True)
        (self.root / "wiki" / "concepts").mkdir(parents=True)
        (self.root / "wiki" / "sources").mkdir(parents=True)
        (self.root / "raw" / "md" / "note.md").write_text("# Note\n\nAlpha beta.\n", encoding="utf-8")
        (self.root / "wiki" / "concepts" / "alpha.md").write_text(
            "\n".join(
                [
                    "---",
                    "title: Alpha",
                    "type: concept",
                    "aliases:",
                    "  - alpha-alias",
                    "created: 2026-04-17",
                    "updated: 2026-04-17",
                    "sources:",
                    "  - raw/md/note.md",
                    "related: []",
                    "tags:",
                    "  - concept",
                    "---",
                    "",
                    "# Alpha",
                    "",
                    "## Evidence",
                    "- Old.",
                    "",
                ]
            ),
            encoding="utf-8",
        )
        self.workspace = Workspace(self.root)
        self.read = ReadTool(self.workspace)
        self.write = WriteTool(self.workspace)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_registry_only_exposes_read_and_write(self) -> None:
        self.assertEqual("read", self.read.id)
        self.assertEqual("write", self.write.id)
        self.assertEqual(["create", "overwrite", "append", "replace_section"], self.write.parameters["properties"]["mode"]["enum"])

    def test_read_file_directory_and_wiki_page(self) -> None:
        directory = self.read.execute({"mode": "directory", "path": "raw", "recursive": True})
        self.assertIn("md/note.md", directory.output)

        source = self.read.execute({"mode": "file", "path": "raw/md/note.md"})
        self.assertIn("1: # Note", source.output)

        wiki_page = self.read.execute({"mode": "wiki_page", "path": "Alpha"})
        self.assertIn("# Alpha", wiki_page.output)

        alias_page = self.read.execute({"mode": "wiki_page", "path": "alpha-alias"})
        self.assertIn("# Alpha", alias_page.output)

    def test_write_modes(self) -> None:
        created = self.write.execute(
            {
                "mode": "create",
                "path": "wiki/sources/note-source.md",
                "content": "# Note Source\n",
            }
        )
        self.assertTrue(created.metadata["changed"])
        self.assertTrue((self.root / "wiki" / "sources" / "note-source.md").exists())

        appended = self.write.execute(
            {
                "mode": "append",
                "path": "wiki/sources/note-source.md",
                "content": "More context.",
            }
        )
        self.assertTrue(appended.metadata["changed"])
        self.assertIn("More context.", (self.root / "wiki" / "sources" / "note-source.md").read_text(encoding="utf-8"))

        replaced = self.write.execute(
            {
                "mode": "replace_section",
                "path": "wiki/concepts/alpha.md",
                "heading": "Evidence",
                "content": "- New.",
            }
        )
        self.assertTrue(replaced.metadata["changed"])
        text = (self.root / "wiki" / "concepts" / "alpha.md").read_text(encoding="utf-8")
        self.assertIn("## Evidence\n\n- New.", text)
        self.assertNotIn("- Old.", text)


if __name__ == "__main__":
    unittest.main()
