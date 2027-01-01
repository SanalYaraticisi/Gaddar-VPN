#!/usr/bin/env python3
"""Gaddar VPN icon/logo generator.

Draws every logo and icon the app ships from branding/logo-master.png:
Electron/Tauri icons and tray, the Linux/Windows/macOS sets, Android
launcher, notification and in-app logos, the Apple asset catalog, the TV
shelf images and the Tauri .icns.  Existing files are overwritten in place
(sizes and formats follow what is already there), so it is safe to run on
every rebrand and after an upstream merge.
"""
import glob
import os
import struct
import sys

from PIL import Image, ImageDraw, ImageOps

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MASTER = os.path.join(ROOT, "branding", "logo-master.png")

# Colour multipliers per logo theme.  Black stays black, highlights pick up
# the theme colour, so every picker entry looks related but distinct.
TINTS = {
    "classic": None,
    "flat": None,
    "night": (0.42, 0.50, 0.95),
    "coral": (1.00, 0.52, 0.42),
    "tr": (1.00, 0.38, 0.34),
    "az": (0.36, 0.72, 1.00),
    "cn": (1.00, 0.36, 0.30),
    "eg": (0.95, 0.72, 0.36),
    "ir": (0.44, 0.85, 0.58),
    "key": (0.95, 0.82, 0.36),
    "kz": (0.42, 0.78, 0.95),
    "line": (0.42, 0.92, 0.62),
    "newyear": (1.00, 0.74, 0.34),
    "paper": (0.92, 0.86, 0.78),
    "pk": (0.38, 0.72, 0.40),
    "ramadan": (0.88, 0.78, 0.46),
    "ru": (0.55, 0.60, 1.00),
    "spring": (0.95, 0.58, 0.78),
    "terminal": (0.34, 0.95, 0.48),
    "valentine": (1.00, 0.46, 0.62),
    "veil": (0.68, 0.46, 1.00),
    "vn": (1.00, 0.60, 0.30),
    "winter": (0.62, 0.82, 1.00),
    "halloween": (1.00, 0.56, 0.20),
}


def _open(path):
    return Image.open(path)


def _size(path, default):
    try:
        with Image.open(path) as im:
            return im.size
    except Exception:
        return (default, default)


def _tint(im, name):
    """RGB image with the theme colour multiplied in."""
    im = im.convert("RGB")
    tint = TINTS.get(name)
    if not tint:
        if name == "flat":
            return ImageOps.grayscale(im).convert("RGB")
        return im
    r, g, b = im.split()
    r = r.point(lambda v: min(255, int(v * tint[0])))
    g = g.point(lambda v: min(255, int(v * tint[1])))
    b = b.point(lambda v: min(255, int(v * tint[2])))
    return Image.merge("RGB", (r, g, b))


def _rounded(im, size, radius=0.22, tint=None):
    """RGBA square icon with rounded corners (transparent outside)."""
    w, h = _size_pair(size)
    rgb = _tint(im, tint) if isinstance(im, Image.Image) else im
    src = rgb.resize((w, h), Image.LANCZOS).convert("RGBA")
    mask = Image.new("L", (w, h), 0)
    d = ImageDraw.Draw(mask)
    r = int(min(w, h) * radius)
    d.rounded_rectangle((0, 0, w - 1, h - 1), radius=r, fill=255)
    src.putalpha(mask)
    return src


def _size_pair(size):
    if isinstance(size, (tuple, list)):
        return int(size[0]), int(size[1])
    return int(size), int(size)


def _cover(im, size, tint=None):
    """Opaque RGB image cropped to cover size (for banners)."""
    w, h = _size_pair(size)
    rgb = _tint(im, tint) if tint else im.convert("RGB")
    sw, sh = rgb.size
    scale = max(w / sw, h / sh)
    nw, nh = max(w, int(sw * scale + 0.5)), max(h, int(sh * scale + 0.5))
    big = rgb.resize((nw, nh), Image.LANCZOS)
    left, top = (nw - w) // 2, (nh - h) // 2
    return big.crop((left, top, left + w, top + h))


def _white_silhouette(im, size):
    """Transparent RGBA with white where the artwork is bright."""
    w, h = _size_pair(size)
    g = ImageOps.grayscale(im.convert("RGB")).resize((w, h), Image.LANCZOS)
    g = ImageOps.autocontrast(g)
    alpha = g.point(lambda v: 0 if v < 28 else min(255, int((v - 28) * 2.1)))
    white = Image.new("RGB", (w, h), (255, 255, 255))
    out = white.convert("RGBA")
    out.putalpha(alpha)
    return out


