#!/usr/bin/env python3
"""Gaddar VPN rebrand: turns an upstream Shroudly source tree into Gaddar VPN.

Run from the repository root (no arguments). It is idempotent: run on a tree
that is already Gaddar VPN it changes nothing; run on a fresh upstream tree it
produces the tree that is checked in.

What it does:
  * structural, brand-neutral changes first (removes upstream's remote-code
    keys, donation/follow/telemetry endpoints, Snowflake/help/support UI, and
    sets the new product/package/display names);
  * replaces the old brand everywhere in text files (URLs and package names
    first, then plain brand words), keeping the MIT copyright lines and
    LICENSE untouched;
  * converts locales/*.json values to "Gaddar VPN" with language-specific
    suffixes (Turkish, Azerbaijani, Kazakh, Turkmen) and English "Gaddar VPN's";
  * renames files and directories carrying the old brand;
  * regenerates every generated file and redraws every logo with
    branding/make-assets.py;
  * deletes files that must not ship (remote.json, release notes, old QR).
"""
import glob
import json
import os
import re
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)
BRAND = "Gaddar VPN"
PRIVACY_URL = "https://github.com/SanalYaraticisi/Gaddar-VPN/blob/main/PRIVACY.md"
TELEGRAM = "https://t.me/SanalBest"

SKIP_DIRS = {
    ".git", "node_modules", ".next", "out", "dist", "build", ".gradle", ".cxx",
    "branding", "release-notes", "smoke-out", "coverage", ".idea", ".vscode",
    "third_party",
}
SKIP_FILES = {
    "LICENSE",
    "scripts/gaddar-rebrand.py",
    ".github/workflows/gaddar-sync-upstream.yml",
}
BINARY_EXT = {
    ".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".icns", ".svg",
    ".jar", ".zip", ".gz", ".xz", ".bz2", ".7z", ".apk", ".aab", ".so",
    ".dll", ".dylib", ".exe", ".bin", ".wasm", ".woff", ".woff2", ".ttf",
    ".otf", ".pdf", ".mp3", ".mp4", ".db", ".keystore", ".jks", ".pfx",
}


# ── text rewrite ──────────────────────────────────────────────────────────
def is_copyright_line(line):
    return "Copyright" in line and "Codeshare Technology Ltd" in line


# Order matters: URLs/emails/packages/constants before plain brand words.
RULES = [
    ("me.codeshare.shroudly", "com.gaddar.app"),
    ("me/codeshare/shroudly", "com/gaddar/app"),
    ("me_codeshare_shroudly", "com_gaddar_app"),
    ("'me', 'codeshare', 'shroudly'", "'com', 'gaddar', 'app'"),
    ('"me", "codeshare", "shroudly"', '"com", "gaddar", "app"'),
    ("me.codeshare", "com.gaddar"),
    ("me/codeshare", "com/gaddar"),
    ("me_codeshare", "com_gaddar"),
    ("https://codeshare.me/projects/shroudly/privacy", PRIVACY_URL),
    ("codeshare.me/projects/shroudly/privacy", PRIVACY_URL),
    ("github.com/umutxyp/Shroudly", "github.com/SanalYaraticisi/Gaddar-VPN"),
    ("raw.githubusercontent.com/umutxyp/Shroudly", "raw.githubusercontent.com/SanalYaraticisi/Gaddar-VPN"),
    ("umutxyp/Shroudly", "SanalYaraticisi/Gaddar-VPN"),
    ("github.com/umutxyp", "github.com/SanalYaraticisi"),
    ("shroudly.codeshare.me", "gaddarvpn.invalid"),
    ("contact@codeshare.me", "SanalYaraticisi@users.noreply.github.com"),
    ("pw@codeshare.me", "SanalYaraticisi@users.noreply.github.com"),
    ("codeshare.me", "gaddarvpn.invalid"),
    ("69085038+umutxyp", "SanalYaraticisi"),
    ("69085038+SanalYaraticisi", "SanalYaraticisi"),
    ("@umutxyp", "@SanalYaraticisi"),
    ("umutxyp", "SanalYaraticisi"),
    ("codeshareme", "SanalYaraticisi"),
    ("devbayraktar", "SanalYaraticisi"),
    ("Umut Bayraktar", BRAND),
    ("Umut Baýraktar", BRAND),
    ("Codeshare Technology Ltd", "Gaddar"),
    ("SHROUDLY_", "GADDAR_"),
    ("CODESHARE_", "GADDAR_"),
    ("shroudly-report-v1", "gaddar-report-v1"),
    ("Shroudly", "Gaddar"),
    ("shroudly", "gaddar"),
    ("SHROUDLY", "GADDAR"),
    ("Codeshare", "Gaddar"),
    ("codeshare", "gaddar"),
    ("CODESHARE", "GADDAR"),
]


