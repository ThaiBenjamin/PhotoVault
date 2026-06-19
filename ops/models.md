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

## GPU acceleration

**Immich ML now runs on the GPU (ENABLED).** `immich-machine-learning` uses the
`${IMMICH_VERSION}-cuda` image plus a GPU reservation in
`docker-compose.immich.yml`. This is the big lever for large libraries: the GPU
does the one-time face + CLIP indexing in a fraction of CPU time and keeps
semantic search fast. Steady-state search is light either way.

Current GPU: **NVIDIA RTX 5070 Ti, 16 GB** (Blackwell / sm_120), driver 595,
Docker Desktop exposes the `nvidia` runtime via WSL2 — no extra host toolkit
needed. Verify the container actually has the GPU and is using CUDA:

```powershell
# GPU visible inside the ML container?
docker exec immich-machine-learning nvidia-smi --query-gpu=name,memory.used --format=csv
# ML picked the CUDA execution provider?
docker logs immich-machine-learning --tail 40 | Select-String CUDAExecutionProvider
# -> Setting execution providers to ['CUDAExecutionProvider', 'CPUExecutionProvider']
```

A `Memcpy nodes are added ...` warning in the log is benign (a perf note), not an
error. To **revert to CPU-only**: drop the `-cuda` suffix and remove the `deploy:`
GPU block from the ML service, then `docker compose -f docker-compose.immich.yml up -d`.

**Ollama stays on CPU — and that's correct.** The LLM only does light JSON parsing
(~3s warm); putting it on the GPU would just compete for VRAM with Immich's vision
models for no real gain. If you ever want it on GPU anyway, add the same device
block to the `ollama` service in `docker-compose.agent.yml`.

> Note: the very first search after a restart can 504 at the UI proxy while Ollama
> cold-loads the 5.5 GB model into RAM; retry once it's warm (`docker exec ollama
> ollama ps`). This is the LLM load, unrelated to the GPU.
