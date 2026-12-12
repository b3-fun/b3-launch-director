<p align="center">
  <img src="./assets/hero-banner.png" alt="Launch Director on B3IQ" width="880" />
</p>

<p align="center">
  <a href="https://b3iq.org/deploy?repo=https://github.com/b3-fun/b3-launch-director">
    <picture>
      <source media="(prefers-color-scheme: dark)" srcset="./assets/deploy-on-b3iq-dark.svg">
      <source media="(prefers-color-scheme: light)" srcset="./assets/deploy-on-b3iq-light.svg">
      <img alt="Deploy on B3IQ" src="./assets/deploy-on-b3iq-dark.svg" height="38">
    </picture>
  </a>&nbsp;&nbsp;
  <a href="https://launch-director.b3iq.app">
    <picture>
      <source media="(prefers-color-scheme: dark)" srcset="./assets/try-live-demo-dark.svg">
      <source media="(prefers-color-scheme: light)" srcset="./assets/try-live-demo-light.svg">
      <img alt="Try Live Demo" src="./assets/try-live-demo-dark.svg" height="38">
    </picture>
  </a>
</p>

<p align="center">
  <a href="https://launch-director.b3iq.app"><b>Live App</b></a> &middot;
  <a href="#live-walkthrough">Demo</a> &middot;
  <a href="#architecture">Architecture</a> &middot;
  <a href="#b3iq-vs-diy-stack">B3IQ vs. DIY</a> &middot;
  <a href="#quickstart">Quickstart</a> &middot;
  <a href="https://b3iq.org/platform/templates">All Templates</a>
</p>

Paste a live product URL or GitHub repo to scrape positioning with Vision, check competing Show HN launches, record a goal-driven MP4/GIF product tour, and draft channel copy with a 1200×630 SVG Open Graph card. The entire service runs with `egress: deny` over B3IQ's local loopback bus.

<p align="center">
  <img src="./assets/preview.png" alt="Launch Director live on B3IQ" width="880" />
</p>

## Live Walkthrough

<p align="center">
  <img src="./assets/demo.gif" alt="Launch Director animated walkthrough on launch-director.b3iq.app" width="880" />
</p>

<p align="center"><em>Generating a full launch kit, MP4 tour, and OG card from a single URL on launch-director.b3iq.app.</em></p>

## Architecture

<p align="center">
  <img src="./assets/architecture.png" alt="Launch Director B3IQ architecture" width="880" />
</p>

<p align="center"><em>Service executes under egress: deny, routing scraping, Render video, HN recon, and inference through 127.0.0.1:7700.</em></p>

## B3IQ vs. DIY Stack

<p align="center">
  <img src="./assets/stack-comparison.png" alt="B3IQ vs. DIY Stack — Launch Director" width="880" />
</p>

<p align="center"><em>Right-sized 512 MiB B3IQ service with Qwen 3.5 9B FP8 token parity (Dec 2026 list prices; solo hobby free tiers differ). Methodology and raw JSON in <a href="https://github.com/b3-fun/b3-platform-benchmarks">b3-fun/b3-platform-benchmarks</a>.</em></p>

<details>
<summary><strong>View full 3-tier cost breakdown (Solo / Team / Scale)</strong></summary>

<br/>

| Stack | Vendors | External Keys | Solo (100/mo) | Team (1,000/mo · 4 devs) | Scale (10,000/mo · 5 devs) |
| :--- | :---: | :---: | ---: | ---: | ---: |
| **B3IQ Platform** (`512 MiB` · `b3iq.yaml`) | **1** | **0** | `$21.35` | **`$162.62`** | `$600.35` |
| **Vercel + Turso + Browserless + Remotion + AWS Lambda/S3 + OpenRouter** | 6 | 5 | `$1.21` | `$246.05` | `$489.50` |
| **Railway + Browserless + Remotion + AWS Lambda/S3 + OpenRouter** | 5 | 4 | `$6.21` | `$157.05` | `$380.50` |

</details>

## Quickstart

```bash
# Deploy directly from GitHub on B3IQ (zero secrets required)
npx b3iq deploy https://github.com/b3-fun/b3-launch-director

# Local tests & offline demo
uv run --with fastapi --with uvicorn --with httpx --with pytest pytest -v
DEMO_MODE=1 uv run --with-requirements requirements.txt uvicorn app.main:app --port 8000
```

<details>
<summary><strong>Endpoints, exports & CI evals</strong></summary>

<br/>

- **Outputs:** Goal-planned MP4/GIF demo video, `1440×900` desktop and `390×844` mobile PNGs, length-checked HN/X/PH/LinkedIn copy, competitor matrix, and `1200×630` SVG OG card.
- **Endpoints:** `GET /healthz`, `POST /api/kits`, `GET /api/kits/{id}/stream` (SSE), `PATCH /api/kits/{id}/checklist`, `GET /api/kits/{id}/og.svg`, `GET /api/kits/{id}/export.{md,zip}`, `GET /api/artifacts/{id}/{name}`, `POST /api/eval`.
- **Honest cost note:** For heavy MP4 rendering (3,000+ min/mo), DIY Remotion on AWS Lambda can undercut managed Render; B3IQ trades raw render margin for zero key wiring across 5–6 vendors.
- **CI evals:** `b3iq.yaml` validates `evals/cases.jsonl` against `evals/launch-kit.schema.json` and `evals/rubric.md`.

</details>

---

Apache-2.0 · Built on [B3IQ](https://b3iq.org) · [Browse all templates](https://b3iq.org/platform/templates)
