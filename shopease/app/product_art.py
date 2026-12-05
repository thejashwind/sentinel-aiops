"""Clean studio SVG artwork generator for ShopEase product galleries."""

from html import escape
from pathlib import Path

from app.catalog_data import CATALOG_PRODUCTS, CATEGORY_BY_SLUG

BASE_DIR = Path(__file__).resolve().parent.parent
PRODUCTS_IMG_DIR = BASE_DIR / "static" / "images" / "products"

VIEW_THEMES = [
    ("front", "Studio Front", "#f8fafc", "#e2e8f0", "#2563eb", "#0f172a"),
    ("angle", "Edition View", "#f1f5f9", "#dbeafe", "#0284c7", "#1e293b"),
    ("detail", "Craft & Spec", "#fafaf9", "#ede9fe", "#4f46e5", "#111827"),
]


def _shape_for_kind(kind: str, primary: str, dark: str) -> str:
    """Return recognizable layered studio vector art for a product type."""
    shapes = {
        "headphones": f"""
          <path d="M135 205 C135 110, 265 110, 265 205" fill="none" stroke="{dark}" stroke-width="18" stroke-linecap="round"/>
          <path d="M143 200 C143 122, 257 122, 257 200" fill="none" stroke="{primary}" stroke-width="6" stroke-linecap="round"/>
          <rect x="115" y="180" width="38" height="72" rx="18" fill="{dark}"/>
          <rect x="247" y="180" width="38" height="72" rx="18" fill="{dark}"/>
          <rect x="122" y="190" width="12" height="52" rx="6" fill="{primary}"/>
          <rect x="266" y="190" width="12" height="52" rx="6" fill="{primary}"/>""",
        "keyboard": f"""
          <rect x="70" y="138" width="260" height="108" rx="14" fill="{dark}"/>
          <rect x="82" y="148" width="236" height="86" rx="8" fill="#334155"/>
          <g fill="#f8fafc">
            <rect x="92" y="156" width="24" height="16" rx="3"/><rect x="121" y="156" width="24" height="16" rx="3"/>
            <rect x="150" y="156" width="24" height="16" rx="3"/><rect x="179" y="156" width="24" height="16" rx="3"/>
            <rect x="208" y="156" width="24" height="16" rx="3"/><rect x="237" y="156" width="24" height="16" rx="3"/>
            <rect x="266" y="156" width="42" height="16" rx="3"/>
            <rect x="92" y="178" width="34" height="16" rx="3"/><rect x="131" y="178" width="24" height="16" rx="3"/>
            <rect x="160" y="178" width="24" height="16" rx="3"/><rect x="189" y="178" width="24" height="16" rx="3"/>
            <rect x="218" y="178" width="24" height="16" rx="3"/><rect x="247" y="178" width="61" height="16" rx="3"/>
            <rect x="92" y="200" width="30" height="16" rx="3"/><rect x="127" y="200" width="128" height="16" rx="3" fill="{primary}"/>
            <rect x="260" y="200" width="48" height="16" rx="3"/>
          </g>""",
        "hub": f"""
          <rect x="88" y="158" width="224" height="68" rx="14" fill="{dark}"/>
          <path d="M52 192 H88" stroke="{primary}" stroke-width="10" stroke-linecap="round"/>
          <rect x="34" y="180" width="22" height="24" rx="5" fill="{primary}"/>
          <rect x="115" y="178" width="32" height="16" rx="3" fill="#94a3b8"/>
          <rect x="158" y="178" width="32" height="16" rx="3" fill="#94a3b8"/>
          <rect x="201" y="178" width="32" height="16" rx="3" fill="#94a3b8"/>
          <rect x="245" y="175" width="44" height="22" rx="4" fill="{primary}"/>
          <circle cx="103" cy="192" r="4" fill="#38bdf8"/>""",
        "stand": f"""
          <polygon points="105,222 295,222 275,236 125,236" fill="{dark}"/>
          <polygon points="145,140 285,120 278,136 138,156" fill="{primary}"/>
          <line x1="168" y1="150" x2="145" y2="224" stroke="{dark}" stroke-width="14" stroke-linecap="round"/>
          <line x1="252" y1="138" x2="262" y2="224" stroke="{dark}" stroke-width="14" stroke-linecap="round"/>""",
        "watch": f"""
          <rect x="172" y="96" width="56" height="58" rx="10" fill="#334155"/>
          <rect x="172" y="226" width="56" height="58" rx="10" fill="#334155"/>
          <rect x="148" y="138" width="104" height="104" rx="28" fill="{dark}"/>
          <rect x="160" y="150" width="80" height="80" rx="20" fill="#020617"/>
          <circle cx="200" cy="190" r="28" fill="none" stroke="{primary}" stroke-width="6" stroke-dasharray="120 45"/>
          <text x="200" y="196" text-anchor="middle" fill="#ffffff" font-size="16" font-weight="700" font-family="sans-serif">10:08</text>""",
        "lamp": f"""
          <ellipse cx="200" cy="242" rx="64" ry="12" fill="{dark}"/>
          <line x1="175" y1="240" x2="155" y2="168" stroke="#475569" stroke-width="10" stroke-linecap="round"/>
          <line x1="155" y1="168" x2="224" y2="122" stroke="{dark}" stroke-width="10" stroke-linecap="round"/>
          <polygon points="210,115 268,135 256,154 202,132" fill="{primary}"/>
          <polygon points="208,136 254,154 275,212 185,212" fill="rgba(250,204,21,0.28)"/>""",
        "speaker": f"""
          <rect x="148" y="106" width="104" height="164" rx="26" fill="{dark}"/>
          <circle cx="200" cy="158" r="30" fill="#1e293b" stroke="{primary}" stroke-width="5"/>
          <circle cx="200" cy="222" r="22" fill="#1e293b" stroke="#64748b" stroke-width="4"/>
          <circle cx="200" cy="158" r="10" fill="{primary}"/>""",
        "camera": f"""
          <rect x="108" y="140" width="184" height="112" rx="18" fill="{dark}"/>
          <rect x="155" y="118" width="76" height="26" rx="8" fill="#334155"/>
          <circle cx="206" cy="196" r="42" fill="#1e293b" stroke="#94a3b8" stroke-width="6"/>
          <circle cx="206" cy="196" r="24" fill="{primary}"/>
          <circle cx="198" cy="188" r="7" fill="#bae6fd"/>
          <circle cx="136" cy="162" r="6" fill="#ef4444"/>""",
        "phone": f"""
          <rect x="145" y="96" width="110" height="186" rx="20" fill="{dark}"/>
          <rect x="153" y="106" width="94" height="166" rx="14" fill="{primary}"/>
          <rect x="164" y="122" width="72" height="44" rx="10" fill="rgba(255,255,255,0.25)"/>
          <rect x="164" y="176" width="32" height="32" rx="8" fill="rgba(255,255,255,0.25)"/>
          <rect x="204" y="176" width="32" height="32" rx="8" fill="rgba(255,255,255,0.4)"/>
          <rect x="184" y="112" width="32" height="5" rx="2.5" fill="#0f172a"/>""",
        "tablet": f"""
          <rect x="96" y="110" width="208" height="156" rx="16" fill="{dark}"/>
          <rect x="108" y="122" width="184" height="132" rx="8" fill="{primary}"/>
          <rect x="124" y="138" width="96" height="96" rx="8" fill="rgba(255,255,255,0.22)"/>
          <line x1="258" y1="128" x2="292" y2="254" stroke="#f8fafc" stroke-width="8" stroke-linecap="round"/>""",
        "ereader": f"""
          <rect x="132" y="104" width="136" height="172" rx="14" fill="{dark}"/>
          <rect x="146" y="118" width="108" height="134" rx="6" fill="#fafaf9"/>
          <line x1="160" y1="142" x2="240" y2="142" stroke="#64748b" stroke-width="5" stroke-linecap="round"/>
          <line x1="160" y1="162" x2="232" y2="162" stroke="#94a3b8" stroke-width="4" stroke-linecap="round"/>
          <line x1="160" y1="180" x2="238" y2="180" stroke="#94a3b8" stroke-width="4" stroke-linecap="round"/>
          <line x1="160" y1="198" x2="220" y2="198" stroke="#94a3b8" stroke-width="4" stroke-linecap="round"/>
          <rect x="160" y="218" width="60" height="10" rx="4" fill="{primary}"/>""",
        "laptop": f"""
          <rect x="96" y="112" width="208" height="126" rx="10" fill="{dark}"/>
          <rect x="106" y="122" width="188" height="106" rx="5" fill="{primary}"/>
          <polygon points="74,242 326,242 308,260 92,260" fill="#475569"/>
          <rect x="172" y="245" width="56" height="6" rx="3" fill="#94a3b8"/>""",
        "monitor": f"""
          <rect x="78" y="102" width="244" height="138" rx="10" fill="{dark}"/>
          <rect x="88" y="112" width="224" height="118" rx="4" fill="{primary}"/>
          <rect x="186" y="240" width="28" height="28" fill="#475569"/>
          <rect x="144" y="264" width="112" height="10" rx="5" fill="{dark}"/>""",
        "hoodie": f"""
          <path d="M150 116 Q200 84 250 116 L286 150 L264 256 L136 256 L114 150 Z" fill="{primary}"/>
          <path d="M168 118 Q200 144 232 118" fill="none" stroke="#ffffff" stroke-width="5"/>
          <rect x="162" y="196" width="76" height="40" rx="10" fill="rgba(0,0,0,0.18)"/>""",
        "jacket": f"""
          <path d="M148 110 L252 110 L292 156 L268 258 L132 258 L108 156 Z" fill="{dark}"/>
          <line x1="200" y1="112" x2="200" y2="258" stroke="{primary}" stroke-width="6"/>
          <rect x="148" y="156" width="32" height="12" rx="4" fill="{primary}"/>""",
        "sneakers": f"""
          <path d="M88 212 C110 170, 160 156, 200 176 L286 196 C306 202, 314 218, 304 228 L88 228 Z" fill="{primary}"/>
          <rect x="86" y="224" width="224" height="18" rx="9" fill="#ffffff" stroke="{dark}" stroke-width="3"/>
          <line x1="170" y1="176" x2="188" y2="192" stroke="#ffffff" stroke-width="4" stroke-linecap="round"/>
          <line x1="190" y1="180" x2="208" y2="196" stroke="#ffffff" stroke-width="4" stroke-linecap="round"/>""",
        "shirt": f"""
          <path d="M150 108 L250 108 L286 152 L254 258 L146 258 L114 152 Z" fill="{primary}"/>
          <polygon points="172,108 200,136 228,108" fill="#ffffff"/>
          <line x1="200" y1="136" x2="200" y2="256" stroke="rgba(255,255,255,0.6)" stroke-width="3"/>""",
        "trousers": f"""
          <path d="M142 104 L258 104 L268 264 L214 264 L200 170 L186 264 L132 264 Z" fill="{dark}"/>
          <rect x="142" y="104" width="116" height="18" fill="{primary}"/>""",
        "loafers": f"""
          <path d="M98 204 C122 174, 178 176, 214 192 L292 204 C308 208, 312 224, 296 232 L98 232 Z" fill="{primary}"/>
          <rect x="158" y="184" width="44" height="14" rx="5" fill="{dark}"/>
          <rect x="96" y="232" width="206" height="12" rx="5" fill="{dark}"/>""",
        "dress": f"""
          <path d="M164 106 L236 106 L222 162 L276 264 L124 264 L178 162 Z" fill="{primary}"/>
          <rect x="174" y="156" width="52" height="12" rx="4" fill="{dark}"/>""",
        "cardigan": f"""
          <path d="M146 112 L254 112 L286 156 L262 258 L138 258 L114 156 Z" fill="{primary}"/>
          <line x1="200" y1="112" x2="200" y2="258" stroke="#ffffff" stroke-width="4"/>
          <circle cx="192" cy="156" r="4" fill="{dark}"/><circle cx="192" cy="184" r="4" fill="{dark}"/>
          <circle cx="192" cy="212" r="4" fill="{dark}"/>""",
        "tote": f"""
          <path d="M162 140 C162 96, 238 96, 238 140" fill="none" stroke="{dark}" stroke-width="10"/>
          <polygon points="122,140 278,140 264,258 136,258" fill="{primary}" rx="12"/>
          <rect x="164" y="170" width="72" height="10" rx="5" fill="rgba(255,255,255,0.45)"/>""",
        "coffee": f"""
          <rect x="116" y="106" width="168" height="156" rx="16" fill="{dark}"/>
          <rect x="132" y="122" width="136" height="36" rx="8" fill="{primary}"/>
          <rect x="158" y="196" width="64" height="48" rx="8" fill="#f8fafc"/>
          <path d="M222 206 H236 A10 10 0 0 1 236 228 H222" fill="none" stroke="#f8fafc" stroke-width="6"/>""",
        "airfryer": f"""
          <rect x="132" y="102" width="136" height="162" rx="28" fill="{dark}"/>
          <rect x="154" y="122" width="92" height="34" rx="10" fill="{primary}"/>
          <rect x="148" y="180" width="104" height="68" rx="14" fill="#334155"/>
          <rect x="184" y="198" width="32" height="12" rx="6" fill="#f8fafc"/>""",
        "book": f"""
          <rect x="132" y="102" width="136" height="172" rx="10" fill="{primary}"/>
          <rect x="132" y="102" width="22" height="172" rx="4" fill="{dark}"/>
          <rect x="172" y="136" width="76" height="14" rx="4" fill="#ffffff"/>
          <rect x="172" y="160" width="56" height="8" rx="4" fill="rgba(255,255,255,0.6)"/>""",
        "notebook": f"""
          <rect x="118" y="114" width="128" height="158" rx="10" fill="#cbd5e1"/>
          <rect x="136" y="104" width="128" height="158" rx="10" fill="{dark}"/>
          <rect x="154" y="96" width="128" height="158" rx="10" fill="{primary}"/>
          <rect x="178" y="130" width="80" height="18" rx="5" fill="#ffffff"/>""",
        "pen": f"""
          <g transform="rotate(-35 200 185)">
            <rect x="108" y="172" width="170" height="22" rx="8" fill="{primary}"/>
            <polygon points="278,172 308,183 278,194" fill="{dark}"/>
            <rect x="128" y="166" width="56" height="5" rx="2.5" fill="{dark}"/>
          </g>""",
        "yogamat": f"""
          <rect x="92" y="162" width="216" height="58" rx="29" fill="{primary}"/>
          <circle cx="278" cy="191" r="29" fill="{dark}"/>
          <circle cx="278" cy="191" r="14" fill="#e2e8f0"/>""",
        "dumbbell": f"""
          <rect x="120" y="176" width="160" height="24" rx="8" fill="#64748b"/>
          <rect x="94" y="138" width="28" height="100" rx="8" fill="{dark}"/>
          <rect x="124" y="148" width="20" height="80" rx="6" fill="{primary}"/>
          <rect x="256" y="148" width="20" height="80" rx="6" fill="{primary}"/>
          <rect x="278" y="138" width="28" height="100" rx="8" fill="{dark}"/>""",
        "backpack": f"""
          <path d="M168 112 C168 92, 232 92, 232 112" fill="none" stroke="{dark}" stroke-width="10"/>
          <rect x="128" y="114" width="144" height="154" rx="28" fill="{primary}"/>
          <rect x="148" y="182" width="104" height="66" rx="14" fill="{dark}"/>
          <rect x="166" y="146" width="68" height="12" rx="6" fill="rgba(255,255,255,0.6)"/>""",
    }
    return shapes.get(kind, shapes["headphones"])


