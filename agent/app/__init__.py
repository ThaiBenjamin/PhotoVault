"""PhotoVault NL Search Agent.

A thin, read-only orchestrator: it turns a plain-English photo query into
structured Immich API calls using a local Ollama model for parsing only. The
LLM never sees photos, never writes to disk, and the Immich client is locked to
a read/search allow-list. See CLAUDE.md §5 and §6.3.
"""

__version__ = "0.1.0"
