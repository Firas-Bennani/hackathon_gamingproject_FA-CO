# Decisions and deviations from SPEC.md

Format: **what** — why.

1. **Repo root is the current folder** (`Hakcathon_gaming/`), not `reloop-ai/`. — Folder already existed; the layout below it follows spec §5.
2. **`docs/SPEC.md.md` renamed to `docs/SPEC.md`.** — Spec §0 asks for `docs/SPEC.md`.
3. **Project virtualenv `.venv/`** instead of the global Anaconda env. — Avoids breaking the user's base env; `anthropic`/`pipecat` installed only there.
