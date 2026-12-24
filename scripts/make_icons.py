"""Every Beypilot icon, made from the two masters in packaging/icons/.

    make icons          (or: .venv/bin/python scripts/make_icons.py)

packaging/icons/beypilot-light.png and beypilot-dark.png (1024 px, full-bleed
square art: one glyph on a light and on a dark surface) are the only drawn
icons. This script writes every other icon from them; run it after changing a
master and commit what it writes. Pillow only; the .icns step needs macOS
(iconutil). The same masters always give the same files.

    app/Resources/AppIcon.icns                    the Mac app, on the macOS icon grid
    app/Sources/BeypilotApp/StatusIconArt.swift   the menu-bar icon, light and dark, 1x and 2x
    clients/linux/packaging/beypilot.png          the AppImage icon
    clients/windows/packaging/beypilot.ico        the installer, its Start menu entry, Installed apps
    docs/assets/beypilot-icon-{light,dark}.png    the website header and the README
    docs/favicon.png, docs/favicon-dark.png, docs/apple-touch-icon.png
    docs/og.png                                   the website's social card
"""

from __future__ import annotations

import argparse
import base64
import io
import math
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parent.parent
MASTER_SIZE = 1024
SS = 4  # supersampling for the shape masks

# The glyph spans the middle two thirds of a master. Small sizes crop in so it
# stays readable: the menu bar shows the icon at 16 points.
CROP_SMALL = 0.82

# The website's light background (docs/style.css --bg) and ink.
SITE_BG = (251, 250, 248)
SITE_INK = (22, 23, 27)
SITE_MUTED = (91, 94, 103)
SITE_ACCENT = (236, 84, 38)


def master(name: str) -> Image.Image:
    path = ROOT / "packaging" / "icons" / f"beypilot-{name}.png"
    im = Image.open(path).convert("RGB")
    if im.size != (MASTER_SIZE, MASTER_SIZE):
        raise SystemExit(
            f"error: {path.relative_to(ROOT)} is {im.size[0]}x{im.size[1]}, want {MASTER_SIZE}x{MASTER_SIZE}"
        )
    return im


def squircle(px: int, n: float = 5.0) -> Image.Image:
    """An antialiased superellipse mask, |x|^n + |y|^n <= 1: Apple's icon shape, near enough."""
    big = px * SS
    r = big / 2
    pts = []
    for i in range(720):
        c, s = math.cos(math.tau * i / 720), math.sin(math.tau * i / 720)
        pts.append((r + r * math.copysign(abs(c) ** (2 / n), c), r + r * math.copysign(abs(s) ** (2 / n), s)))
    m = Image.new("L", (big, big), 0)
    ImageDraw.Draw(m).polygon(pts, fill=255)
    return m.resize((px, px), Image.LANCZOS)


def crop(im: Image.Image, frac: float) -> Image.Image:
    """The middle `frac` of a master, as a square."""
    side = round(MASTER_SIZE * frac)
    off = (MASTER_SIZE - side) // 2
    return im.crop((off, off, off + side, off + side))


def tile(im: Image.Image, px: int, frac: float = 1.0) -> Image.Image:
    """The art (or its middle `frac`) in the icon shape, transparent outside it."""
    art = crop(im, frac).resize((px, px), Image.LANCZOS).convert("RGBA")
    art.putalpha(squircle(px))
    return art


def mac_icon(im: Image.Image) -> Image.Image:
    """1024 px on the macOS icon grid: an 824 px shape, centred, with a soft shadow."""
    canvas, body = 1024, 824
    off = (canvas - body) // 2
    shape = tile(im, body)
    shadow = Image.new("RGBA", (canvas, canvas), (0, 0, 0, 0))
    a = Image.new("L", (canvas, canvas), 0)
    a.paste(shape.getchannel("A").point(lambda v: v * 0.30), (off, off + 12))
    shadow.putalpha(a.filter(ImageFilter.GaussianBlur(14)))
    out = Image.new("RGBA", (canvas, canvas), (0, 0, 0, 0))
    out.alpha_composite(shadow)
    out.alpha_composite(shape, (off, off))
    return out


