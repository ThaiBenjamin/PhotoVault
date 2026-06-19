# Ollama model selection (CLAUDE.md §5.3)

The agent's LLM job is narrow: turn an English query into strict JSON intent. It
does **not** do vision (Immich's ML does) and does **not** do date math
(`dates.py` does). So smaller, tool/JSON-capable models are plenty.

## RAM → model

| System RAM | Model | Notes |
|------------|-------|-------|
| 8 GB  | `qwen2.5:3b` or `llama3.2:3b` | Adequate for JSON intent parsing. |
| 16 GB | `qwen2.5:7b` | **Recommended default** (current `.env`). Reliable JSON. |
| 32 GB+| `qwen2.5:14b` | Headroom; marginal benefit for this task. |

- Quantization: `Q4_K_M` (the standard sweet spot).
- Temperature: `0.1` (set in `agent/app/config.py`) so parsing is stable.
- Output is constrained with Ollama's `format: "json"` (see `parser.py`).

```bash
docker exec -it ollama ollama pull qwen2.5:7b
# verify:
docker exec -it ollama ollama list
```

## Honest tradeoff

Small local models are great at this tightly-scoped "NL → JSON → API call" task
but weak at long multi-step reasoning. We keep the agent's job narrow on purpose,
which is what keeps reliability high. If parses get flaky, prefer a bigger model
in the same family before widening the agent's responsibilities.

## GPU acceleration (optional)

- **Ollama:** uncomment the `deploy.resources.reservations.devices` block in
  `docker-compose.agent.yml` and install the NVIDIA Container Toolkit on the host.
- **Immich ML:** switch `immich-machine-learning` to the `-cuda` image tag for
  your pinned version and add the same GPU device block. Big speedup on the
  one-time face/CLIP indexing pass; steady-state search is light either way.
