"""Markdown and ZIP bundle exporters for completed launch kits."""

from __future__ import annotations

import io
import json
import re
import zipfile
from typing import Any


def slugify(value: str) -> str:
    cleaned = re.sub(r"[^a-z0-9]+", "-", (value or "launch-kit").lower()).strip("-")
    return cleaned[:48] or "launch-kit"


def render_kit_markdown(record: dict[str, Any]) -> str:
    kit = record.get("kit") or {}
    media = record.get("media") or {}
    hn = record.get("hn") or {}
    hygiene = record.get("hygiene") or {}

    product = record.get("product_name") or "Product"
    url = record.get("final_url") or record.get("url") or ""
    audience = record.get("audience") or "Developers and early adopters"

    show_hn = kit.get("show_hn") or {}
    x_thread = kit.get("x_thread") or []
    social = kit.get("social_blurbs") or {}
    matrix = kit.get("competitor_matrix") or []
    checklist = kit.get("launch_checklist") or []
    stories = hn.get("stories") or []

    lines: list[str] = [
        f"# Launch Kit: {product}",
        "",
        f"- **URL**: {url}",
        f"- **Target Audience**: {audience}",
        f"- **Generated**: {record.get('completed_at') or record.get('created_at')}",
        f"- **Copy Hygiene Score**: {hygiene.get('score', 'n/a')}/100",
        "",
        "## Product Brief",
        "",
        str(kit.get("product_summary") or "No summary recorded."),
        "",
        "### Positioning Angle",
        "",
        str(kit.get("positioning_angle") or "No positioning angle recorded."),
        "",
        "---",
        "",
        "## Show HN Draft",
        "",
        f"**Title ({len(str(show_hn.get('title') or ''))}/80 chars):**",
        f"`{show_hn.get('title') or ''}`",
        "",
        str(show_hn.get("body") or ""),
        "",
    ]

    tips = show_hn.get("first_comment_tips") or []
    if tips:
        lines.append("### Maker Reply Notes")
        lines.append("")
        for tip in tips:
            lines.append(f"- {tip}")
        lines.append("")

    lines.extend(["---", "", "## X Launch Thread", ""])
    for post in x_thread:
        idx = post.get("index")
        text = str(post.get("text") or "")
        hint = str(post.get("media_hint") or "")
        lines.append(f"### Post {idx} ({len(text)}/280 chars)")
        lines.append("")
        lines.append(text)
        if hint:
            lines.append("")
            lines.append(f"_Media cue: {hint}_")
        lines.append("")

    lines.extend(
        [
            "---",
            "",
            "## Product Hunt, LinkedIn & Changelog",
            "",
            f"**Product Hunt Tagline ({len(str(social.get('product_hunt_tagline') or ''))}/60 chars):** "
            f"{social.get('product_hunt_tagline') or ''}",
            "",
            "### Product Hunt Maker Comment",
            "",
            str(social.get("product_hunt_maker_comment") or ""),
            "",
            "### LinkedIn Post",
            "",
            str(social.get("linkedin_post") or ""),
            "",
            "### Release Changelog Blurb",
            "",
            str(social.get("changelog_blurb") or ""),
            "",
            "---",
            "",
            "## Competitive Matrix (Hacker News Grounded)",
            "",
            "| Competitor | HN Signal | Strength | Pain / Gap | Our Edge |",
            "|---|---|---|---|---|",
        ]
    )

    for row in matrix:
        def cell(val: Any) -> str:
            return str(val or "").replace("|", "\\|").replace("\n", " ").strip()

        comp = cell(row.get("competitor"))
        hn_url = str(row.get("hn_url") or "").strip()
        signal = cell(row.get("hn_signal"))
        if hn_url:
            signal = f"[{signal}]({hn_url})"
        lines.append(
            f"| {comp} | {signal} | {cell(row.get('strength'))} | "
            f"{cell(row.get('gap_or_pain'))} | {cell(row.get('our_edge'))} |"
        )
    lines.append("")

    if stories:
        lines.extend(["### Source Hacker News Threads", ""])
        for st in stories[:12]:
            title = st.get("title") or "Untitled thread"
            hn_link = st.get("hn_url") or st.get("url") or ""
            pts = st.get("points")
            cmts = st.get("comments")
            lines.append(f"- [{title}]({hn_link}) ({pts} pts, {cmts} comments)")
        lines.append("")

    lines.extend(["---", "", "## Media Assets", ""])
    video = media.get("video") or {}
    if video.get("goal"):
        lines.append(f"- **Demo Video Goal**: {video.get('goal')}")
    if video.get("status"):
        lines.append(f"- **Video Render Status**: {video.get('status')}")
    mp4_link = video.get("proxy_mp4_url") or video.get("mp4_url") or video.get("direct_mp4_url")
    if mp4_link:
        lines.append(f"- **MP4 Video**: {mp4_link}")
    gif_link = video.get("proxy_gif_url") or video.get("gif_url") or video.get("direct_gif_url")
    if gif_link:
        lines.append(f"- **GIF Preview**: {gif_link}")
    poster_link = video.get("proxy_poster_url") or video.get("poster_url") or video.get("direct_poster_url")
    if poster_link:
        lines.append(f"- **Video Poster**: {poster_link}")
    desktop = media.get("desktop_screenshot") or {}
    mobile = media.get("mobile_screenshot") or {}
    desktop_link = desktop.get("proxy_url") or desktop.get("url") or desktop.get("direct_url")
    if desktop_link:
        lines.append(f"- **Desktop Screenshot (1440×900)**: {desktop_link}")
    mobile_link = mobile.get("proxy_url") or mobile.get("url") or mobile.get("direct_url")
    if mobile_link:
        lines.append(f"- **Mobile Screenshot (390×844)**: {mobile_link}")
    lines.append("")

    lines.extend(["---", "", "## Launch Checklist", ""])
    for item in checklist:
        box = "x" if item.get("done") else " "
        phase = item.get("phase") or "Launch"
        lines.append(f"- [{box}] **[{phase}] {item.get('task')}** — {item.get('detail')}")
    lines.append("")

    return "\n".join(lines).strip() + "\n"


def build_kit_zip(record: dict[str, Any], og_svg: str | None) -> bytes:
    """Package the full launch kit into an in-memory ZIP bundle."""
    buf = io.BytesIO()
    slug = slugify(str(record.get("product_name") or "launch-kit"))
    kit = record.get("kit") or {}
    show_hn = kit.get("show_hn") or {}
    x_thread = kit.get("x_thread") or []

    show_hn_txt = f"{show_hn.get('title') or ''}\n\n{show_hn.get('body') or ''}\n"
    x_thread_txt = "\n\n---\n\n".join(
        f"[{p.get('index')}/{len(x_thread)}] ({len(str(p.get('text') or ''))}/280)\n{p.get('text') or ''}"
        + (f"\n[Media: {p.get('media_hint')}]" if p.get("media_hint") else "")
        for p in x_thread
    ) + "\n"

    with zipfile.ZipFile(buf, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(f"{slug}/launch-kit.md", render_kit_markdown(record))
        zf.writestr(f"{slug}/show-hn.txt", show_hn_txt)
        zf.writestr(f"{slug}/x-thread.txt", x_thread_txt)
        if og_svg:
            zf.writestr(f"{slug}/og-card.svg", og_svg)
        zf.writestr(f"{slug}/kit.json", json.dumps(record, indent=2, ensure_ascii=False))

    return buf.getvalue()