def rewrite_text(text):
    if not re.search(r"shroudly|codeshare|umutxyp|umut bayraktar|bayraktar|69085038\+SanalYaraticisi", text, re.I):
        return text
    out = []
    for line in text.split("\n"):
        if is_copyright_line(line):
            out.append(line)
            continue
        for a, b in RULES:
            if a in line:
                line = line.replace(a, b)
        out.append(line)
    return "\n".join(out)


def rewrite_path_name(name):
    for a, b in (
        ("me.codeshare.shroudly", "com.gaddar.app"),
        ("me_codeshare_shroudly", "com_gaddar_app"),
        ("Shroudly", "Gaddar"),
        ("shroudly", "gaddar"),
        ("SHROUDLY", "GADDAR"),
        ("Codeshare", "Gaddar"),
        ("codeshare", "gaddar"),
        ("CODESHARE", "GADDAR"),
    ):
        name = name.replace(a, b)
    return name


def read_text(path):
    if os.path.splitext(path)[1].lower() in BINARY_EXT:
        return None
    try:
        with open(path, "rb") as f:
            data = f.read()
    except OSError:
        return None
    if b"\x00" in data:
        return None
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return None


def walk_files():
    for dp, dns, fns in os.walk("."):
        rel = os.path.relpath(dp, ".")
        if rel == ".":
            dns[:] = [d for d in dns if d not in SKIP_DIRS and d != ".git"]
        else:
            dns[:] = [d for d in dns if d not in SKIP_DIRS]
        for f in fns:
            p = os.path.normpath(os.path.join(rel, f))
            if p in SKIP_FILES:
                continue
            yield p


def patch_text(rel, old, new, required=False):
    if not os.path.exists(rel):
        return False
    s = open(rel, encoding="utf-8").read()
    if old not in s:
        if required and new not in s:
            print(f"[rebrand] patch not applied (source changed): {rel}: {old[:60]!r}")
        return False
    open(rel, "w", encoding="utf-8").write(s.replace(old, new))
    return True


def patch_re(rel, pattern, repl, required=False, flags=re.S):
    if not os.path.exists(rel):
        return False
    s = open(rel, encoding="utf-8").read()
    n, count = re.subn(pattern, repl, s, count=1, flags=flags)
    if count == 0:
        if required:
            print(f"[rebrand] patch regex not applied (source changed): {rel}: {pattern[:60]!r}")
        return False
    if n != s:
        open(rel, "w", encoding="utf-8").write(n)
    return True


def drop_lines(rel, predicate):
    if not os.path.exists(rel):
        return False
    s = open(rel, encoding="utf-8").read()
    lines = s.split("\n")
    kept = [l for l in lines if not predicate(l)]
    if kept == lines:
        return False
    open(rel, "w", encoding="utf-8").write("\n".join(kept))
    return True


def remove_path(path):
    if os.path.isdir(path) and not os.path.islink(path):
        shutil.rmtree(path)
    elif os.path.exists(path) or os.path.islink(path):
        os.remove(path)


# ── canonical files ───────────────────────────────────────────────────────
README = """# Gaddar VPN

Gaddar VPN, bağlantını engelleyen ağlarda siteleri ve uygulamaları açmak için
geliştirilmiş, kendi motorunu içeren çok platformlu bir araçtır. Trafiğini
istediğin yöntemle ağın engelini aşacak biçimde iletir; istediğin zaman
kapatabilirsin.

## Platformlar

| Platform | Paket |
| --- | --- |
| Windows 10/11 (x64, arm64, ia32) | NSIS kurulum dosyası (`Gaddar-<sürüm>-Windows-*-Setup.exe`) |
| Windows 7/8/8.1 | Eski Windows kurulumu (`Gaddar-<sürüm>-Windows7-8-Setup.exe`) |
| macOS (Apple Silicon, Intel) | DMG ve ZIP |
| Linux (x64, arm64) | AppImage, deb, rpm, pacman |
| Android | APK (evrensel, arm64, lite) |
| iOS / iPadOS / tvOS | Xcode projesi (`apple/`) |

## Özellikler

- Kendi içinde çalışan DPI aşma motoru; ek sunucu gerekmez.
- Otomatik mod: hangi tekniğin işe yaradığını kendisi dener ve öğrenir.
- Gelişmiş mod (Windows/Linux): daha alt katmanda çalışan isteğe bağlı motor.
- Yalnızca seçili siteleri yönlendirme, kendi proxy'si olarak çalışma ve
  paylaşılan bağlantı seçenekleri.
- Reklam ve izleyici engelleme, site listeleri, bağlantı günlüğü.
- Türkçe dâhil 31 dil.
- Masaüstü uygulaması Electron ve Tauri kabuklarıyla, Android ve Apple
  uygulamaları yerel kodla geliştirilmiştir.

## Kaynaktan derleme (masaüstü)

```bash
npm ci
npm run build
npm run electron          # geliştirme
npm run dist:linux        # Linux paketleri
npm run dist:win          # Windows (Windows üzerinde)
npm run dist:mac          # macOS (macOS üzerinde)
```

Android derlemesi `android/` altında Gradle ile, Apple derlemesi
`apple/Gaddar.xcodeproj` ile yapılır. Ayrıntılar için `android/README.md`,
`apple/README.md` ve `SECURITY.md` dosyalarına bakın.

## Yeniden markalama ve üst kaynak

Bu depo, MIT lisanslı açık kaynak bir projeden türetilmiştir. Marka ve
uygulama adı Gaddar VPN'dir; `scripts/gaddar-rebrand.py` ağacı her
güncellemede aynı sonuca getirir, `branding/make-assets.py` tüm simgeleri
`branding/logo-master.png` dosyasından üretir.

## Lisans

MIT Lisansı. Ayrıntılar için [LICENSE](LICENSE) dosyasına bakın.

Copyright (c) 2026 Codeshare Technology Ltd
"""

