"""
renderer_love.py  —  Love Page  |  10 Premium Templates
═══════════════════════════════════════════════════════════════

Purpose: Standalone renderer for the LOVE / ROMANTIC content page.
         Completely separate from dark psychology renderer_v3.py
         so both pages look like different creators.

Templates:
  soft_dawn     · velvet_rose  · misty_linen  · dusk_violet  · golden_hour
  sage_whisper  · rose_dust    · midnight_blue · ivory_silk   · blush_noir

FIX LOG:
  2026-07-14 — Font-scaling loop only ever scaled DOWN. Short 1-2 line
  quotes rendered at base size (68/46/34px) which filled barely ~20% of
  MAX_H, making them look small/lost on the 1080x1920 canvas — this was
  the cause of V3 output looking less professional than V2. Added a
  bounded scale-UP branch (see generate_love_image). Backup of the
  pre-fix version saved as renderer_backup_before_scalefix_2026-07-14.py.

Standalone CLI:
  python renderer_love.py                          # render all 10
  python renderer_love.py --template velvet_rose   # one template
  python renderer_love.py --template all --out my_dir
  python renderer_love.py --quote my.txt --label "just for you" --wm @mypage

Dependencies: pillow  numpy
"""

from __future__ import annotations
import argparse
import numpy as np
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageFilter

_HERE         = Path(__file__).resolve().parent
_PROJECT_ROOT = _HERE.parent.parent if _HERE.name == "engine" else _HERE

PALETTES: dict[str, dict] = {
    "soft_dawn": {
        "label":  "SOFT DAWN", "about":  "Dark warm purple-navy · dusty rose accent · tender, intimate",
        "bg":     (12,   8,  14), "text":   (248, 238, 228, 255), "accent": (195, 145, 155, 225),
        "wm":     (195, 145, 155,  88), "grain":  1.0, "vign":   0.55, "spot":   (1.30, 0.80, 1.00),
        "glow_r": 10, "glow_a": 0.25,
    },
    "velvet_rose": {
        "label":  "VELVET ROSE", "about":  "Deep velvety dark burgundy · muted rose accent · deep romance, passion",
        "bg":     (16,   8,  10), "text":   (252, 240, 232, 255), "accent": (210, 138, 148, 225),
        "wm":     (210, 138, 148,  88), "grain":  1.1, "vign":   0.60, "spot":   (1.50, 0.80, 0.90),
        "glow_r": 10, "glow_a": 0.28,
    },
    "misty_linen": {
        "label":  "MISTY LINEN", "about":  "Very dark warm gray · sand accent · cozy, intimate, timeless",
        "bg":     (18,  16,  14), "text":   (245, 238, 225, 255), "accent": (188, 155, 128, 225),
        "wm":     (188, 155, 128,  88), "grain":  1.0, "vign":   0.52, "spot":   (1.20, 1.00, 0.80),
        "glow_r":  9, "glow_a": 0.22,
    },
    "dusk_violet": {
        "label":  "DUSK VIOLET", "about":  "Deep purple-mauve darkness · amethyst accent · dreamy, ethereal, magical",
        "bg":     (14,   9,  17), "text":   (242, 234, 250, 255), "accent": (178, 138, 198, 225),
        "wm":     (178, 138, 198,  88), "grain":  1.1, "vign":   0.60, "spot":   (0.90, 0.70, 1.50),
        "glow_r": 10, "glow_a": 0.28,
    },
    "golden_hour": {
        "label":  "GOLDEN HOUR", "about":  "Dark espresso-amber · warm gold accent · sunset, warmth, golden memories",
        "bg":     (16,  10,   6), "text":   (252, 242, 224, 255), "accent": (200, 158,  88, 225),
        "wm":     (200, 158,  88,  88), "grain":  1.1, "vign":   0.58, "spot":   (1.60, 1.00, 0.50),
        "glow_r": 10, "glow_a": 0.28,
    },
    "sage_whisper": {
        "label":  "SAGE WHISPER", "about":  "Very dark muted teal-gray · sage accent · calm, tender, growing love",
        "bg":     ( 9,  14,  13), "text":   (228, 238, 232, 255), "accent": (128, 168, 148, 225),
        "wm":     (128, 168, 148,  88), "grain":  1.0, "vign":   0.55, "spot":   (0.80, 1.30, 1.00),
        "glow_r":  9, "glow_a": 0.24,
    },
    "rose_dust": {
        "label":  "ROSE DUST", "about":  "Deep dusty pink-gray · dusty coral accent · soft, vulnerable, tender",
        "bg":     (16,  11,  12), "text":   (248, 238, 236, 255), "accent": (198, 130, 128, 225),
        "wm":     (198, 130, 128,  88), "grain":  1.1, "vign":   0.58, "spot":   (1.40, 0.80, 0.90),
        "glow_r": 10, "glow_a": 0.26,
    },
    "midnight_blue": {
        "label":  "MIDNIGHT BLUE", "about":  "Deep romantic midnight blue · periwinkle accent · starlit, forever",
        "bg":     ( 8,  10,  20), "text":   (228, 234, 252, 255), "accent": (118, 148, 202, 225),
        "wm":     (118, 148, 202,  88), "grain":  1.0, "vign":   0.58, "spot":   (0.80, 0.90, 1.50),
        "glow_r": 10, "glow_a": 0.25,
    },
    "ivory_silk": {
        "label":  "IVORY SILK", "about":  "Warm ivory cream · terracotta-rose accent · pure, tender, letter-feel",
        "bg":     (245, 240, 231), "text":   ( 32,  22,  18, 255), "accent": (165, 118,  98, 215),
        "wm":     (165, 118,  98, 138), "grain":  0.7, "vign":   0.05, "spot":   None,
        "glow_r":  0, "glow_a":  0.0,
    },
    "blush_noir": {
        "label":  "BLUSH NOIR", "about":  "Near-black with subtle blush undertone · coral accent · intimate secrets",
        "bg":     (16,  10,  11), "text":   (250, 238, 230, 255), "accent": (218, 148, 138, 225),
        "wm":     (218, 148, 138,  88), "grain":  1.0, "vign":   0.55, "spot":   (1.50, 0.80, 0.85),
        "glow_r": 10, "glow_a": 0.26,
    },
}

