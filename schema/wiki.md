# Memoria V1 Wiki Schema

This file is the structural contract for the compiler. The writing behavior lives in `skill/wikigenerate_skill.md`; this schema defines the page shapes and the checks that decide whether a compile is complete.

## Pages

All wiki pages are markdown files under `wiki/`.

Required frontmatter:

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

Supported `type` values:

- `source`: one page per raw file in `wiki/sources/`.
- `concept`: durable ideas, themes, methods, or patterns in `wiki/concepts/`.
- `entity`: people, organizations, products, places, tools, or named objects in `wiki/entities/`.
- `project`: named projects or product directions in `wiki/projects/`.
- `timeline`: chronological histories in `wiki/timelines/`.
- `analysis`: durable synthesized answers in `wiki/analyses/`.

## Tool Actions

Only two runtime tools exist.

`read` supports:

```json
{
  "mode": "file | directory | wiki_page | auto",
  "path": "raw/md/example.md",
  "offset": 1,
  "limit": 2000,
  "recursive": false
}
```

`write` supports:

```json
{
  "mode": "create | overwrite | append | replace_section",
  "path": "wiki/concepts/example.md",
  "content": "markdown",
  "heading": "Evidence",
  "create_if_missing": true
}
```

All writes must stay under `wiki/`.

## Compile Tests

The V1 compiler treats these as structural tests:

- `wiki/index.md` exists.
- Every supported raw source path appears in at least one wiki markdown page.
- At least one source page exists under `wiki/sources/`.
- At least one concept page exists under `wiki/concepts/`.
- Wikilinks resolve by page title, filename, wiki-relative path, or alias.
- Duplicate page titles are reported as warnings.

## Stop Conditions

Stop when any of these is true:

- The compile tests pass.
- A write round changes no files.
- One compile round and one repair round have completed.
- The configured maximum round count is reached.

Default V1 settings are `max_rounds = 2` and `repair_rounds = 1`.
