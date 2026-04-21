# Memoria

Memoria V1 is a local markdown/json to wiki compiler.

It has one job: read raw files, let an LLM plan wiki pages under a fixed skill/schema contract, and write markdown into `wiki/`. It is not a RAG app, not a chat API, and not a retrieval product.

```text
raw/*.md, raw/*.json
        |
        v
agent/compiler.py
        |
        v
tool/read.py  +  tool/write.py
        |
        v
wiki/*.md
```

## V1 Scope

- Input: local `.md` and `.json` files under `raw/`.
- Runtime tools: only `read` and `write`.
- Compiler rules: `skill/wikigenerate_skill.md`.
- Structural schema and tests: `schema/wiki.md` and `schema/tests/`.
- Output: markdown wiki pages under `wiki/`.
- Checks: `wiki/index.md` exists, every raw source is referenced, source/concept pages exist, wikilinks resolve, duplicate titles are reported.

Out of scope for V1:

- Interactive Q&A UX.
- FastAPI or app server.
- Embeddings or vector retrieval.
- External data connectors.
- Multimodal ingestion.
- Multi-agent orchestration.

## Structure

```text
Memoria/
├── raw/
│   ├── md/
│   ├── json/
│   └── assets/
├── wiki/
│   ├── sources/
│   ├── concepts/
│   ├── entities/
│   ├── projects/
│   ├── timelines/
│   ├── analyses/
│   └── index.md
├── agent/
│   ├── compiler.py
│   └── llm.py
├── tool/
│   ├── read.py
│   └── write.py
├── skill/
│   └── wikigenerate_skill.md
├── schema/
│   ├── wiki.md
│   └── tests/
├── cli/
│   └── compile_wiki.py
└── README.md
```

## Runtime Tools

The compiler exposes exactly two runtime tools to the LLM loop.

`read` can:

- Read a file.
- List a directory.
- Read an existing wiki page by path, title, or alias.

`write` can:

- `create`
- `overwrite`
- `append`
- `replace_section`

All writes are constrained to `wiki/`.

Inspect the schemas:

```bash
python cli/compile_wiki.py --print-tool-schemas
```

## Compile Flow

1. Put source files under `raw/md/` or `raw/json/`.
2. Run the compiler.
3. The compiler reads raw sources with `read`.
4. The LLM follows `skill/wikigenerate_skill.md` and returns JSON write actions.
5. The compiler writes wiki pages with `write`.
6. The compiler runs structural checks and at most one repair round by default.

Run:

```bash
MEMORIA_LLM_MODEL=<model> MEMORIA_LLM_API_KEY=<key> python cli/compile_wiki.py
```

Optional flags:

```bash
python cli/compile_wiki.py --max-rounds 2 --repair-rounds 1 --json
```

## Tests

Run compiler tests:

```bash
python -B -m unittest discover -s schema/tests
```

## Wiki Page Types

- `source`: one page per raw source.
- `concept`: durable ideas, themes, methods, or patterns.
- `entity`: named people, organizations, products, places, tools, or objects.
- `project`: named projects or product directions.
- `timeline`: chronological histories.
- `analysis`: durable synthesized answers only when already grounded in source material.

Each page uses frontmatter with:

```yaml
---
title: Page Title
type: concept
aliases: []
created: 2026-04-17
updated: 2026-04-17
sources:
  - raw/md/example.md
related:
  - "[[Related Page]]"
tags:
  - concept
---
```

## Data Policy

Raw sources and generated wiki pages are local data.

The repository keeps only placeholders for `raw/` and `wiki/` in git. Raw sources, `wiki/index.md`, and compiled wiki pages should stay local.
