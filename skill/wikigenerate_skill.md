---
name: memoria-wiki-generate
description: Compile raw markdown/json files into the Memoria wiki using the V1 read/write-only agent loop.
argument-hint: "compile"
---

# Memoria Wiki Generate Skill

Memoria V1 is a local wiki compiler. It does not ask Codex to be the long-running agent anymore; Memoria owns a small read/write-only agent loop.

The core split is:

- Tools decide what the agent can do.
- This skill decides what the agent should do.

## Tool Boundary

Only two tools exist:

- `read`: the single entry for workspace awareness.
  - Read a raw, schema, skill, or wiki file.
  - List a directory, including `raw/` or `wiki/`.
  - Read an existing wiki page by path or title.
- `write`: the single entry for wiki mutation.
  - `create`: create a new page when it does not exist.
  - `overwrite`: replace a whole generated page.
  - `append`: append log-like or additive notes.
  - `replace_section`: update one markdown section while preserving the rest of the page.

V1 write output must stay under `wiki/`. Never edit raw sources.

## Page Types

Use these page types in frontmatter:

- `source`: one page per raw file in `wiki/sources/`.
- `concept`: durable ideas, themes, methods, patterns, or principles in `wiki/concepts/`.
- `entity`: people, organizations, products, places, tools, or named objects in `wiki/entities/`.
- `project`: named projects or product directions in `wiki/projects/`.
- `timeline`: chronological histories in `wiki/timelines/`.
- `analysis`: durable synthesized answers in `wiki/analyses/`.

Every wiki page should use this frontmatter shape:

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

## How To Write Each Page

Source pages:

- Summarize the raw source.
- Extract key claims, entities, concepts, and possible links.
- Include `status: absorbed` when the source has been woven into wiki pages.
- Reference the raw file path in `sources` and body text.

Concept pages:

- Define the idea in plain language.
- Explain why it matters.
- Link to related source/project/entity pages.
- Keep evidence bullets tied to raw source paths.

Entity pages:

- Capture durable facts and relationships.
- Do not create stubs for one-off passing mentions unless the source makes the entity important.

Project pages:

- Capture scope, architecture, decisions, status, and next steps.
- Link to supporting concepts and source pages.

Timeline pages:

- Use dated events only when chronology changes understanding.
- Prefer project/concept pages when dates are not central.

Analysis pages:

- V1 compile can create them only when a source already contains a durable synthesized answer.
- Query-to-analysis creation is marked out for later.

## Reading Order

For compile:

1. Read the raw directory tree.
2. Read every supported raw source: `raw/**/*.md` and `raw/**/*.json`.
3. Produce intermediate understanding: `summary`, `key_concepts`, `possible_links`, and suggested source page title.
4. Read existing wiki context, especially `wiki/index.md` when it exists.
5. Prefer updating existing pages over creating near-duplicates.

For query workflows, read the wiki first and raw files only to resolve source-level uncertainty. Query answering is not implemented by this V1 compiler yet.

## Create Or Update Rules

Create a page when:

- A raw source introduces a durable concept, entity, project, timeline, or analysis.
- No existing page title, alias, or obvious equivalent already covers it.
- The page can cite at least one raw source.

Update a page when:

- The concept/entity/project already exists.
- A new source adds evidence, reframes scope, or creates a conflict.
- A source page needs its status moved from `needs_absorb` to `absorbed`.

Use `replace_section` for maintaining existing durable pages. Use `overwrite` for generated pages owned by the compiler, such as `wiki/index.md` or a newly generated source page.

## Compiler Passes

### Pass 1: Source Understanding

Return JSON only:

```json
{
  "sources": [
    {
      "path": "raw/md/example.md",
      "summary": "What this source says.",
      "key_concepts": ["Compiled Wiki"],
      "possible_links": ["[[Compiled Wiki]]"],
      "source_page_title": "Example Source"
    }
  ]
}
```

### Pass 2: Wiki Plan

Decide pages to create or update:

- `wiki/index.md` must exist.
- Every raw source must be referenced at least once in wiki markdown.
- At least one source page and one concept page should exist after compile.
- Avoid duplicate concept/entity/project pages.

### Pass 3: Write

Return JSON write actions only:

```json
{
  "writes": [
    {
      "mode": "create",
      "path": "wiki/sources/example-source.md",
      "content": "---\ntitle: Example Source\ntype: source\naliases: []\ncreated: 2026-04-17\nupdated: 2026-04-17\nsources:\n  - raw/md/example.md\nrelated:\n  - \"[[Compiled Wiki]]\"\ntags:\n  - source\nstatus: absorbed\nsource_path: raw/md/example.md\n---\n\n# Example Source\n\n## Source Summary\n..."
    },
    {
      "mode": "replace_section",
      "path": "wiki/concepts/compiled-wiki.md",
      "heading": "Evidence",
      "content": "- `raw/md/example.md` reinforces this concept."
    }
  ]
}
```

### Pass 4: Check And Repair

The compiler checks:

- `wiki/index.md` exists.
- Every raw source path appears in at least one wiki markdown page.
- Source pages exist.
- Concept pages exist.
- Wikilinks resolve by page title, filename, or wiki-relative path.
- Obvious duplicate titles are reported.

If checks fail, return a minimal repair JSON with write actions. Do not redesign the entire wiki during repair.

## Stop Conditions

Stop when any of these is true:

- One compile round and one repair round have completed.
- A round produces no changed files.
- The configured maximum rounds is reached. V1 default is 2 write rounds.
- The completion checks pass.

Do not stop because the model feels done; stop only by these conditions.

## Done Criteria

V1 is acceptable when:

- `wiki/index.md` exists.
- Every raw file is referenced at least once.
- Source pages and concept pages exist.
- There are no unresolved wikilinks.
- Running again does not create many duplicate pages.

Content quality can improve later. Structural completion matters first.

## Marked Out For V1

These ideas existed in older wiki-agent drafts, but are intentionally not implemented in this V1 loop:

- `/wiki ingest`, `/wiki query`, `/wiki cleanup`, `/wiki breakdown`, and `/wiki status` command routing.
- Broad personal-data format ingestion such as Day One, Apple Notes, iMessage, email, CSV, Twitter/X archives, and Notion exports.
- Image/video/audio understanding.
- Software connectors.
- Embeddings or hybrid retrieval.
- Long-running multi-agent or parallel subagent orchestration.
- Perfect semantic deduplication.
- Autonomous query answering and durable analysis creation from chat queries.
- Automatic article splitting by line count.

These can return in V2 after the read/write compiled-wiki loop is stable.