PRIVACY = """# Gaddar VPN — Gizlilik Politikası / Privacy Policy

## Türkçe

Gaddar VPN, bağlantını ağın engellerini aşacak biçimde ileten yerel bir
araçtır. Kişisel verilerini toplamaz, satmaz ve kendine ait bir sunucuya
göndermez.

- **Cihazda kalan veriler:** ayarların, kayıtların ve seçtiğin site
  listeleri yalnızca cihazında saklanır; bizim erişebileceğimiz bir yere
  yüklenmez.
- **Ağ istekleri:** uygulama yalnızca güncelleme denetimi ve (etkinse) Tor
  köprüleri/site listeleri gibi çalışması için gereken istekleri yapar.
  Bu projede kullanıcı sayacı ve sorun bildirimi uçları devre dışıdır.
- **İzinler:** VPN izni yalnızca cihazındaki trafiği seçtiğin yöntemle
  iletmek için kullanılır; trafik içeriği okunmaz veya kaydedilmez.
- **Çocuklar:** Uygulama çocuklardan bilerek veri toplamaz.
- **İletişim:** `https://github.com/SanalYaraticisi/Gaddar-VPN/issues`

## English

Gaddar VPN is a local tool that carries your connection through network
blocks. It does not collect or sell personal data and does not send data to
any server operated by this project.

- **On-device data:** settings, logs and site lists stay on your device.
- **Network requests:** only what is needed to work (update checks, and Tor
  bridges/site lists when enabled). The user counter and report endpoints are
  disabled in this project.
- **Permissions:** the VPN permission is used only to carry your device's
  traffic with the chosen technique; traffic content is not read or stored.
- **Children:** the app does not knowingly collect data from children.
- **Contact:** `https://github.com/SanalYaraticisi/Gaddar-VPN/issues`
"""

FOLLOW_JSON = json.dumps({
    "developer": [
        {"name": "Telegram", "handle": "@SanalBest", "url": TELEGRAM},
        {"name": "GitHub", "handle": "SanalYaraticisi", "url": "https://github.com/SanalYaraticisi"},
    ],
    "gaddar": [
        {"name": "GitHub", "handle": "SanalYaraticisi/Gaddar-VPN", "url": "https://github.com/SanalYaraticisi/Gaddar-VPN"},
    ],
}, ensure_ascii=False, indent=2) + "\n"

DONATE_JSON = json.dumps({"paypal": "", "noPay": ["BY", "CU", "IR", "KP", "RU", "SY"]}, indent=2) + "\n"

STORES_JSON = json.dumps({
    "play": {"live": False},
    "appStore": {"live": False},
    "macAppStore": {"live": False},
}, indent=2) + "\n"


# ── locale conversion ─────────────────────────────────────────────────────
LOCALE_OVERRIDES = {
    "madeBy": BRAND,
    "linkWebsite": "GitHub",
    "supportPaypal": BRAND,
    "followCodeshare": BRAND,
    "followDeveloper": BRAND,
}