def write_png(im: Image.Image, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    im.save(path, optimize=True)


def png_bytes(im: Image.Image) -> bytes:
    buf = io.BytesIO()
    im.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


def icns(im: Image.Image, out: Path) -> None:
    iconutil = shutil.which("iconutil")
    if not iconutil:
        raise SystemExit("error: iconutil not found: the .icns step runs on macOS")
    big = mac_icon(im)
    with tempfile.TemporaryDirectory() as tmp:
        iconset = Path(tmp) / "AppIcon.iconset"
        iconset.mkdir()
        for pt in (16, 32, 128, 256, 512):
            for scale in (1, 2):
                px = pt * scale
                name = f"icon_{pt}x{pt}{'@2x' if scale == 2 else ''}.png"
                big.resize((px, px), Image.LANCZOS).save(iconset / name, optimize=True)
        subprocess.run([iconutil, "-c", "icns", "-o", str(out), str(iconset)], check=True)


# The menu-bar icon: an 18 point image, the icon shape at 16 points in the
# middle, with a hairline edge so it holds its shape on a menu bar of the same
# tone. StatusIcon (app/Sources/BeypilotApp/main.swift) picks light or dark for
# the menu bar's appearance and adds the activity dot.
STATUS_PT = 18
STATUS_TILE_PT = 16


def status_art(im: Image.Image, scale: int, edge: tuple[int, int, int, int]) -> Image.Image:
    px, tpx = STATUS_PT * scale, STATUS_TILE_PT * scale
    art = tile(im, tpx, CROP_SMALL)
    # The edge: the shape minus the shape one device pixel in, at 4x then down.
    outer = squircle(tpx * SS)
    inner = Image.new("L", outer.size, 0)
    inner.paste(squircle(tpx * SS - 2 * SS), (SS, SS))
    ring = ImageChops.subtract(outer, inner).resize((tpx, tpx), Image.LANCZOS)
    line = Image.new("RGBA", (tpx, tpx), edge[:3] + (0,))
    line.putalpha(ring.point(lambda v: v * edge[3] // 255))
    art.alpha_composite(line)
    out = Image.new("RGBA", (px, px), (0, 0, 0, 0))
    out.alpha_composite(art, ((px - tpx) // 2, (px - tpx) // 2))
    return out


def status_swift(light: Image.Image, dark: Image.Image) -> str:
    def b64(im: Image.Image) -> str:
        return base64.b64encode(png_bytes(im)).decode("ascii")

    def entries(im: Image.Image, edge: tuple[int, int, int, int]) -> str:
        return ",\n".join(f'        "{b64(status_art(im, s, edge))}"' for s in (1, 2))

    return (
        "// Generated by scripts/make_icons.py from packaging/icons/. Do not edit: change a\n"
        "// master and run make icons.\n"
        "\n"
        "/// The menu-bar icon's art: PNG data, 18 points at 1x and 2x, for a light and a\n"
        "/// dark menu bar. StatusIcon draws one and adds the activity dot.\n"
        "enum StatusIconArt {\n"
        "    static let light = [\n"
        f"{entries(light, (0, 0, 0, 40))},\n"
        "    ]\n"
        "    static let dark = [\n"
        f"{entries(dark, (255, 255, 255, 46))},\n"
        "    ]\n"
        "}\n"
    )


def ico(im: Image.Image, out: Path) -> None:
    sizes = [16, 20, 24, 32, 40, 48, 64, 128, 256]
    big = tile(im, 256)
    small = tile(im, 64, CROP_SMALL)
    frames = [(small if s <= 48 else big).resize((s, s), Image.LANCZOS) for s in sizes]
    out.parent.mkdir(parents=True, exist_ok=True)
    frames[-1].save(out, format="ICO", sizes=[(s, s) for s in sizes], append_images=frames[:-1])


def og_card(light: Image.Image, out: Path) -> None:
    """1200x630: the icon, the name and the line the home page leads with."""
    w, h = 1200, 630
    card = Image.new("RGBA", (w, h), SITE_BG + (255,))
    # A warm wash from the lower left, as on the site.
    wash = Image.new("L", (w, h), 0)
    ImageDraw.Draw(wash).ellipse((-420, 260, 520, 980), fill=70)
    wash = wash.filter(ImageFilter.GaussianBlur(120))
    card.paste((255, 214, 190, 255), (0, 0), wash)
    icon = mac_icon(light).resize((200, 200), Image.LANCZOS)
    card.alpha_composite(icon, (76, 72))
    d = ImageDraw.Draw(card)

    def font(px: int) -> ImageFont.FreeTypeFont:
        return ImageFont.load_default(size=px)  # Aileron (public domain), bundled with Pillow

    d.text((288, 128), "Beypilot", font=font(76), fill=SITE_INK, stroke_width=2, stroke_fill=SITE_INK)
    d.text((92, 318), "Talk to your computer.", font=font(68), fill=SITE_INK, stroke_width=1, stroke_fill=SITE_INK)
    d.text((92, 400), "It clicks.", font=font(68), fill=SITE_ACCENT, stroke_width=1, stroke_fill=SITE_ACCENT)
    d.text((92, 506), "Open-source voice and screen agent for Mac, Windows and Linux.", font=font(32), fill=SITE_MUTED)
    write_png(card.convert("RGB"), out)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--no-icns", action="store_true", help="skip AppIcon.icns (off macOS)")
    args = ap.parse_args(argv)
    light, dark = master("light"), master("dark")

    if not args.no_icns:
        icns(light, ROOT / "app/Resources/AppIcon.icns")
    art = ROOT / "app/Sources/BeypilotApp/StatusIconArt.swift"
    art.parent.mkdir(parents=True, exist_ok=True)
    art.write_text(status_swift(light, dark), encoding="utf-8")
    write_png(tile(light, 256), ROOT / "clients/linux/packaging/beypilot.png")
    ico(light, ROOT / "clients/windows/packaging/beypilot.ico")
    for name, im in (("light", light), ("dark", dark)):
        write_png(tile(im, 256), ROOT / f"docs/assets/beypilot-icon-{name}.png")
    write_png(tile(light, 64, CROP_SMALL), ROOT / "docs/favicon.png")
    write_png(tile(dark, 64, CROP_SMALL), ROOT / "docs/favicon-dark.png")
    write_png(light.resize((180, 180), Image.LANCZOS), ROOT / "docs/apple-touch-icon.png")  # iOS masks it
    og_card(light, ROOT / "docs/og.png")
    print("icons written from packaging/icons/")
    return 0


if __name__ == "__main__":
    sys.exit(main())
