# Search examples & expected behavior

These map to the acceptance criteria (CLAUDE.md §11). The agent parses the query
into intent, resolves people/dates locally, and calls Immich's search.

> Verified live on **Immich v2.7.5**: person, date, semantic, and combined queries
> return correct results. In the active **single-vault** sharing model the agent
> searches the whole shared pool (see `docs/sharing-and-users.md`).

## Must-have queries

| Query | Parsed intent (approx) | Immich call | Expected |
|-------|------------------------|-------------|----------|
| `find pictures of ben` | `people:[ben]` | `POST /search/metadata` with `personIds` | Ben's photos |
| `find pictures from June 2024` | `date_phrase:"June 2024"` | metadata with `takenAfter=2024-06-01`, `takenBefore=2024-07-01` | only that month |
| `photos of ben at the beach last summer` | `people:[ben]`, `semantic_query:"beach"`, `date_phrase:"last summer"` | `POST /search/smart` with `query`+`personIds`+date range | person + scene + date combined |
| `show me pictures from Lake Tahoe with the dog` | `semantic_query:"dog"`, `location:"Lake Tahoe"` | smart search `query:"dog"` | dog photos (see location note) |

## Date phrases that resolve (deterministic, `dates.py`)

`today`, `yesterday`, `this/last week`, `this/last month`, `this/last year`,
`June 2024`, `2024`, `summer 2023`, `last summer`, `last winter` (crosses the
year boundary), `last 7 days`, `2024-06-15`. Hemisphere is configurable
(`AGENT_HEMISPHERE`) so "summer" means the right months.

## Fail-closed behavior (no guessing)

| Situation | Response |
|-----------|----------|
| Low parse confidence (`< AGENT_MIN_CONFIDENCE`) | "I'm not sure what you meant — did you mean a person, a date, or a place?" |
| Unknown person name | "I don't know anyone named \"X\" yet…" + offers nearest names |
| Ambiguous name (e.g. two close matches) | "Which \"X\" did you mean?" + candidate buttons |
| Unparseable date | "I couldn't pin down the date \"X\"…" |
| Model returns non-JSON / Ollama down | Clarification prompt (never a broad query) |

## Known limitations / next steps

- **Location** is parsed (`location` field) but not yet wired into the Immich
  query. Immich metadata search supports `city`/`state`/`country` filters;
  resolving a free-text place to those is a good follow-up. Today, place words
  often still work via CLIP if echoed into `semantic_query`.
- Combining person + date + semantic relies on Immich's smart-search accepting
  `personIds` + `takenAfter/Before` alongside `query`. Verify against your pinned
  version's OpenAPI spec; if a field is unsupported, intersect result sets
  client-side (CLAUDE.md §5.1 step 5).
