# Demo recordings

The website's "See it in action" section shows terminal recordings made with
[VHS](https://github.com/charmbracelet/vhs). Until they exist, it shows only the
animated "Capture and search" demo; each recording appears automatically once its
`.webm`, `.mp4` and `.png` files are in `public/media/`.

## Record

1. Install the tools: `vhs` and `ttyd` (VHS needs both), `ffmpeg`, and CodeLens
   itself (`pipx install codelens-terminal`).
2. From `frontend/`:
   ```bash
   export OPENAI_API_KEY=sk-...
   export OPENAI_MODEL=gpt-5.5        # the model shown in the recordings
   npm run media
   ```
3. Check the videos in `public/media/`, rebuild (`npm run build`), and commit them.

The script uses a temporary data folder and the Go "shop" fixture
(`tests/eval/fixtures/go`), so your own snapshots and settings are never touched. It
makes about three small paid OpenAI requests: one to generate the API section
off-camera, and the streamed answer recorded in `ask.tape`.

Re-record whenever the CLI's output changes. The tapes in `tapes/` describe every
keystroke, so a recording can always be reproduced.