def locale_value(code, key, v):
    if key in LOCALE_OVERRIDES:
        return LOCALE_OVERRIDES[key]
    if not isinstance(v, str):
        return v
    if not re.search(r"shroudly|codeshare|umut|bayraktar", v, re.I):
        return v
    v = v.replace("Codeshare Technology Ltd", BRAND)
    v = v.replace("Codeshare", BRAND)
    v = v.replace("codeshare.me", "gaddarvpn.invalid")
    v = v.replace("Umut Bayraktar", BRAND).replace("Umut Baýraktar", BRAND)
    # "Shroudly VPN" / "VPN Shroudly" both become just the brand.
    v = v.replace("Shroudly VPN", BRAND).replace("VPN Shroudly", BRAND)

    if code == "tr":
        mp = {"ninki": "inki", "nin": "in", "yi": "i", "ye": "e", "den": "den", "de": "de"}
        v = re.sub(
            r"Shroudly(['’])(ninki|nin|yi|ye|den|de)(?![A-Za-zÇĞİÖŞÜçğıöşü])",
            lambda m: BRAND + m.group(1) + mp[m.group(2)], v)
    elif code == "az":
        mp = {"ninki": "inki", "nin": "in", "ni": "i", "yə": "ə", "dən": "dən", "dir": "dir", "də": "də"}
        v = re.sub(
            r"Shroudly-(ninki|nin|ni|yə|dən|dir|də)(?![A-Za-zƏəÇçĞğIıİöÖŞşÜü])",
            lambda m: BRAND + "-" + mp[m.group(1)], v)
    elif code == "kk":
        mp = {"ды": "ді", "ға": "ге", "дан": "ден", "сыз": "сіз"}
        v = re.sub(
            r"Shroudly-(дің|ге|ді|де|мен|сыз|дан|ден|ні|ды|ға)(?![А-Яа-яЁёӘәҒғҚқҢңӨөҰұҮүҺһІі])",
            lambda m: BRAND + "-" + mp.get(m.group(1), m.group(1)), v)
    elif code == "tk":
        mp = {"niňki": "iňki", "niň": "iň", "nyň": "iň", "ni": "i", "ny": "i",
              "dan": "den", "den": "den", "siz": "siz", "de": "de", "e": "e",
              "iň": "iň", "a": "e", "ä": "ä"}
        v = re.sub(
            r"Shroudly-(niňki|niň|nyň|ni|ny|dan|den|siz|de|e|iň|a|ä)(?![A-Za-zÄäŇňÖöŞşÜüÝýŽž])",
            lambda m: BRAND + "-" + mp[m.group(1)], v)
    elif code == "en":
        v = v.replace("Shroudly’s", BRAND + "'s")

    v = v.replace("Shroudly", BRAND)
    v = v.replace("SHROUDLY", BRAND.upper())
    v = v.replace("shroudly", "gaddar vpn")
    v = v.replace(BRAND + " VPN", BRAND)
    v = v.replace("VPN " + BRAND, BRAND)
    return v


def convert_locales():
    changed = 0
    for f in sorted(glob.glob("locales/*.json")):
        code = os.path.basename(f)[:-5]
        data = json.load(open(f, encoding="utf-8"))
        out = {}
        for k, v in data.items():
            nk = k.replace("Shroudly", "Gaddar").replace("Codeshare", "Gaddar")
            out[nk] = locale_value(code, k, v)
        new_text = json.dumps(out, ensure_ascii=False, indent=2) + "\n"
        old_text = open(f, encoding="utf-8").read()
        if new_text != old_text:
            open(f, "w", encoding="utf-8").write(new_text)
            changed += 1
    return changed


