# Public assets

## Hero screenshot

`hero-terminal.svg` — polished terminal home screen (demo data, no private paths).

Regenerate:

```bash
python scripts/generate_launch_assets.py
```

## Showcase GIF (manual recording)

There is no pre-recorded `showcase.gif` in the repository unless you add one locally.

To record a ~20–45s GitHub-ready demo:

1. Open a terminal at **100×30** columns/lines (readable on GitHub).
2. Run:

   ```bash
   python -m aihq showcase
   ```

3. Record only the terminal window. Do not show `.env`, API keys, or home paths.
4. Crop to the terminal. Target ~20–45 seconds.
5. Save as `docs/assets/showcase.gif`.

Suggested scenes to include:

1. Calculator → **AI: NOT NEEDED**
2. `git status` tool route
3. Normal coding plan + WHY
4. Optimization / compare routes
5. Final **TOOL → SKILL → CONTEXT → MODEL → VERIFY** message

Tools that work well: Windows Terminal screen recording, ShareX, OBS, or `asciinema` on Linux.

Do not add fake metrics or private paths to the recording.
