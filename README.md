# Memoria

Memoria is a local markdown/json to wiki knowledge compiler.

It is not a Day 1 RAG app. V1 keeps raw sources immutable, asks an LLM maintainer to compile them into an interlinked markdown wiki, then queries and lints the wiki as the durable knowledge layer.

```text
raw sources  ->  wiki  ->  query / lint / browse
      ^            ^
      |            |
   schema ---------|
```

## V1 Features

V1 is a small but complete "data processing + human/AI wiki maintenance" loop:

- Local data processing for `.md` and `.json` sources.
- Source normalization into `raw/md/` and `raw/json/`.
- Generated source pages for human/AI review.
- Human-in-the-loop AI absorb workflow guided by `schema/AGENTS.md`.
- Compiled wiki page types: sources, entities, concepts, projects, timelines, and analyses.
- Deterministic rebuild of `_index.md` and `_backlinks.json`.
- Simple local wiki search.
- Wiki lint for broken links, missing schema fields, orphan pages, and unabsorbed sources.
- Optional thin FastAPI shell for local search/ask experiments.

## V1 Scope

- Ingest only `.md` and `.json` sources.
- Keep raw sources in `raw/` as the source of truth.
- Maintain compiled pages in `wiki/`.
- Use `schema/AGENTS.md` as the LLM operating contract.
- Rebuild `_index.md` and `_backlinks.json` deterministically.
- Search the wiki first; open raw files only to verify source-level uncertainty.
- Postpone embeddings, hybrid retrieval, software connectors, multimodal ingestion, and heavy agent orchestration to V2.

## Repository Structure

```text
memoria/
├── raw/
│   ├── md/
│   ├── json/
│   └── assets/
├── wiki/
│   ├── entities/
│   ├── concepts/
│   ├── projects/
│   ├── timelines/
│   ├── sources/
│   ├── analyses/
│   ├── _index.md
│   ├── _log.md
│   └── _backlinks.json
├── schema/
│   ├── AGENTS.md
│   └── page_templates/
├── tools/
│   ├── ingest.py
│   ├── search.py
│   ├── rebuild_index.py
│   └── lint.py
├── app/
│   └── api.py
└── README.md
```

## Core Commands

Ingest a new source:

```bash
python tools/ingest.py raw/md/memoria-v1-architecture.md
```

Search the compiled wiki:

```bash
python tools/search.py "What is Memoria V1?"
```

Rebuild index and backlinks:

```bash
python tools/rebuild_index.py
```

Lint wiki health:

```bash
python tools/lint.py
```

Run the optional thin API:

```bash
python -m pip install fastapi uvicorn pydantic
python -m uvicorn app.api:app --reload
```

## Workflow

1. Add `.md` or `.json` files under `raw/`, or pass an external file to `tools/ingest.py`.
2. `tools/ingest.py` creates a source page in `wiki/sources/`.
3. The LLM maintainer reads `schema/AGENTS.md`, absorbs the source, and updates affected wiki pages.
4. Run `tools/rebuild_index.py` to refresh `_index.md` and `_backlinks.json`.
5. Run `tools/lint.py` to catch missing links, orphan pages, schema gaps, and unabsorbed sources.
6. Query from the wiki. Save durable answers as `wiki/analyses/*.md`.

## Page Types

- `source`: one page per raw source.
- `entity`: people, tools, organizations, places, named objects.
- `concept`: abstract ideas and recurring themes.
- `project`: named projects and product directions.
- `timeline`: chronological histories.
- `analysis`: synthesized answers worth keeping.

Every page uses frontmatter with `title`, `type`, `aliases`, `created`, `updated`, `sources`, `related`, and `tags`.

## Current Status

The V1 compiled-wiki loop is scaffolded:

- Root `raw/`, `wiki/`, and `schema/` layout.
- LLM maintainer rules in `schema/AGENTS.md`.
- Page templates for the main wiki types.
- Deterministic ingest, search, rebuild, and lint tools.
- Starter Memoria project/concept/source pages.
- Optional FastAPI shell over wiki search.

## Data Privacy

This repository is configured to keep personal/project data local:

- `raw/**` is ignored except empty `.gitkeep` placeholders.
- `wiki/**` is ignored except empty `.gitkeep` placeholders.
- Generated wiki pages, raw notes, `_index.md`, `_backlinks.json`, and `_log.md` should not be committed.