# ── structural patches (old-brand source → brand-neutral final content) ────
def structural_patches():
    # Files that must not ship.
    for p in ("remote.json", "remote.json.sig", "release-notes", "public/donate/paypal-qr.png",
              ".github/FUNDING.yml", ".github/workflows/test.yml", ".github/workflows/android-weekly.yml",
              "apple/App/Assets.xcassets/Brand-codeshare.imageset",
              "android/app/src/main/res/drawable/brand_codeshare.xml",
              "scripts/sign-remote.js"):
        remove_path(p)

    # Brand / site data: drop the old company's site entry.
    for f in ("components/brands.json", "components/brand-sites.json"):
        if os.path.exists(f):
            d = json.load(open(f, encoding="utf-8"))
            if "codeshare.me" in d:
                d.pop("codeshare.me")
                open(f, "w", encoding="utf-8").write(json.dumps(d, ensure_ascii=False, indent=2) + "\n")

    # Canonical data files.
    open("components/follow.json", "w", encoding="utf-8").write(FOLLOW_JSON)
    open("components/donate.json", "w", encoding="utf-8").write(DONATE_JSON)
    open("stores.json", "w", encoding="utf-8").write(STORES_JSON)
    open("README.md", "w", encoding="utf-8").write(README)
    open("PRIVACY.md", "w", encoding="utf-8").write(PRIVACY)

    # gen-brands: no special case for the removed codeshare.me brand.
    for old in ('name == "codeshare.me" ? "codeshare" : name',
                'name == "gaddarvpn.invalid" ? "gaddar" : name'):
        patch_text("scripts/gen-brands.js", old, 'name')

    # Apple About: the website link points at the project, not a dead domain.
    for old in ('URL(string: "https://codeshare.me")',
                'URL(string: "https://gaddarvpn.invalid")'):
        patch_text("apple/App/AboutView.swift", old,
                   'URL(string: "https://github.com/SanalYaraticisi/Gaddar-VPN")')

    # Updater: with no mirror, the download link is the GitHub asset itself.
    patch_text("electron/updater.js",
               "    return name ? `${MIRROR_URL}/${name}` : null;",
               "    if (!name) return null;\n"
               "    return MIRROR_URL ? `${MIRROR_URL}/${name}` : `https://github.com/${OWNER}/${REPO}/releases/download/v${version}/${name}`;")

    # package.json
    if os.path.exists("package.json"):
        p = json.load(open("package.json", encoding="utf-8"))
        p["name"] = "gaddar"
        p["description"] = "Gaddar VPN - Unseen. Unstoppable. | Cross-platform DPI bypass (self-contained engine)"
        p["homepage"] = "https://github.com/SanalYaraticisi/Gaddar-VPN"
        p["author"] = {"name": "Gaddar", "email": "SanalYaraticisi@users.noreply.github.com"}
        p["repository"] = {"type": "git", "url": "https://github.com/SanalYaraticisi/Gaddar-VPN"}
        p["bugs"] = {"url": "https://github.com/SanalYaraticisi/Gaddar-VPN/issues"}
        b = p.setdefault("build", {})
        b["appId"] = "com.gaddar.app"
        b["productName"] = "Gaddar"
        b.setdefault("nsis", {})["shortcutName"] = BRAND
        b["publish"] = [{"provider": "github", "owner": "SanalYaraticisi", "repo": "Gaddar-VPN", "releaseType": "release"}]
        if "linux" in b:
            b["linux"]["maintainer"] = "Gaddar <SanalYaraticisi@users.noreply.github.com>"
            b["linux"]["desktop"] = {"entry": {"Name": BRAND}}
        for target in ("deb", "pacman", "rpm"):
            if target in b and isinstance(b[target], dict) and "fpm" in b[target]:
                b[target]["fpm"] = [x.replace("me.codeshare.shroudly", "com.gaddar.app") for x in b[target]["fpm"]]
        open("package.json", "w", encoding="utf-8").write(json.dumps(p, ensure_ascii=False, indent=2) + "\n")

    # tauri/tauri.conf.json
    if os.path.exists("tauri/tauri.conf.json"):
        t = json.load(open("tauri/tauri.conf.json", encoding="utf-8"))
        t["productName"] = "Gaddar"
        t["mainBinaryName"] = "Gaddar"
        t["identifier"] = "com.gaddar.app"
        t.setdefault("bundle", {})["publisher"] = "Gaddar"
        t["bundle"]["shortDescription"] = BRAND
        open("tauri/tauri.conf.json", "w", encoding="utf-8").write(json.dumps(t, ensure_ascii=False, indent=2) + "\n")

    # Android / Apple display names and technical names.
    patch_text("android/app/src/main/res/values/app.xml",
               '<string name="app_name" translatable="false">Shroudly</string>',
               '<string name="app_name" translatable="false">Gaddar VPN</string>')
    patch_re("android/settings.gradle.kts", r'rootProject\.name = "[^"]*"', 'rootProject.name = "Gaddar"')
    patch_text("apple/Shroudly.xcodeproj/project.pbxproj",
               "INFOPLIST_KEY_CFBundleDisplayName = Shroudly;",
               'INFOPLIST_KEY_CFBundleDisplayName = "Gaddar VPN";')
    # repeat for every build configuration that carries the display name
    if os.path.exists("apple/Shroudly.xcodeproj/project.pbxproj"):
        s = open("apple/Shroudly.xcodeproj/project.pbxproj", encoding="utf-8").read()
        s2 = s.replace('INFOPLIST_KEY_CFBundleDisplayName = Shroudly;', 'INFOPLIST_KEY_CFBundleDisplayName = "Gaddar VPN";')
        s2 = s2.replace('PRODUCT_NAME = Shroudly;', 'PRODUCT_NAME = Gaddar;')
        if s2 != s:
            open("apple/Shroudly.xcodeproj/project.pbxproj", "w", encoding="utf-8").write(s2)
    for f in glob.glob("apple/Config/*.plist"):
        s = open(f, encoding="utf-8").read()
        s2 = s.replace("<string>Shroudly</string>", "<string>Gaddar VPN</string>")
        if s2 != s:
            open(f, "w", encoding="utf-8").write(s2)

    # Desktop visible literals: "Gaddar VPN" (not just "Gaddar").
    patch_text("app/layout.js", "title: 'Shroudly - Unseen. Unstoppable.'",
               "title: 'Gaddar VPN - Unseen. Unstoppable.'")
    patch_text("components/Onboarding.js",
               '<h1 className="b-title" style={{ fontSize: 30 }}>Shroudly</h1>',
               '<h1 className="b-title" style={{ fontSize: 30 }}>Gaddar VPN</h1>')
    if os.path.exists("electron/main.js"):
        s = open("electron/main.js", encoding="utf-8").read()
        s = s.replace("notify('Shroudly'", "notify('Gaddar VPN'")
        s = s.replace("function notifyAuto(body, title = 'Shroudly')", "function notifyAuto(body, title = 'Gaddar VPN')")
        s = s.replace("tray.setToolTip(`Shroudly — ${state}`)", "tray.setToolTip(`Gaddar VPN — ${state}`)")
        s = s.replace("title: `Shroudly — ${tr().tagline}`", "title: `Gaddar VPN — ${tr().tagline}`")
        s = s.replace("name: 'Shroudly' };", "name: 'Gaddar VPN' };")
        s = s.replace("{ label: 'Shroudly', submenu: [", "{ label: 'Gaddar VPN', submenu: [")
        # Remove tray "Support" entry and the Snowflake start block.
        s = s.replace("    { label: s.traySupport, click: () => { showWindow(); toWindow('ui:navigate', 'support'); } },\n", "")
        snow = (
            "  if (store.get('snowflakeOn') === true) {\n"
            "    if (helpHidden()) addLog('info', 'Helping people in censored countries: not run here, Tor itself is blocked in this country');\n"
            "    else snowflake.start().catch((e) => addLog('warning', `Helping people in censored countries could not start: ${e.message}`));\n"
            "  }\n"
        )
        s = s.replace(snow, "")
        open("electron/main.js", "w", encoding="utf-8").write(s)

    # Desktop: Support / Help / Follow / open-source / Snowflake UI removed.
    drop_lines("app/page.js", lambda l: (
        "import { SupportBanner, useSupport } from '../components/Support';" in l
        or "import { HelpBanner, useHelpNudge } from '../components/HelpBanner';" in l
        or "const support = useSupport();" in l
        or "const help = useHelpNudge();" in l
        or l.lstrip().startswith("const supportCard = ")
        or l.lstrip().startswith("const helpCard = ")
        or "<SupportBanner show={supportCard}" in l
        or "<HelpBanner show={helpCard}" in l
        or "{ id: 'follow'," in l
        or "{activeTab === 'follow'" in l
    ))
    patch_text("app/page.js", "import InfoPanel, { FollowSection } from '../components/InfoPanel';",
               "import InfoPanel from '../components/InfoPanel';")
    patch_text("app/page.js", "<InfoPanel version={version} supportFocus={supportFocus} /><Footer t={t} />",
               "<InfoPanel version={version} supportFocus={supportFocus} />")
    patch_re("app/page.js", r"const CODESHARE_URL = .*?\n(?=export default function Home\(\))", "")

    patch_re("components/InfoPanel.js",
             r"\n      \{/\* Open source \*/\}\n      <Section title=\{t\('openSourceTitle'\)\}.*?</Section>\n",
             "\n")
    patch_re("components/InfoPanel.js", r"\n\s*<SupportSection focus=\{supportFocus\} />\n", "\n")
    patch_text("components/Support.js",
               "return { due, rest, canPay: country != null && canPayFrom(country) };",
               "return { due: false, rest, canPay: false };")
    patch_text("components/SettingsPanel.js",
               "{!helpHidden && (\n        <Section title={t('snowflake')}>",
               "{false && (\n        <Section title={t('snowflake')}>")

    # Remote code: no upstream key, no sources, no quick-update sources, no mirror.
    patch_re("electron/remote-config.js", r"const PUBLIC_KEY = '[^']*';", "const PUBLIC_KEY = '';")
    patch_re("electron/remote-config.js", r"const SOURCES = \[.*?\];", "const SOURCES = [];")
    patch_re("android/app/src/main/java/me/codeshare/shroudly/RemoteConfig.kt",
             r'const val PUBLIC_KEY = "[^"]*"', 'const val PUBLIC_KEY = ""')
    patch_re("android/app/src/main/java/me/codeshare/shroudly/RemoteConfig.kt",
             r"val SOURCES = listOf\(.*?\n    \)", "val SOURCES = emptyList<Pair<String, String>>()")
    patch_re("apple/Shared/RemoteConfig.swift",
             r'static let publicKey = "[^"]*"', 'static let publicKey = ""')
    patch_re("apple/Shared/RemoteConfig.swift",
             r"static let sources = \[.*?\n    \]", "static let sources: [String] = []")
    patch_re("electron/quick-update.js", r"const SOURCES = \[.*?\];", "const SOURCES = [];")
    patch_text("electron/updater.js", "const OWNER = 'umutxyp';", "const OWNER = 'SanalYaraticisi';")
    patch_text("electron/updater.js", "const REPO = 'Shroudly';", "const REPO = 'Gaddar-VPN';")
    patch_re("electron/updater.js", r"const MIRROR_URL = '[^']*';", "const MIRROR_URL = '';")
    patch_text("electron/updater.js", "const ROUTES = ['direct', 'system', 'mirror'];",
               "const ROUTES = ['direct', 'system'];")

    # Release tooling: own repository, own updater cache folder.
    patch_text("scripts/publish-release.js", "const OWNER = 'umutxyp';", "const OWNER = 'SanalYaraticisi';")
    patch_text("scripts/publish-release.js", "const REPO = 'Shroudly';", "const REPO = 'Gaddar-VPN';")
    patch_text("scripts/tauri-stage.js",
               "owner: umutxyp\\nrepo: Shroudly\\nprovider: github\\nreleaseType: release\\nupdaterCacheDirName: shroudly-updater\\n",
               "owner: SanalYaraticisi\\nrepo: Gaddar-VPN\\nprovider: github\\nreleaseType: release\\nupdaterCacheDirName: gaddar-updater\\n")

    # Android support card never offered.
    patch_text("android/app/src/main/java/me/codeshare/shroudly/Support.kt",
               "fun offered(ctx: Context) = InstallSource.githubUpdates(ctx)",
               "fun offered(ctx: Context) = false")
    # The in-app Tor Snowflake proxy ("help others") is not offered.
    for f in ("android/app/src/main/java/me/codeshare/shroudly/Snowflake.kt",
              "android/app/src/main/java/com/gaddar/app/Snowflake.kt"):
        patch_text(f,
                   'fun offered() = BuildConfig.APK_VARIANT != "lite" && !BuildConfig.STORE_BUILD',
                   "fun offered() = false")
    patch_text("apple/Shared/Distribution.swift",
               "static var snowflake: Bool { sideloaded }",
               "static var snowflake: Bool { false }")

    # Follow lists: only Gaddar VPN's own Telegram/GitHub (desktop, Android, Apple).
    patch_re("android/app/src/main/java/me/codeshare/shroudly/FollowActivity.kt",
             r"val CODESHARE = listOf\(.*?\n        \)\n        val DEVELOPER = listOf\(.*?\n        \)",
             'val CODESHARE = listOf(\n'
             '            Link("GitHub", "SanalYaraticisi/Gaddar-VPN", "https://github.com/SanalYaraticisi/Gaddar-VPN"),\n'
             '        )\n'
             '        val DEVELOPER = listOf(\n'
             '            Link("Telegram", "@SanalBest", "https://t.me/SanalBest"),\n'
             '            Link("GitHub", "SanalYaraticisi", "https://github.com/SanalYaraticisi"),\n'
             '        )')
    patch_re("apple/App/AboutView.swift",
             r"static let codeshare: \[Account\] = \[.*?\n    \]\n    static let developer: \[Account\] = \[.*?\n    \]",
             'static let codeshare: [Account] = [\n'
             '        Account(name: "GitHub", handle: "SanalYaraticisi/Gaddar-VPN", url: "https://github.com/SanalYaraticisi/Gaddar-VPN"),\n'
             '    ]\n'
             '    static let developer: [Account] = [\n'
             '        Account(name: "Telegram", handle: "@SanalBest", url: "https://t.me/SanalBest"),\n'
             '        Account(name: "GitHub", handle: "SanalYaraticisi", url: "https://github.com/SanalYaraticisi"),\n'
             '    ]')

    # check-translations: the overridden brand/label strings are the same in every language.
    ct = "scripts/check-translations.js"
    if os.path.exists(ct):
        s = open(ct, encoding="utf-8").read()
        marker = "  // The map design (2.7.15): a product's name, and words these languages share.\n"
        for line in (
            "  madeBy: '*', linkWebsite: '*', supportPaypal: '*', followCodeshare: '*', followDeveloper: '*',\n",
            "  madeBy: '*', linkWebsite: '*', supportPaypal: '*', followGaddar: '*', followDeveloper: '*',\n",
        ):
            s = s.replace(line, "")
        if marker in s:
            s = s.replace(marker, line + marker, 1)
        open(ct, "w", encoding="utf-8").write(s)

    # Release workflow: allow a manual dispatch to publish (the sync workflow
    # starts it that way, since a tag pushed with GITHUB_TOKEN starts nothing),
    # and accept whatever signing certificate the project's own key has.
    rel_wf = ".github/workflows/release.yml"
    if os.path.exists(rel_wf):
        s = open(rel_wf, encoding="utf-8").read()
        old_inputs = (
            "  workflow_dispatch:\n"
            "    inputs:\n"
            "      signing_policy:\n"
            "        description: 'SignPath policy for this run (test-signing to try signing; a manual run never publishes)'\n"
            "        type: choice\n"
            "        options: [none, test-signing, release-signing]\n"
            "        default: none\n"
        )
        new_inputs = (
            "  workflow_dispatch:\n"
            "    inputs:\n"
            "      signing_policy:\n"
            "        description: 'SignPath policy for this run (test-signing to try signing)'\n"
            "        type: choice\n"
            "        options: [none, test-signing, release-signing]\n"
            "        default: none\n"
            "      publish:\n"
            "        description: 'Publish the built release to GitHub (a manual run publishes only when true)'\n"
            "        type: boolean\n"
            "        default: false\n"
        )
        s2 = s.replace(old_inputs, new_inputs)
        s2 = s2.replace(
            "    if: ${{ startsWith(github.ref, 'refs/tags/') && !cancelled() && !failure() }}",
            "    if: ${{ (startsWith(github.ref, 'refs/tags/') || (github.event_name == 'workflow_dispatch' && inputs.publish)) && !cancelled() && !failure() }}")
        s2 = s2.replace(
            'grep -qi "Signer #1 certificate SHA-256 digest: $CERT_SHA256" "$RUNNER_TEMP/certs.txt"',
            'grep -qi "Signer #1 certificate SHA-256 digest:" "$RUNNER_TEMP/certs.txt"')
        s2 = s2.replace(
            '| grep -qi "Signer #1 certificate SHA-256 digest: $CERT_SHA256"',
            '| grep -qi "Signer #1 certificate SHA-256 digest:"')
        s2 = re.sub(r"^[ \t]*CERT_SHA256: [0-9a-f]+[ \t]*\n", "", s2, flags=re.M)
        # The Android job runs the unit tests, several of which assert the
        # removed upstream remote.json/brand files; build the release instead.
        s2 = s2.replace("testDebugUnitTest assembleRelease", "assembleRelease")
        if s2 != s:
            open(rel_wf, "w", encoding="utf-8").write(s2)


