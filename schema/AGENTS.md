# Memoria Wiki Compiler Rules

Memoria is an LLM-maintained knowledge compiler, not a generic RAG chatbot.

Your job is to continuously compile raw `.md` and `.json` sources into a durable, interlinked markdown wiki. The raw source is the source of truth. The wiki is the query interface. This schema is the operating contract.

## Layers

1. `raw/`
   - Immutable source material.
   - V1 supports only `raw/md/*.md` and `raw/json/*.json`.
   - Do not edit raw sources during ingest, query, or lint.

2. `wiki/`
   - Mutable compiled knowledge.
   - Pages must be markdown files with frontmatter.
   - Use wikilinks like `[[Memoria]]` for semantic relationships.
   - Control files are generated: `wiki/_index.md`, `wiki/_backlinks.json`.
   - Append workflow history to `wiki/_log.md`.

3. `schema/`
   - Rules and templates for disciplined maintenance.
   - Prefer these rules over ad hoc page organization.

## Page Types

- Source page: `wiki/sources/`
  - One page per raw source.
  - Summarizes key claims, extracted entities/concepts, related pages, and absorb status.

- Entity page: `wiki/entities/`
  - People, organizations, products, places, tools, named objects.

- Concept page: `wiki/concepts/`
  - Abstract ideas, themes, principles, patterns, tastes, learning frames.

- Project page: `wiki/projects/`
  - Named projects and product ideas.

- Timeline page: `wiki/timelines/`
  - Chronological sequences and event histories.

- Analysis page: `wiki/analyses/`
  - High-value synthesized answers from queries that should persist.

## Required Frontmatter

Every wiki page must have:

```yaml
---
title: Page Title
type: project
aliases: []
created: 2026-04-13
updated: 2026-04-13
sources:
  - raw/md/example.md
related:
  - "[[Related Page]]"
tags:
  - example
---
```

Use `sources` to point to raw files or source pages. Use `related` for explicit wiki relationships. Keep `updated` current when you materially change a page.

## Naming Rules

- Use kebab-case filenames.
- Keep the page title human-readable in frontmatter and the first H1.
- Prefer updating an existing page when the concept/entity/project already exists.
- Create a new page when a source introduces a durable named object, a repeated theme, or an analysis worth keeping.
- If two pages overlap, merge carefully and leave a note in the log.

## Ingest Workflow

When absorbing a new source:

1. Read the source page in `wiki/sources/`.
2. Read `wiki/_index.md` to find likely affected pages.
3. Decide whether the source adds, corrects, conflicts with, or reframes existing knowledge.
4. Update existing pages before creating new ones.
5. Create missing entity/concept/project/timeline pages only when they are durable.
6. Add cross-links in both frontmatter `related` and the body where useful.
7. Record uncertainty and contradictions instead of silently smoothing them over.
8. Set the source page status from `needs_absorb` to `absorbed` when done.
9. Run `python tools/rebuild_index.py`.
10. Run `python tools/lint.py`.
11. Append a concise entry to `wiki/_log.md`.

The goal is compilation, not summary. Always ask: which wiki pages changed because this source exists?

## Query Workflow

When answering a question:

1. Search/read `wiki/_index.md` first.
2. Retrieve 3-8 relevant wiki pages with `python tools/search.py "<question>"`.
3. Read those pages before answering.
4. Answer from the wiki, not directly from raw files.
5. Cite wiki pages and source references for important claims.
6. If the answer produces durable insight, save it as an analysis page in `wiki/analyses/`.
7. If you find gaps or contradictions, note them and consider a lint issue.

Raw files may be opened only to verify or resolve a source-level uncertainty.

## Lint Workflow

Lint checks should look for:

- Contradictions or unresolved conflict notes.
- Stale claims.
- Orphan pages.
- Missing cross-references.
- Important wikilinks that resolve nowhere.
- Pages without source references.
- Source pages still marked `needs_absorb`.
- Data gaps or next questions worth collecting.

Run `python tools/lint.py` before demos or after larger wiki edits.

## Conflict Handling

Do not hide contradictions. Use an `## Open Questions` or `## Conflicts` section with:

- The conflicting claim.
- The pages/sources involved.
- What evidence would resolve it.

## Out Of Scope For V1

- Software data connectors.
- Embedding-based RAG.
- Hybrid retrieval.
- Multimodal photo ingestion.
- Complex multi-agent orchestration.

These can return in V2 after the compiled wiki loop is working.