def render_product_svg(
    name: str,
    brand: str,
    category: str,
    art_kind: str,
    view_index: int = 0,
    accent: str = "#2563eb",
) -> str:
    """Build a crisp 400x340 studio SVG illustration for a product gallery angle."""
    _, view_label, bg_top, bg_bot, default_primary, dark = VIEW_THEMES[
        view_index % len(VIEW_THEMES)
    ]
    primary = accent if view_index == 0 else default_primary
    if view_index == 2:
        primary = "#0f766e"
    shape = _shape_for_kind(art_kind, primary, dark)
    safe_brand = escape(brand.upper())
    safe_cat = escape(category)
    safe_view = escape(view_label)

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 340" role="img" aria-label="{escape(name)} - {safe_view}">
  <defs>
    <linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="{bg_top}"/>
      <stop offset="100%" stop-color="{bg_bot}"/>
    </linearGradient>
    <radialGradient id="shadow" cx="50%" cy="50%" r="50%">
      <stop offset="0%" stop-color="rgba(15,23,42,0.18)"/>
      <stop offset="100%" stop-color="rgba(15,23,42,0)"/>
    </radialGradient>
  </defs>
  <rect width="400" height="340" rx="18" fill="url(#bg)"/>
  <circle cx="326" cy="54" r="78" fill="rgba(255,255,255,0.35)"/>
  <ellipse cx="200" cy="272" rx="115" ry="18" fill="url(#shadow)"/>
  {shape}
  <rect x="18" y="18" width="124" height="26" rx="13" fill="rgba(255,255,255,0.88)"/>
  <text x="80" y="35" text-anchor="middle" fill="#334155" font-size="11" font-weight="700" font-family="system-ui,sans-serif">{safe_brand}</text>
  <rect x="266" y="18" width="116" height="26" rx="13" fill="rgba(15,23,42,0.08)"/>
  <text x="324" y="35" text-anchor="middle" fill="#475569" font-size="10.5" font-weight="600" font-family="system-ui,sans-serif">{safe_view}</text>
  <text x="200" y="316" text-anchor="middle" fill="#64748b" font-size="11.5" font-weight="600" font-family="system-ui,sans-serif">{safe_cat}</text>