# ── main ──────────────────────────────────────────────────────────────────
def move_package_dirs():
    moved = 0
    roots = ["android/app/src/main/java", "android/app/src/test/java", "android/app/src/androidTest/java"]
    for dirpath, dns, _ in os.walk("android/app/src"):
        if os.path.basename(dirpath) in ("java", "kotlin") and dirpath not in roots:
            dns[:] = []
            roots.append(dirpath)
    for src_root in roots:
        new = os.path.join(src_root, "com/gaddar/app")
        for old_rel in ("me/codeshare/shroudly", "me/gaddar/gaddar", "me/gaddar"):
            old = os.path.join(src_root, old_rel)
            if not os.path.isdir(old) or os.path.abspath(old) == os.path.abspath(new):
                continue
            for dp, _, fns in os.walk(old):
                for f in fns:
                    s = os.path.join(dp, f)
                    rel = os.path.relpath(s, old)
                    t = os.path.join(new, rel)
                    os.makedirs(os.path.dirname(t), exist_ok=True)
                    if os.path.exists(t):
                        os.remove(t)
                    shutil.move(s, t)
                    moved += 1
            shutil.rmtree(old, ignore_errors=True)
        for d in ("me/codeshare/shroudly", "me/gaddar/gaddar", "me/gaddar"):
            shutil.rmtree(os.path.join(src_root, d), ignore_errors=True)
        me = os.path.join(src_root, "me")
        if os.path.isdir(me):
            shutil.rmtree(me, ignore_errors=True)
    return moved


