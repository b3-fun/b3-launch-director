# b3-launch-director

<a href="https://b3iq.org/deploy?repo=https://github.com/b3-fun/b3-launch-director">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="./assets/deploy-on-b3iq-dark.svg">
    <source media="(prefers-color-scheme: light)" srcset="./assets/deploy-on-b3iq-light.svg">
    <img alt="Deploy on B3IQ" src="./assets/deploy-on-b3iq-dark.svg">
  </picture>
</a>

Paste a product URL or GitHub repository. Launch Director scrapes the live page, searches Hacker News for competing launches, records a goal-planned MP4/GIF demo video plus desktop and mobile screenshots, and drafts channel-ready launch copy. Every call runs through the local B3IQ gateway (`http://127.0.0.1:7700`) with zero external API keys.

```bash
npx b3iq deploy https://github.com/b3-fun/b3-launch-director
```

## What one run produces

Each run streams progress over Server-Sent Events and writes the full kit into SQLite (`WAL` mode) on a 2 GiB B3IQ volume mounted at `/data`.

- **Playable demo video and captures**: B3IQ Render records a goal-planned product tour (`mp4`, `gif`, and `poster`) alongside 1440×900 desktop and 390×844 mobile PNG screenshots. The backend proxies `/v1/render/artifacts/{id}/content/{name}` with HTTP `Range` support so video scrubbing works behind any path prefix.
- **Hacker News teardown**: Calls the keyless `io.b3os/hacker-news` action pack twice (general discussions and `show_hn` threads), ranks stories by points and comments, and builds a competitor matrix linked back to the real HN URLs.
- **Channel-ready drafts with hard limits**: Generates a `Show HN:` title capped at 80 characters, a first-person maker comment, a 5–6 post X thread with per-post 280-character meters, a 60-character Product Hunt tagline, a LinkedIn post, and a release changelog blurb.
- **Copy hygiene check and OG card**: Flags banned marketing clichés automatically, verifies length constraints, renders a 1200×630 industrial SVG Open Graph card, and exports the whole bundle as Markdown or a ZIP archive.

## B3IQ architecture (zero external keys)

Runtime network egress is set to `deny` in `b3iq.yaml`. The Python service talks exclusively to the in-sandbox B3IQ sidecar on `127.0.0.1:7700`, authenticated by the service grant with a `$25` spend cap on the public port.

| Capability | B3IQ Endpoint | Purpose |
|---|---|---|
| Live product crawl | `POST /v1/vision/scrape` | Fetches page markdown and discovered links from the target URL. |
| Hacker News recon | `POST /v1/actions/call` (`io.b3os/hacker-news/search@1`) | Pulls competitor discussions and Show HN launches without credentials. |
| Screenshots | `POST /v1/render/screenshots` | Captures 1440×900 desktop and 390×844 mobile PNG frames. |
| Demo video | `POST /v1/render/videos` + `GET /v1/render/videos/{id}` | Plans browser beats from a goal prompt and encodes MP4, GIF, and poster artifacts. |
| Copy synthesis | `POST /v1/infer/chat/completions` (`b3os/default`) | Produces structured JSON drafts, competitor matrix, and launch checklist. |
| Storage | Volume `kits` (`/data/launch_director.db`) | Persists kits, SSE event logs, OG SVGs, and interactive checklist state in SQLite. |

## API endpoints

| Method | Path | Behavior |
|---|---|---|
| `GET` | `/healthz` | Returns service health, SQLite status, active model, and demo flag. |
| `POST` | `/api/kits` | Starts a launch kit run (`url`, optional `product_name`, `audience`, `demo_goal`, `record_video`). |
| `GET` | `/api/kits/{id}/stream` | Streams SSE pipeline stages, Render video poll updates, and terminal completion events. |
| `GET` | `/api/kits` | Lists saved launch kits from SQLite (`?q=` search filter, `?limit=`). |
| `GET` | `/api/kits/{id}` | Returns the full kit, media metadata, HN threads, hygiene audit, warnings, and API call trace. |
| `PATCH` | `/api/kits/{id}/checklist` | Toggles an item on the launch checklist and persists it to SQLite. |
| `GET` | `/api/kits/{id}/og.svg` | Serves the generated 1200×630 Open Graph SVG card. |
| `GET` | `/api/kits/{id}/export.md` | Downloads the complete kit as a single Markdown document. |
| `GET` | `/api/kits/{id}/export.zip` | Downloads a ZIP bundle containing Markdown, plain-text channel drafts, OG SVG, and raw JSON. |
| `GET` | `/api/artifacts/{id}/{name}` | Streams B3IQ Render bytes with `Range` header forwarding for MP4 seeking. |
| `DELETE` | `/api/kits/{id}` | Deletes a saved kit and its event history. |
| `POST` | `/api/eval` | Synchronous eval entry point wired to the `launch-kit` suite in `b3iq.yaml`. |

## Local development

Run against a live B3IQ API key:

```bash
cp .env.example .env
export B3IQ_API_URL=https://api.b3iq.org
export B3IQ_API_KEY=your-b3iq-api-key-here
uv run --with fastapi --with "uvicorn[standard]" --with httpx --with pydantic \
  uvicorn app.main:app --reload --port 8000
```

Preview the workbench offline without hitting external endpoints (explicitly opted in):

```bash
DEMO_MODE=1 uv run --with fastapi --with "uvicorn[standard]" --with httpx --with pydantic \
  uvicorn app.main:app --reload --port 8000
```

When `DEMO_MODE` is unset or `0`, upstream gateway failures return explicit structured HTTP errors and mark the run failed. Launch Director never substitutes mock output in production.

## Tests and evals

Run the unit and integration test suite (covers mocked B3IQ Vision, HN Actions, Render polling, Range-proxied MP4s, SQLite storage, and upstream error paths):

```bash
uv run --with fastapi --with uvicorn --with httpx --with pytest pytest -v
```

`b3iq.yaml` registers the `launch-kit` eval suite (`evals/cases.jsonl`, JSON schema at `evals/launch-kit.schema.json`, and editorial rubric at `evals/rubric.md`). Pushes to `main` deploy through `.github/workflows/b3iq.yml` via `b3iq apply --yes`.

## License

Apache-2.0. See [LICENSE](LICENSE).