def _save(im, path, **kw):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    # Atomic write, so a killed run never leaves a half image.
    tmp = path + ".tmp"
    fmt = kw.pop("format", None)
    if path.lower().endswith(".ico") or (fmt and fmt.upper() == "ICO"):
        # Multi-resolution .ico; PIL keeps the sizes we pass.
        im.save(tmp, format="ICO", sizes=kw.pop("sizes", [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]))
    else:
        im.save(tmp, format=fmt, **kw)
    os.replace(tmp, path)


def _ico_from(master, path, tint=None, sizes=None):
    size = 256
    rounded = _rounded(master, size, tint=tint)
    _save(rounded, path, sizes=sizes or [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])


def _icns(master, path):
    """Minimal ICNS container with PNG chunks (works on every macOS)."""
    rounded = _rounded(master, 1024)
    chunks = []
    for kind, size in (("ic11", 32), ("ic12", 64), ("ic07", 128), ("ic08", 256),
                       ("ic13", 256), ("ic09", 512), ("ic14", 512), ("ic10", 1024)):
        im = rounded.resize((size, size), Image.LANCZOS)
        from io import BytesIO
        buf = BytesIO()
        im.save(buf, format="PNG")
        data = buf.getvalue()
        chunks.append(kind.encode("ascii") + struct.pack(">I", len(data) + 8) + data)
    body = b"".join(chunks)
    blob = b"icns" + struct.pack(">I", len(body) + 8) + body
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".tmp", "wb") as f:
        f.write(blob)
    os.replace(path + ".tmp", path)


def _variant_from_path(path, filename):
    base = os.path.basename(filename)
    if base.startswith("logo_"):
        return base[len("logo_"):-len(".png")].removesuffix("_fg")
    for pre, suf in (("Logo-", ""), ("LogoPick-", ""), ("LogoDock-", ""), ("logo-", "")):
        if base.startswith(pre):
            return base[len(pre):-len(suf)]
    # Public / logos / Apple names: <theme>.png, <theme>-dock.png, <theme>.ico
    stem = os.path.splitext(base)[0]
    stem = stem.removesuffix("-dock")
    return stem