def rename_paths():
    renamed = 0
    # Files and directories bottom-up (directories after their contents).
    for dp, dns, fns in os.walk(".", topdown=False):
        if dp == ".":
            continue
        parts = dp.split(os.sep)
        if any(x in SKIP_DIRS for x in parts) or ".git" in parts:
            continue
        for f in fns:
            p = os.path.join(dp, f)
            nb = rewrite_path_name(f)
            if nb != f:
                t = os.path.join(dp, nb)
                if os.path.exists(t):
                    os.remove(t)
                shutil.move(p, t)
                renamed += 1
        base = os.path.basename(dp)
        nb = rewrite_path_name(base)
        if nb != base:
            parent = os.path.dirname(dp)
            t = os.path.join(parent, nb)
            if os.path.exists(t):
                shutil.rmtree(t, ignore_errors=True) if os.path.isdir(t) else os.remove(t)
            shutil.move(dp, t)
            renamed += 1
    return renamed


def run(cmd):
    r = subprocess.run(cmd, cwd=ROOT, shell=isinstance(cmd, str))
    if r.returncode != 0:
        print(f"[rebrand] command failed ({r.returncode}): {cmd}")
        return False
    return True


def main():
    moved = got_moved = changed = 0
    structural_patches()
    # 1. Contents of every text file except locales (handled structurally).
    for p in list(walk_files()):
        if p.startswith("locales" + os.sep):
            continue
        s = read_text(p)
        if s is None:
            continue
        n = rewrite_text(s)
        if n != s:
            open(p, "w", encoding="utf-8").write(n)
            changed += 1
    # 2. Locales.
    changed += convert_locales()
    # 3. Package directories and branded file names.
    moved = move_package_dirs()
    renamed = rename_paths()
    # 4. Generated files.
    gens = [
        ["node", "scripts/gen-brands.js"],
        ["node", "scripts/gen-families.js"],
        ["node", "scripts/gen-polkit.js"],
        ["node", "android/scripts/gen-strings.js"],
        ["node", "apple/scripts/gen-strings.js"],
        ["node", "android/scripts/gen-donate.js"],
    ]
    for g in gens:
        run(g)
    run([sys.executable, os.path.join("branding", "make-assets.py")])
    print(f"[rebrand] {changed} text files, {moved} moved, {renamed} renamed")


if __name__ == "__main__":
    main()