</svg>
"""


def get_product_image_urls(slug: str) -> list[str]:
    """Return the 3 static SVG gallery URLs for a product slug."""
    return [
        f"/static/images/products/{slug}-front.svg",
        f"/static/images/products/{slug}-angle.svg",
        f"/static/images/products/{slug}-detail.svg",
    ]


def ensure_product_images() -> list[str]:
    """Generate static SVG product gallery assets if missing."""
    PRODUCTS_IMG_DIR.mkdir(parents=True, exist_ok=True)
    written: list[str] = []
    for prod in CATALOG_PRODUCTS:
        slug = str(prod["slug"])
        cat_info = CATEGORY_BY_SLUG.get(str(prod["category_slug"]), {})
        accent = cat_info.get("accent", "#2563eb")
        for idx, (suffix, *_rest) in enumerate(VIEW_THEMES):
            out = PRODUCTS_IMG_DIR / f"{slug}-{suffix}.svg"
            if not out.exists():
                svg = render_product_svg(
                    name=str(prod["name"]),
                    brand=str(prod["brand"]),
                    category=str(prod["category"]),
                    art_kind=str(prod["art_kind"]),
                    view_index=idx,
                    accent=accent,
                )
                out.write_text(svg, encoding="utf-8")
                written.append(str(out))
    return written
