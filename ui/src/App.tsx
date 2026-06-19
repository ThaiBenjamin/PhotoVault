import { useState } from "react";
import { search, SearchResponse } from "./api";

const EXAMPLES = [
  "find pictures of ben",
  "find pictures from June 2024",
  "photos of ben at the beach last summer",
  "show me pictures from Lake Tahoe with the dog",
];

export function App() {
  const [query, setQuery] = useState("");
  const [result, setResult] = useState<SearchResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function run(q: string) {
    const trimmed = q.trim();
    if (!trimmed) return;
    setLoading(true);
    setError(null);
    try {
      setResult(await search(trimmed));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Something went wrong.");
      setResult(null);
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="page">
      <header>
        <h1>📷 PhotoVault</h1>
        <p className="tagline">Ask for photos in plain English — fully local, fully private.</p>
      </header>

      <form
        className="searchbar"
        onSubmit={(e) => {
          e.preventDefault();
          run(query);
        }}
      >
        <input
          autoFocus
          type="text"
          placeholder="e.g. photos of ben at the beach last summer"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
        />
        <button type="submit" disabled={loading}>
          {loading ? "Searching…" : "Search"}
        </button>
      </form>

      <div className="examples">
        {EXAMPLES.map((ex) => (
          <button
            key={ex}
            className="chip"
            onClick={() => {
              setQuery(ex);
              run(ex);
            }}
          >
            {ex}
          </button>
        ))}
      </div>

      {error && <div className="banner error">{error}</div>}

      {result && (
        <section className="results">
          {result.message && (
            <div className={`banner ${result.needs_clarification ? "warn" : "info"}`}>
              {result.message}
            </div>
          )}

          {result.person_candidates.length > 0 && (
            <div className="candidates">
              <span>Did you mean:</span>
              {result.person_candidates.map((c) => (
                <button key={c.id} className="chip" onClick={() => run(c.name)}>
                  {c.name}
                </button>
              ))}
            </div>
          )}

          <div className="grid">
            {result.assets.map((a) => (
              <a key={a.id} className="card" href={a.deep_link} target="_blank" rel="noreferrer">
                <img src={a.thumbnail_url} alt="" loading="lazy" />
                {a.captured_at && (
                  <span className="date">{new Date(a.captured_at).toLocaleDateString()}</span>
                )}
              </a>
            ))}
          </div>
        </section>
      )}

      <footer>
        <small>Local-first · no cloud · read-only AI agent</small>
      </footer>
    </div>
  );
}