TEMPLATE_ROTATION: list[str] = [
    "soft_dawn", "velvet_rose", "misty_linen", "dusk_violet", "golden_hour",
    "sage_whisper", "rose_dust", "midnight_blue", "ivory_silk", "blush_noir",
]

def get_template_for_rank(rank: int) -> str:
    return TEMPLATE_ROTATION[(int(rank) - 1) % len(TEMPLATE_ROTATION)]

_bg_cache: dict[str, Image.Image] = {}

def _make_background(W: int, H: int, pal: dict, seed: int = 42) -> Image.Image:
    key = pal["label"]
    if key in _bg_cache:
        return _bg_cache[key].copy()
    np.random.seed(seed)
    r, g, b   = pal["bg"]
    is_light  = (r + g + b) > 450
    arr       = np.full((H, W, 3), [r, g, b], dtype=np.float32)
    if is_light:
        yi   = np.arange(H, dtype=np.float32)
        edge = np.abs(yi / H - 0.5) * 2
        arr *= (1.0 - edge * pal["vign"]).reshape(H, 1, 1)
    else:
        cy, cx = H / 2.0, W / 2.0
        yi, xi = np.ogrid[:H, :W]
        dist = np.sqrt(((xi - cx) / W) ** 2 + ((yi - cy) / H) ** 2)
        vig  = 1.0 - np.clip(dist * pal["vign"], 0, 0.25)
        for c in range(3):
            arr[:, :, c] *= vig
        top  = H // 4
        mask = np.linspace(0.75, 1.0, top, dtype=np.float32)
        arr[:top] *= mask.reshape(-1, 1, 1)
        if pal["spot"] is not None:
            sw   = pal["spot"]
            scy, scx = H * 0.44, W * 0.50
            sp   = np.exp(
                -(((xi - scx) / (W * 0.38)) ** 2
                  + ((yi - scy) / (H * 0.28)) ** 2) * 3.5
            ) * 7.0
            arr[:, :, 0] = np.clip(arr[:, :, 0] + sp * sw[0], 0, 255)
            arr[:, :, 1] = np.clip(arr[:, :, 1] + sp * sw[1], 0, 255)
            arr[:, :, 2] = np.clip(arr[:, :, 2] + sp * sw[2], 0, 255)
    gn   = pal["grain"]
    fine = np.random.normal(0, gn,        (H,     W,     3))
    coar = np.random.normal(0, gn * 0.45, (H // 2, W // 2, 3))
    cu   = np.repeat(np.repeat(coar, 2, axis=0), 2, axis=1)
    ch, cw = cu.shape[:2]
    if ch < H: cu = np.pad(cu, ((0, H - ch), (0, 0), (0, 0)))
    if cw < W: cu = np.pad(cu, ((0, 0), (0, W - cw), (0, 0)))
    arr  = np.clip(arr + fine * 0.68 + cu[:H, :W] * 0.32, 0, 255).astype(np.uint8)
    img            = Image.fromarray(arr, "RGB")
    _bg_cache[key] = img
    return img.copy()

def _lf(paths, size: int) -> ImageFont.FreeTypeFont:
    if isinstance(paths, str):
        paths = [paths]
    for p in paths:
        try:
            return ImageFont.truetype(str(p), size)
        except Exception:
            pass
    return ImageFont.load_default()

def _find_fonts(project_root: Path):
    cfg = project_root / "config" / "fonts"
    quote_cands = [
        cfg / "base.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSerif-Regular.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf",
    ]
    hook_cands = [
        cfg / "sans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]
    qf = next((str(p) for p in quote_cands if Path(p).exists()), None)
    hf = next((str(p) for p in hook_cands  if Path(p).exists()), None)
    return qf, hf

def _tw(text, font, draw):
    bb = draw.textbbox((0, 0), text, font=font)
    return bb[2] - bb[0]

def _th(text, font, draw):
    bb = draw.textbbox((0, 0), text, font=font)
    return bb[3] - bb[1]

def _wrap(text, font, max_w, draw):
    if not text.strip():
        return [""]
    words = text.split()
    lines, cur = [], [words[0]]
    for w in words[1:]:
        if _tw(" ".join(cur + [w]), font, draw) <= max_w:
            cur.append(w)
        else:
            lines.append(" ".join(cur))
            cur = [w]
    if cur:
        lines.append(" ".join(cur))
    return lines

def _draw_c(draw, text, cx, y, font, fill, letter_spacing=0):
    if not letter_spacing:
        x = cx - _tw(text, font, draw) // 2
        draw.text((x, y), text, font=font, fill=fill)
        return
    cws   = [_tw(c, font, draw) for c in text]
    total = sum(cws) + letter_spacing * max(0, len(text) - 1)
    x     = cx - total // 2
    for ch, cw in zip(text, cws):
        draw.text((x, y), ch, font=font, fill=fill)
        x += cw + letter_spacing

def _three_dot_rule(draw, cx, y, half_len, accent, dot_r=3, gap=22):
    draw.line([(cx - half_len, y), (cx - gap - dot_r, y)], fill=accent, width=1)
    for ox in (-gap * 2, 0, gap * 2):
        draw.ellipse(
            [(cx + ox - dot_r, y - dot_r), (cx + ox + dot_r, y + dot_r)],
            fill=accent,
        )
    draw.line([(cx + gap + dot_r, y), (cx + half_len, y)], fill=accent, width=1)

def generate_love_image(
    text, label_text="for you", watermark_text="@yourpage", output_path="/tmp/love_out.png",
    typography_hint="medium", template="soft_dawn", project_root=None, seed=42,
) -> dict:
    """
    Render a single 1080 × 1920 love-page quote image.
    Returns {output_path, template, overflow_detected, font_size_used, lines_rendered}
    """
    W, H  = 1080, 1920
    CX    = W // 2
    MAX_W = 760
    MAX_H = H * 0.65

    pal  = PALETTES.get(template, PALETTES["soft_dawn"])
    root = project_root or _PROJECT_ROOT
    qfp, hfp = _find_fonts(root)

    SIZE_MAP = {
        "short":  (68, 19, 13),
        "medium": (46, 18, 13),
        "long":   (34, 16, 12),
    }
    base_q, base_h, base_w = SIZE_MAP.get(typography_hint, SIZE_MAP["medium"])

    label_font = _lf([hfp] if hfp else [], base_h)
    wm_font    = _lf([hfp] if hfp else [], base_w)

    bg = _make_background(W, H, pal, seed=seed)

    _ml = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    _md = ImageDraw.Draw(_ml)

    # ── Dynamic font scaling ──────────────────────────────────────────────────
    # FIX (2026-07-14): the original loop only ever scaled DOWN. A short 1-2
    # line quote at base_q (68/46/34px) filled barely ~20% of MAX_H, so it
    # rendered small and visually lost in the middle of the 1080x1920 canvas
    # — this is what made V3 output look less professional than V2. Now we
    # also scale UP for short text, bounded by MAX_SCALE so a tiny quote never
    # balloons into an ugly oversized word. Long quotes still scale down
    # exactly as before — that logic is untouched.
    MIN_FILL = MAX_H * 0.40
    MAX_SCALE = 1.6

    stanzas_raw = (text or "").split("\n\n")

    def _measure(scale_val):
        cur = max(22, int(base_q * scale_val))
        lsp_ = int(cur * 0.52)
        esp_ = int(cur * 1.90)
        font_ = _lf([qfp] if qfp else [], cur)
        total = 0
        wrapped_ = []
        for st in stanzas_raw:
            sl = []
            for ln in st.split("\n"):
                sl.extend(_wrap(ln, font_, MAX_W, _md))
            wrapped_.append(sl)
            for l in sl:
                total += _th(l, font_, _md) + lsp_
            total += esp_
        return cur, lsp_, esp_, font_, total, wrapped_

    scale = 1.0
    cur_sz, lsp, esp, q_font, total_qh, final_stanzas = _measure(scale)

    if total_qh < MIN_FILL:
        while total_qh < MIN_FILL and scale < MAX_SCALE:
            scale += 0.05
            cur_sz, lsp, esp, q_font, total_qh, final_stanzas = _measure(scale)
    else:
        while total_qh > MAX_H and cur_sz > 22:
            scale -= 0.04
            cur_sz, lsp, esp, q_font, total_qh, final_stanzas = _measure(scale)

    overflow = (cur_sz <= 22) and (total_qh > MAX_H)

    # ── Layout constants ──────────────────────────────────────────────────────
    RL, DR, GAP, RH, RG = 52, 3, 22, 1, 26
    LH  = base_h + 18
    QP, QO = 34, 28
    WH  = base_w + 12

    block_h = RH + RG + LH + QP + total_qh + QO + RH + RG + WH
    y0      = (H - block_h) // 2

    acc, txt, wmc = pal["accent"], pal["text"], pal["wm"]
    acc3, txt3 = acc[:3], txt[:3]
    GR, GA = pal["glow_r"], pal["glow_a"]

    # ── Glow layer ────────────────────────────────────────────────────────────
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    gd   = ImageDraw.Draw(glow)

    if GR > 0:
        y = y0 + RH + RG
        _draw_c(gd, label_text, CX, y, label_font, (*acc3, 185), letter_spacing=2)
        y += LH + QP
        for sl in final_stanzas:
            for ln in sl:
                lw = _tw(ln, q_font, gd)
                lh = _th(ln, q_font, gd)
                gd.text((CX - lw // 2, y), ln, font=q_font, fill=(*txt3, 150))
                y += lh + lsp
            y += esp - lsp
        garr          = np.array(glow.filter(ImageFilter.GaussianBlur(radius=GR)))
        garr[:, :, 3] = (garr[:, :, 3] * GA).clip(0, 255).astype(np.uint8)
        glow          = Image.fromarray(garr)

    # ── Crisp text + ornament layer ───────────────────────────────────────────
    txlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    td    = ImageDraw.Draw(txlay)

    y = y0
    _three_dot_rule(td, CX, y + RH, RL, acc, DR, GAP)
    y += RH + RG

    _draw_c(td, label_text, CX, y, label_font, acc, letter_spacing=2)
    y += LH + QP

    lines_rendered = 0
    for sl in final_stanzas:
        for ln in sl:
            lw = _tw(ln, q_font, td)
            lh = _th(ln, q_font, td)
            td.text((CX - lw // 2, y), ln, font=q_font, fill=txt)
            y += lh + lsp
            lines_rendered += 1
        y += esp - lsp
    y_end = y - (esp - lsp) + QO

    _three_dot_rule(td, CX, y_end + RH, RL, acc, DR, GAP)
    y_end += RH + RG

    _draw_c(td, watermark_text, CX, y_end, wm_font, wmc, letter_spacing=3)

    comp = Image.alpha_composite(bg.convert("RGBA"), glow)
    comp = Image.alpha_composite(comp, txlay)
    comp = comp.filter(ImageFilter.GaussianBlur(radius=0.28))
    comp = comp.convert("RGB")

    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    comp.save(output_path, quality=97)

    return {
        "output_path":       output_path,
        "template":          template,
        "overflow_detected": overflow,
        "font_size_used":    cur_sz,
        "lines_rendered":    lines_rendered,
    }

generate_luxury_quote = generate_love_image
generate_royal_noir   = generate_love_image
generate_quote_image  = generate_love_image

def render_post(folder_data, distanced_text, watermark, output_dir, template="soft_dawn", label_text="for you") -> dict:
    """Render all slides for a post. Called by run.py after distancing."""
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    slides   = folder_data.get("slide_paths", [])
    n_slides = max(1, len(slides))
    quote    = (distanced_text.get("distanced_text") or "").strip()
    ty_hint  = (distanced_text.get("typography_hint") or "medium").strip()
    outputs, overflow_any = [], False
    main_font, main_lines = 0, 0
    for i in range(1, n_slides + 1):
        path = output_dir / f"image_slide_{i:02d}.png"
        r    = generate_love_image(
            text=quote, label_text=label_text, watermark_text=watermark,
            output_path=str(path), typography_hint=ty_hint, template=template,
        )
        outputs.append(str(path))
        overflow_any = overflow_any or r["overflow_detected"]
        if i == 1:
            main_font  = r["font_size_used"]
            main_lines = r["lines_rendered"]
    return {
        "slides_rendered":   len(outputs),
        "output_paths":      outputs,
        "overflow_detected": overflow_any,
        "font_size_used":    main_font,
        "lines_rendered":    main_lines,
        "template":          template,
    }

_DEMO_QUOTE = (
    "I don't want to rush anything with you,\n"
    "but I also don't want to lose anything either.\n\n"
    "You matter to me in ways\n"
    "I'm still trying to understand.\n\n"
    "I care about your day, your smile,\n"
    "your silence.\n\n"
    "I want to be the person who reminds you\n"
    "that you're never alone —\n"
    "not even on the days when everything feels heavy.\n\n"
    "I'm here. Really here.\n"
    "And I'm choosing you."
)

def main() -> None:
    ap = argparse.ArgumentParser(
        description = "Love Page — 10 premium template renderer",
        formatter_class = argparse.RawTextHelpFormatter,
    )
    ap.add_argument(
        "--template", "-t",
        choices = list(PALETTES.keys()) + ["all"],
        default = "all",
        help    = (
            "Template to render  (default: all)\n"
            + "\n".join(
                f"  {k:<16} {v['about']}"
                for k, v in PALETTES.items()
            )
        ),
    )
    ap.add_argument("--quote",  "-q", default=None,
                    help="Path to .txt file with the quote text")
    ap.add_argument("--label",  "-l", default="for you",
                    help="Soft label above quote  (default: 'for you')")
    ap.add_argument("--wm",     "-w", default="@yourpage",
                    help="Watermark text  (default: '@yourpage')")
    ap.add_argument("--hint",   "-i",
                    choices=["short", "medium", "long"], default="medium")
    ap.add_argument("--out",    "-o", default="rendered_love_templates",
                    help="Output directory  (default: rendered_love_templates/)")
    args = ap.parse_args()

    quote   = Path(args.quote).read_text(encoding="utf-8") if args.quote else _DEMO_QUOTE
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    keys    = list(PALETTES.keys()) if args.template == "all" else [args.template]

    print(f"\n  Rendering {len(keys)} love-page template(s) → {out_dir}/\n")
    for k in keys:
        path = str(out_dir / f"{k}.png")
        r    = generate_love_image(
            text           = quote,
            label_text     = args.label,
            watermark_text = args.wm,
            output_path    = path,
            typography_hint= args.hint,
            template       = k,
            project_root   = _HERE,
        )
        print(
            f"  ✓  {PALETTES[k]['label']:<20}"
            f"  font={r['font_size_used']}px"
            f"  lines={r['lines_rendered']}"
            f"  overflow={r['overflow_detected']}"
            f"  →  {path}"
        )
    print(f"\n  Done. Open {out_dir}/ to review.\n")

if __name__ == "__main__":
    main()
