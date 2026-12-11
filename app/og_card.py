"""Industrial 1200x630 SVG Open Graph card generator (zero external dependencies)."""

from __future__ import annotations

import textwrap
from typing import Any
from urllib.parse import urlparse
from xml.sax.saxutils import escape


def _wrap_lines(text: str, width: int, max_lines: int) -> list[str]:
    cleaned = " ".join((text or "").split())
    if not cleaned:
        return []
    lines = textwrap.wrap(cleaned, width=width, break_long_words=True, break_on_hyphens=True)
    if len(lines) > max_lines:
        trimmed = lines[:max_lines]
        last = trimmed[-1]
        trimmed[-1] = (last[: max(1, width - 1)].rstrip(" ,.;:-") + "…") if len(last) >= width - 1 else (last + "…")
        return trimmed
    return lines


def render_og_svg(
    *,
    product_name: str,
    url: str,
    eyebrow: str,
    headline: str,
    subline: str,
    metrics: list[dict[str, str]] | None = None,
) -> str:
    """Render a crisp 1200x630 SVG OG card in the B3IQ industrial design system."""
    host = (urlparse(url).netloc or url).removeprefix("www.")[:48]
    safe_eyebrow = escape((eyebrow or "LAUNCH KIT").upper()[:44])
    safe_product = escape((product_name or host)[:40])
    safe_host = escape(host)

    headline_lines = _wrap_lines(headline or product_name, width=28, max_lines=3)
    subline_lines = _wrap_lines(subline or "", width=62, max_lines=2)

    metric_items = [
        {
            "label": str(m.get("label") or "").strip().upper()[:22],
            "value": str(m.get("value") or "").strip()[:24],
        }
        for m in (metrics or [])
        if isinstance(m, dict) and (m.get("label") or m.get("value"))
    ][:3]
    if not metric_items:
        metric_items = [
            {"label": "TARGET", "value": host[:22]},
            {"label": "STACK", "value": "B3IQ RENDER + HN"},
            {"label": "KEYS", "value": "ZERO EXTERNAL"},
        ]

    # Build headline SVG tspans
    headline_y = 228
    headline_svg = []
    for idx, line in enumerate(headline_lines):
        y = headline_y + idx * 66
        headline_svg.append(
            f'<text x="84" y="{y}" fill="#F3F4F8" '
            f'font-family="ui-sans-serif, system-ui, -apple-system, Helvetica Neue, Arial, sans-serif" '
            f'font-size="56" font-weight="700" letter-spacing="-1.2">{escape(line)}</text>'
        )

    sub_start_y = headline_y + max(1, len(headline_lines)) * 66 + 18
    subline_svg = []
    for idx, line in enumerate(subline_lines):
        y = sub_start_y + idx * 32
        subline_svg.append(
            f'<text x="84" y="{y}" fill="#A7ABBE" '
            f'font-family="ui-sans-serif, system-ui, -apple-system, Helvetica Neue, Arial, sans-serif" '
            f'font-size="23" font-weight="400">{escape(line)}</text>'
        )

    # Bottom metric rail (3 flat cells separated by 1px vertical rules)
    rail_y = 486
    rail_h = 88
    rail_x = 84
    rail_w = 1032
    col_w = rail_w // max(1, len(metric_items))
    metrics_svg = [
        f'<rect x="{rail_x}" y="{rail_y}" width="{rail_w}" height="{rail_h}" rx="8" '
        f'fill="#11172F" stroke="#2D3761" stroke-width="1"/>'
    ]
    for i, item in enumerate(metric_items):
        cx = rail_x + i * col_w
        if i > 0:
            metrics_svg.append(
                f'<line x1="{cx}" y1="{rail_y + 14}" x2="{cx}" y2="{rail_y + rail_h - 14}" '
                f'stroke="#2D3761" stroke-width="1"/>'
            )
        metrics_svg.append(
            f'<text x="{cx + 24}" y="{rail_y + 34}" fill="#9496A8" '
            f'font-family="ui-monospace, SFMono-Regular, Menlo, monospace" '
            f'font-size="13" letter-spacing="1.4">{escape(item["label"])}</text>'
        )
        metrics_svg.append(
            f'<text x="{cx + 24}" y="{rail_y + 66}" fill="#E6E8F0" '
            f'font-family="ui-monospace, SFMono-Regular, Menlo, monospace" '
            f'font-size="22" font-weight="600">{escape(item["value"])}</text>'
        )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="630" viewBox="0 0 1200 630" role="img" aria-label="{safe_product} Launch Card">
  <rect width="1200" height="630" fill="#0B0F1E"/>
  <g stroke="#1C2446" stroke-width="1">
    <line x1="0" y1="84" x2="1200" y2="84"/>
    <line x1="0" y1="546" x2="1200" y2="546"/>
    <line x1="84" y1="0" x2="84" y2="630"/>
    <line x1="1116" y1="0" x2="1116" y2="630"/>
  </g>
  <rect x="44" y="44" width="1112" height="542" rx="10" fill="#0E1429" stroke="#26305A" stroke-width="1.2"/>
  <circle cx="62" cy="62" r="3" fill="#535C89"/>
  <circle cx="1138" cy="62" r="3" fill="#535C89"/>
  <circle cx="62" cy="568" r="3" fill="#535C89"/>
  <circle cx="1138" cy="568" r="3" fill="#535C89"/>

  <rect x="84" y="88" width="14" height="14" rx="2" fill="#2450FF"/>
  <text x="110" y="100" fill="#D9D9D9" font-family="ui-monospace, SFMono-Regular, Menlo, monospace" font-size="16" font-weight="600" letter-spacing="1.8">{safe_eyebrow}</text>
  <rect x="860" y="76" width="256" height="36" rx="18" fill="#15204B" stroke="#2450FF" stroke-width="1"/>
  <text x="988" y="99" text-anchor="middle" fill="#D9D9D9" font-family="ui-monospace, SFMono-Regular, Menlo, monospace" font-size="14">{safe_host}</text>

  <line x1="84" y1="138" x2="1116" y2="138" stroke="#1E274B" stroke-width="1"/>

  {''.join(headline_svg)}
  {''.join(subline_svg)}

  {''.join(metrics_svg)}

  <text x="84" y="610" fill="#6B6D77" font-family="ui-monospace, SFMono-Regular, Menlo, monospace" font-size="13" letter-spacing="1.2">LAUNCH DIRECTOR // B3IQ</text>
  <text x="1116" y="610" text-anchor="end" fill="#6B6D77" font-family="ui-monospace, SFMono-Regular, Menlo, monospace" font-size="13">{safe_product}</text>
</svg>
"""


def build_og_svg_from_kit(kit_record: dict[str, Any]) -> str:
    kit = kit_record.get("kit") or {}
    og = kit.get("og_card") or {}
    return render_og_svg(
        product_name=str(kit_record.get("product_name") or "Product"),
        url=str(kit_record.get("final_url") or kit_record.get("url") or ""),
        eyebrow=str(og.get("eyebrow") or "SHOW HN LAUNCH BRIEF"),
        headline=str(og.get("headline") or kit_record.get("product_name") or "Launch Kit"),
        subline=str(og.get("subline") or kit.get("positioning_angle") or ""),
        metrics=og.get("metrics") if isinstance(og.get("metrics"), list) else None,
    )
