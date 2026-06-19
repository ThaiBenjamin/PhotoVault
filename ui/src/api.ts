// Thin client for the agent API. Same-origin: the browser never sees the
// Immich API key — thumbnails are proxied by the agent at /api/thumbnail/{id}.

export interface PersonMatch {
  id: string;
  name: string;
  score: number;
}

export interface SearchResultAsset {
  id: string;
  thumbnail_url: string;
  deep_link: string;
  captured_at?: string | null;
  type?: string | null;
}

export interface QueryIntent {
  people: string[];
  date_phrase?: string | null;
  semantic_query?: string | null;
  location?: string | null;
  confidence: number;
}

export interface SearchResponse {
  query: string;
  intent: QueryIntent;
  assets: SearchResultAsset[];
  total: number;
  needs_clarification: boolean;
  message?: string | null;
  person_candidates: PersonMatch[];
}

export async function search(query: string): Promise<SearchResponse> {
  const res = await fetch("/api/search", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ query }),
  });
  if (!res.ok) {
    throw new Error(`Search failed (${res.status})`);
  }
  return (await res.json()) as SearchResponse;
}