def main():
    master = Image.open(MASTER).convert("RGB")
    changed = 0

    # ── Electron / Tauri public icons ────────────────────────────────────
    _save(_rounded(master, 512), os.path.join(ROOT, "public", "icon.png"), format="PNG")
    _ico_from(master, os.path.join(ROOT, "public", "icon.ico"))
    _save(_rounded(master, 256), os.path.join(ROOT, "public", "logo.png"), format="PNG")
    _save(_rounded(master, 400), os.path.join(ROOT, "public", "mark-open.png"), format="PNG")
    closed = ImageOps.grayscale(_tint(master, None)).convert("RGB").point(lambda v: int(v * 0.55))
    _save(_rounded(closed, 400), os.path.join(ROOT, "public", "mark-closed.png"), format="PNG")
    for name in ("tray-on", "tray-off"):
        for suffix, size in (("", 18), ("@2x", 36), ("@3x", 54)):
            p = os.path.join(ROOT, "public", f"{name}{suffix}.png")
            w, h = _size(p, size)
            src = master if name == "tray-on" else ImageOps.grayscale(master).convert("RGB")
            _save(_rounded(src, (w, h), radius=0.28), p, format="PNG")
        p = os.path.join(ROOT, "public", f"{name}.ico")
        _ico_from(master if name == "tray-on" else ImageOps.grayscale(master).convert("RGB"), p,
                  sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64)])
        changed += 1

    # ── Theme logos: public/logos, logos, Android nodpi, Apple sets ──────
    for pat in ("public/logos/*.png", "logos/*.png", "logos/*-dock.png", "logos/*.ico",
                "android/app/src/main/res/drawable-nodpi/logo_*.png",
                "apple/App/Assets.xcassets/Logo-*.appiconset/logo.png",
                "apple/App/Assets.xcassets/LogoPick-*.imageset/logo.png",
                "apple/App/Assets.xcassets/LogoDock-*.imageset/logo.png"):
        for p in sorted(glob.glob(os.path.join(ROOT, pat))):
            stem = os.path.splitext(os.path.basename(p))[0]
            parent = os.path.basename(os.path.dirname(p))
            if parent.startswith("Logo-"):
                name = parent[len("Logo-"):].split(".")[0]
            elif parent.startswith("LogoPick-"):
                name = parent[len("LogoPick-"):].split(".")[0]
            elif parent.startswith("LogoDock-"):
                name = parent[len("LogoDock-"):].split(".")[0]
            else:
                name = stem.rsplit("_", 1)[0] if stem.startswith("logo_") and stem.endswith("_fg") else stem
                if name.startswith("logo_"):
                    name = name[len("logo_"):]
            name = name.removesuffix("-dock")
            w, h = _size(p, 256)
            if p.endswith(".ico"):
                _ico_from(master, p, tint=name if name in TINTS else None)
            elif parent.endswith(".appiconset"):
                # App Store icons are square and opaque.
                _save(_tint(master, name).resize((w, h), Image.LANCZOS), p, format="PNG")
            else:
                _save(_rounded(master, (w, h), tint=name if name in TINTS else None), p, format="PNG")
            changed += 1

    # Android in-app logo (384)
    p = os.path.join(ROOT, "android", "app", "src", "main", "res", "drawable-nodpi", "logo.png")
    w, h = _size(p, 384)
    _save(_rounded(master, (w, h)), p, format="PNG")

    # ── Android launcher, notification and TV images ────────────────────
    for p in sorted(glob.glob(os.path.join(ROOT, "android/app/src/main/res/mipmap-*/ic_launcher_foreground.png"))):
        w, h = _size(p, 432)
        canvas = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        inner = int(min(w, h) * 0.66)
        art = _rounded(master, inner, radius=0.24)
        canvas.alpha_composite(art, ((w - inner) // 2, (h - inner) // 2))
        _save(canvas, p, format="PNG")
        changed += 1
    p = os.path.join(ROOT, "android", "app", "src", "main", "res", "drawable-nodpi", "ic_launcher_mono_logo.png")
    w, h = _size(p, 432)
    _save(_white_silhouette(master, (w, h)), p, format="PNG")
    for p in sorted(glob.glob(os.path.join(ROOT, "android/app/src/main/res/drawable-*dpi/ic_stat_logo.png"))):
        w, h = _size(p, 24)
        _save(_white_silhouette(master, (w, h)), p, format="PNG")
        changed += 1
    for p, closed_flag in ((os.path.join(ROOT, "android/app/src/main/res/drawable-nodpi/mark_open.png"), False),
                           (os.path.join(ROOT, "android/app/src/main/res/drawable-nodpi/mark_closed.png"), True)):
        w, h = _size(p, 400)
        src = ImageOps.grayscale(master).convert("RGB").point(lambda v: int(v * 0.55)) if closed_flag else master
        _save(_rounded(src, (w, h)), p, format="PNG")
    p = os.path.join(ROOT, "android/app/src/main/res/drawable-xhdpi/tv_banner.png")
    if os.path.exists(p):
        w, h = _size(p, (320, 180))
        _save(_cover(master, (w, h), tint=None), p, format="PNG")

    # ── Apple images ─────────────────────────────────────────────────────
    base = os.path.join(ROOT, "apple", "App", "Assets.xcassets")
    for p in (os.path.join(base, "Mark.imageset", "mark.png"),
              os.path.join(base, "MarkClosed.imageset", "mark-closed.png")):
        if not os.path.exists(p):
            continue
        w, h = _size(p, 600)
        src = ImageOps.grayscale(master).convert("RGB").point(lambda v: int(v * 0.55)) if "Closed" in p else master
        _save(_rounded(src, (w, h)), p, format="PNG")
        changed += 1
    p = os.path.join(ROOT, "apple", "App", "AppIcon.icon", "Assets", "shield.png")
    if os.path.isdir(os.path.dirname(p)):
        _save(_rounded(master, 1024, radius=0.22), p, format="PNG")
        changed += 1
    brand = os.path.join(base, "App Icon & Top Shelf Image.brandassets")
    for p in sorted(glob.glob(os.path.join(brand, "**", "*.png"), recursive=True)):
        w, h = _size(p, 1024)
        if "Front" in p or "front@" in os.path.basename(p):
            _save(_rounded(master, (w, h), radius=0.22), p, format="PNG")
        elif "back@" in os.path.basename(p):
            if h > w * 2:  # subtle backdrop: dark with the logo faintly in the middle
                bg = Image.new("RGB", (w, h), (12, 7, 9))
                _save(bg, p, format="PNG")
            else:
                _save(_rounded(master, (w, h), radius=0.22), p, format="PNG")
        else:
            _save(_cover(master, (w, h)), p, format="PNG")
        changed += 1

    # ── Tauri macOS icon ─────────────────────────────────────────────────
    _icns(master, os.path.join(ROOT, "tauri", "icons", "icon.icns"))
    changed += 1

    # ── Android launcher background colour matches the artwork ───────────
    colors = os.path.join(ROOT, "android", "app", "src", "main", "res", "values", "colors.xml")
    if os.path.exists(colors):
        s = open(colors, encoding="utf-8").read()
        n = s.replace('<color name="launcher_bg">#FF0B0F17</color>',
                      '<color name="launcher_bg">#FF0B0709</color>')
        if n != s:
            open(colors, "w", encoding="utf-8").write(n)
            changed += 1

    print(f"[assets] Gaddar VPN logos written ({changed} files)")


if __name__ == "__main__":
    main()
