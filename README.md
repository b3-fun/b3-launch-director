# Launch Director

**Zero-key launch war room built on B3IQ.** Paste any live product URL or GitHub repo — Launch Director scrapes the site with Vision, runs live Hacker News competitor recon, records a B3IQ Render MP4/GIF product tour + desktop/mobile captures, drafts Show HN / X / Product Hunt / LinkedIn copy with cliché hygiene checks, and renders a 1200×630 SVG Open Graph card.

<p>
  <a href="https://b3iq.org/deploy?repo=https://github.com/b3-fun/b3-launch-director">
    <picture>
      <source media="(prefers-color-scheme: dark)" srcset="./assets/deploy-on-b3iq-dark.svg">
      <source media="(prefers-color-scheme: light)" srcset="./assets/deploy-on-b3iq-light.svg">
      <img alt="Deploy on B3IQ" src="./assets/deploy-on-b3iq-dark.svg" height="38">
    </picture>
  </a>&nbsp;
  <a href="https://launch-director.b3iq.app">
    <picture>
      <source media="(prefers-color-scheme: dark)" srcset="./assets/try-live-demo-dark.svg">
      <source media="(prefers-color-scheme: light)" srcset="./assets/try-live-demo-light.svg">
      <img alt="Try Live Demo" src="./assets/try-live-demo-dark.svg" height="38">
    </picture>
  </a>
</p>

> **Try it live:** [launch-director.b3iq.app](https://launch-director.b3iq.app) · **Browse all templates:** [b3iq.org/platform/templates](https://b3iq.org/platform/templates)

![Launch Director live on B3IQ](./assets/preview.png)

### Live Walkthrough (Captured with B3IQ Render)

![Launch Director animated demo on launch-director.b3iq.app](./assets/demo.gif)

---

### Architecture

![Launch Director B3IQ Architecture](./assets/architecture.svg)

| B3IQ Primitive | Role in Launch Director | Keys Needed |
| :--- | :--- | :--- |
| **B3IQ Render (`videos` + `screenshots`)** | Goal-planned MP4/GIF product demo video + 1440×900 desktop & 390×844 mobile PNGs | None |
| **Vision (`scrape`)** | Extracts live product positioning, headings, and links from the target URL | None |
| **Action Packs (`hacker-news`)** | Searches HN & `Show HN` threads for real competing launches and engagement | None |
| **Platform Inference (`b3os/default`)** | Generates length-checked channel drafts, competitor matrix, and launch checklist | None |
| **SQLite Volume (`2 GiB`)** | Persists launch kits, checklist state, OG SVGs, and SSE event replay at `/data` | None |

---

## B3IQ vs. DIY Stack

![B3IQ vs. DIY Stack — Launch Director](./assets/stack-comparison.svg)

| Stack | Vendors | External Keys | Solo (100/mo) | Team (1,000/mo · 4 devs) | Scale (10,000/mo · 5 devs) |
| :--- | :---: | :---: | ---: | ---: | ---: |
| **B3IQ Platform** (`512 MiB` service · `b3iq.yaml`) | **1** | **0** | `$21.35` | `$162.62` | `$600.35` |
| **Vercel** + Turso + Browserless + Remotion + AWS Lambda/S3 + OpenRouter | 6 | 5 | `$1.21` | `$246.05` | `$489.50` |
| **Railway** + Browserless + Remotion + AWS Lambda/S3 + OpenRouter | 5 | 4 | `$6.21` | **`$157.05`** | **`$380.50`** |

<sub>Right-sized 512 MiB B3IQ service; Qwen 3.5 9B FP8 token parity across stacks; Dec 2026 list prices. Solo reflects hobby free tiers. Full methodology, raw latency JSON, and reproducible harnesses in [b3-fun/b3-platform-benchmarks](https://github.com/b3-fun/b3-platform-benchmarks).</sub>

---

### Quickstart

```bash
# Deploy directly from GitHub on B3IQ (zero secrets required)
npx b3iq deploy https://github.com/b3-fun/b3-launch-director

# Or run locally with tests
uv run --with fastapi --with uvicorn --with httpx --with pytest pytest -v
DEMO_MODE=1 uv run --with-requirements requirements.txt uvicorn app.main:app --port 8000
```

<details>
<summary><strong>API, Exports & Evals</strong></summary>

- **Zero-egress isolation:** Service runs with `egress: deny` — all scraping, HN actions, Render video/screenshots, and inference route through `http://127.0.0.1:7700`.
- **Endpoints:** `GET /healthz`, `POST /api/kits`, `GET /api/kits/{id}/stream` (SSE), `PATCH /api/kits/{id}/checklist`, `GET /api/kits/{id}/og.svg`, `GET /api/kits/{id}/export.{md,zip}`, `GET /api/artifacts/{id}/{name}` (Range-proxied MP4/PNG), `POST /api/eval`.
- **CI Evals:** `b3iq.yaml` wires `evals/cases.jsonl` against `evals/launch-kit.schema.json` and `evals/rubric.md`.

</details>

Apache-2.0 · Built with [B3IQ](https://b3iq.org)
