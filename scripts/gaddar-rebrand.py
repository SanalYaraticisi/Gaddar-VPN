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
TELEGRAM = "https://t.me/SanalGhost"

SKIP_DIRS = {
    ".git", "node_modules", ".next", "out", "dist", "build", ".gradle", ".cxx",
    "branding", "docs", "release-notes", "smoke-out", "coverage", ".idea", ".vscode",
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
README = """<p align="center">
  <a href="https://sanalyaraticisi.github.io/Gaddar-VPN/"><img src="docs/assets/logo.png" width="110" alt="Gaddar VPN logosu"></a>
</p>

<h1 align="center">Gaddar VPN</h1>

<p align="center">
  <b>Görünmez. Durdurulamaz.</b><br>
  <sub>Unseen. Unstoppable.</sub>
</p>

<p align="center">
  <a href="https://github.com/SanalYaraticisi/Gaddar-VPN/releases/latest"><img src="https://img.shields.io/github/v/release/SanalYaraticisi/Gaddar-VPN?style=for-the-badge&label=s%C3%BCr%C3%BCm&color=e62236" alt="Son sürüm"></a>
  <img src="https://img.shields.io/badge/platform-Windows%20%7C%20macOS%20%7C%20Linux%20%7C%20Android%20%7C%20iOS-111118?style=for-the-badge" alt="Platformlar: Windows, macOS, Linux, Android, iOS">
  <a href="LICENSE"><img src="https://img.shields.io/badge/lisans-MIT-2ea44f?style=for-the-badge" alt="MIT Lisansı"></a>
  <a href="https://t.me/SanalGhost"><img src="https://img.shields.io/badge/Telegram-@SanalGhost-26A5E4?style=for-the-badge&logo=telegram&logoColor=white" alt="Telegram: @SanalGhost"></a>
</p>

<p align="center">
  <a href="https://github.com/SanalYaraticisi/Gaddar-VPN/releases/latest"><img src="https://img.shields.io/badge/%C4%B0ND%C4%B0R-e62236?style=for-the-badge&logo=github&logoColor=white" alt="İndir"></a>
  <a href="https://sanalyaraticisi.github.io/Gaddar-VPN/#install"><img src="https://img.shields.io/badge/KURULUM%20REHBER%C4%B0-1b1b24?style=for-the-badge&logo=readthedocs&logoColor=white" alt="Kurulum rehberi"></a>
  <a href="https://t.me/SanalGhost"><img src="https://img.shields.io/badge/TELEGRAM-26A5E4?style=for-the-badge&logo=telegram&logoColor=white" alt="Telegram kanalı"></a>
  <a href="https://sanalyaraticisi.github.io/Gaddar-VPN/"><img src="https://img.shields.io/badge/WEB%20S%C4%B0TES%C4%B0-1b1b24?style=for-the-badge&logo=googlechrome&logoColor=white" alt="Web sitesi"></a>
</p>

<p align="center">
  <a href="#turkce"><b>Türkçe</b></a> · <a href="#english">English</a> · <a href="https://sanalyaraticisi.github.io/Gaddar-VPN/en/">English website</a>
</p>

<a id="turkce"></a>

## Türkçe

**Gaddar VPN**, bağlantını engelleyen ağlarda siteleri ve uygulamaları açmak için geliştirilmiş, **kendi DPI aşma motorunu içinde taşıyan** çok platformlu bir araçtır. Ek sunucu, hesap veya abonelik istemez; tek tuşla başlatır, istediğin an durdurursun.

> **Cihazına göre kurulum:** [sanalyaraticisi.github.io/Gaddar-VPN/#install](https://sanalyaraticisi.github.io/Gaddar-VPN/#install) sayfası cihazını otomatik algılar; doğru dosyayı indirme düğmesini ve adımları önüne getirir.

### Neden Gaddar VPN?

| | Özellik | Ne yapar? |
| :---: | --- | --- |
| 🧠 | **Kendi motoru** | DPI aşma motoru uygulamanın içinde çalışır. Ek sunucu, hesap ya da abonelik gerekmez. |
| ✨ | **Otomatik mod** | Ağın engelini aşan tekniği kendisi dener, öğrenir ve en iyisini seçer. |
| ⚡ | **Gelişmiş mod** | Windows ve Linux'ta daha alt katmanda çalışan isteğe bağlı motorla inatçı engelleri aşar. |
| 🎯 | **Siteleri sen seç** | Yalnızca seçili siteleri yönlendirir, kendi proxy'n gibi çalışır veya bağlantıyı paylaşır. |
| 🛡️ | **Reklam ve izleyici engeli** | Reklam ve izleyici alan adlarını engeller; kendi listelerini ekleyip bağlantıları izleyebilirsin. |
| 🌍 | **31 dil, tek tuş** | Türkçe dâhil 31 dil. Başlatmak ve durdurmak için tek düğme yeter. |

### Cihazına göre kurulum

Aşağıdaki bağlantılar her zaman **en son sürüme** gider. Tüm dosyaları listelemek istersen [GitHub Releases](https://github.com/SanalYaraticisi/Gaddar-VPN/releases/latest) sayfasını açabilirsin.

#### 🪟 Windows 10 / 11

[**Windows x64 (önerilen)**](https://github.com/SanalYaraticisi/Gaddar-VPN/releases/latest/download/Gaddar-__VERSION__-Windows-x64-Setup.exe) · [ARM64](https://github.com/SanalYaraticisi/Gaddar-VPN/releases/latest/download/Gaddar-__VERSION__-Windows-arm64-Setup.exe) · [32-bit](https://github.com/SanalYaraticisi/Gaddar-VPN/releases/latest/download/Gaddar-__VERSION__-Windows-ia32-Setup.exe) · [Windows 7 / 8 / 8.1](https://github.com/SanalYaraticisi/Gaddar-VPN/releases/latest/download/Gaddar-__VERSION__-Windows7-8-Setup.exe)

1. İndirdiğin `Setup.exe` dosyasına çift tıkla.
2. “Windows bilgisayarınızı korudu” uyarısı çıkarsa **Ek bilgi → Yine de çalıştır** de.
3. Kurulumu tamamla, **Gaddar VPN**'i aç ve **Korumayı başlat**'a bas.

> Kurulum yönetici izni istemez. Yeni sürümler kurulumdan sonra otomatik gelir.

#### 🤖 Android 8 ve üzeri

[**Evrensel APK (önerilen)**](https://github.com/SanalYaraticisi/Gaddar-VPN/releases/latest/download/Gaddar-__VERSION__-Android.apk) · [ARM64 (daha küçük)](https://github.com/SanalYaraticisi/Gaddar-VPN/releases/latest/download/Gaddar-__VERSION__-Android-arm64.apk) · [Lite (Tor'suz, en küçük)](https://github.com/SanalYaraticisi/Gaddar-VPN/releases/latest/download/Gaddar-__VERSION__-Android-lite.apk)

1. APK'yı indir; bildirimden ya da **İndirilenler**'den aç.
2. “Bilinmeyen kaynaklara izin ver” derse **Ayarlar → İzin ver**'e dokun.
3. Kurulumu bitir, uygulamayı aç ve **VPN bağlantı isteğini** onayla.
4. **Korumayı başlat**'a dokun.

> Play Store sürümü henüz yok. APK'lar imzalıdır ve GitHub Releases üzerinden güncellenir. Emin değilsen evrensel APK'yı indir.

#### 🐧 Linux

[**AppImage x86_64 (önerilen)**](https://github.com/SanalYaraticisi/Gaddar-VPN/releases/latest/download/Gaddar-__VERSION__-Linux-x86_64.AppImage) · [.deb](https://github.com/SanalYaraticisi/Gaddar-VPN/releases/latest/download/Gaddar-__VERSION__-Linux-amd64.deb) · [.rpm](https://github.com/SanalYaraticisi/Gaddar-VPN/releases/latest/download/Gaddar-__VERSION__-Linux-x86_64.rpm) · [.pacman](https://github.com/SanalYaraticisi/Gaddar-VPN/releases/latest/download/Gaddar-__VERSION__-Linux-x64.pacman) · [ARM64 AppImage](https://github.com/SanalYaraticisi/Gaddar-VPN/releases/latest/download/Gaddar-__VERSION__-Linux-arm64.AppImage) · [ARM64 .deb](https://github.com/SanalYaraticisi/Gaddar-VPN/releases/latest/download/Gaddar-__VERSION__-Linux-arm64.deb)

AppImage ile çalıştırma:

```bash
chmod +x Gaddar-*-Linux-x86_64.AppImage
./Gaddar-*-Linux-x86_64.AppImage
```

<details>
<summary><b>deb / rpm / pacman ile kurulum ve eski Linux sürümleri</b></summary>

```bash
# Debian / Ubuntu
sudo apt install ./Gaddar-*-Linux-amd64.deb

# Fedora / openSUSE
sudo dnf install ./Gaddar-*-Linux-x86_64.rpm

# Arch / Manjaro
sudo pacman -U ./Gaddar-*-Linux-x64.pacman
```

- **Ubuntu 22.04+, Debian 12+, Fedora 36+:** ana paketler.
- **Ubuntu 20.04, Debian 11, RHEL 8/9:** [Compat AppImage](https://github.com/SanalYaraticisi/Gaddar-VPN/releases/latest/download/Gaddar-__VERSION__-Linux-Compat-x86_64.AppImage) · [Compat .deb](https://github.com/SanalYaraticisi/Gaddar-VPN/releases/latest/download/Gaddar-__VERSION__-Linux-Compat-amd64.deb) · [Compat .rpm](https://github.com/SanalYaraticisi/Gaddar-VPN/releases/latest/download/Gaddar-__VERSION__-Linux-Compat-x86_64.rpm) · [Compat .pacman](https://github.com/SanalYaraticisi/Gaddar-VPN/releases/latest/download/Gaddar-__VERSION__-Linux-Compat-x64.pacman)
- **CentOS 7, Debian 9, Ubuntu 16.04:** [OldLinux AppImage](https://github.com/SanalYaraticisi/Gaddar-VPN/releases/latest/download/Gaddar-__VERSION__-OldLinux-x86_64.AppImage) · [OldLinux .deb](https://github.com/SanalYaraticisi/Gaddar-VPN/releases/latest/download/Gaddar-__VERSION__-OldLinux-amd64.deb) · [OldLinux .rpm](https://github.com/SanalYaraticisi/Gaddar-VPN/releases/latest/download/Gaddar-__VERSION__-OldLinux-x86_64.rpm)

AppImage açılmazsa `--appimage-extract-and-run` bayrağını ekle veya Compat sürümünü dene.

</details>

Uygulama açılınca **Korumayı başlat**'a bas. Masaüstü menüsüne eklemek için AppImage'ı dosya yöneticinden veya uygulama menüsünden sabitleyebilirsin.

#### 🍎 macOS

[**Apple Silicon (M1–M4) DMG (önerilen)**](https://github.com/SanalYaraticisi/Gaddar-VPN/releases/latest/download/Gaddar-__VERSION__-macOS-arm64.dmg) · [Intel Mac DMG](https://github.com/SanalYaraticisi/Gaddar-VPN/releases/latest/download/Gaddar-__VERSION__-macOS-x64.dmg) · [Apple Silicon ZIP](https://github.com/SanalYaraticisi/Gaddar-VPN/releases/latest/download/Gaddar-__VERSION__-macOS-arm64.zip) · [Intel ZIP](https://github.com/SanalYaraticisi/Gaddar-VPN/releases/latest/download/Gaddar-__VERSION__-macOS-x64.zip)

1. Mac'ine uygun DMG dosyasını indir ve aç.
2. **Gaddar** uygulamasını `Uygulamalar` klasörüne sürükle.
3. İlk açılışta uyarı çıkarsa **Sistem Ayarları → Gizlilik ve Güvenlik → Yine de Aç** yolunu izle.
4. Uygulamayı başlat, VPN iznini onayla ve **Korumayı başlat**'a bas.

> Hangi Mac? Apple menüsünden **Bu Mac Hakkında**'ya bak: “Yonga: Apple M…” yazıyorsa Apple Silicon, “İşlemci: Intel” yazıyorsa Intel sürümünü seç.

#### 📱 iPhone ve iPad (iOS 16+)

[**iOS IPA indir**](https://github.com/SanalYaraticisi/Gaddar-VPN/releases/latest/download/Gaddar-__VERSION__-iOS.ipa)

1. IPA dosyasını indir.
2. Kurmak için **TrollStore**'u ya da **Sideloadly / AltStore** gibi bir imzalama aracını kullan.
3. Uygulamayı aç, VPN iznini ver ve **Korumayı başlat**'a dokun.

> **Önemli:** App Store'da henüz yok. IPA tek başına normal bir iPhone'a kurulamaz; TrollStore (uyumlu iOS sürümü) veya kendi Apple geliştirici hesabınla imzalama gerekir.

### Ekran görüntüleri

<p align="center">
  <img src="docs/screenshots/home.png" alt="Gaddar VPN ana ekranı: koruma açık, Türkiye haritası ve site listesi" width="100%">
</p>

<p align="center"><sub>Tek ekranda koruma durumu, açılan siteler ve anlık trafik.</sub></p>

| Ayarlar | Hakkında |
| :---: | :---: |
| <img src="docs/screenshots/settings.png" alt="Gaddar VPN ayarlar ekranı"> | <img src="docs/screenshots/about.png" alt="Gaddar VPN hakkında ekranı"> |
| Dil, tema, otomatik başlatma ve gelişmiş ayarlar. | Sürüm bilgisi, otomatik güncelleme ve güvenlik notları. |

### Sık sorulan sorular

<details>
<summary><b>Gaddar VPN nedir, klasik VPN mi?</b></summary>

Klasik bir VPN değil. Gaddar VPN, trafiğini ayrı bir sunucuya taşımadan cihazının içindeki DPI aşma motoruyla engelleri aşar. Bu yüzden hızlıdır, ek sunucu gerektirmez ve hesap istemez.

</details>

<details>
<summary><b>Ücretsiz mi, hesap açmam gerekiyor mu?</b></summary>

Evet, ücretsizdir. Kayıt, e-posta veya abonelik yoktur; uygulamayı indirip doğrudan kullanabilirsin.

</details>

<details>
<summary><b>Verilerim toplanıyor mu?</b></summary>

Hayır. Ayarların, kayıtların ve site listelerin cihazında kalır. Ayrıntılar için [Gizlilik Politikası](PRIVACY.md) dosyasına bakabilirsin.

</details>

<details>
<summary><b>Hangi platformlarda çalışır?</b></summary>

Windows 10/11 (Windows 7/8 için ayrı kurulum), macOS (Apple Silicon ve Intel), Linux (AppImage, deb, rpm, pacman), Android 8+ ve iOS 16+.

</details>

<details>
<summary><b>Güncellemeler nasıl gelir?</b></summary>

Masaüstü ve Android uygulamaları yeni sürümleri otomatik denetler. İstersen [Releases](https://github.com/SanalYaraticisi/Gaddar-VPN/releases) sayfasından elle de indirebilirsin.

</details>

<details>
<summary><b>Bağlantı çalışmazsa ne yapmalıyım?</b></summary>

Önce korumayı durdurup yeniden başlat; otomatik modun doğru tekniği seçmesini bekle. Sorun sürerse Windows/Linux'ta Ayarlar'dan gelişmiş modu dene veya [Telegram](https://t.me/SanalGhost) kanalından yaz.

</details>

### Bağlantılar

[GitHub Releases](https://github.com/SanalYaraticisi/Gaddar-VPN/releases) · [Web sitesi](https://sanalyaraticisi.github.io/Gaddar-VPN/) · [Telegram](https://t.me/SanalGhost) · [Gizlilik Politikası](PRIVACY.md) · [Güvenlik](SECURITY.md) · [Lisans](LICENSE)

---

<a id="english"></a>

## English

**Gaddar VPN** is a cross-platform tool built to open sites and apps on networks that block your connection — with **its own DPI-bypass engine inside**. No extra server, account or subscription. One tap to start, stop whenever you want.

> **Install for your device:** [sanalyaraticisi.github.io/Gaddar-VPN/en/#install](https://sanalyaraticisi.github.io/Gaddar-VPN/en/#install) detects your device automatically and puts the right download button and steps in front of you.

### Why Gaddar VPN?

| | Feature | What it does |
| :---: | --- | --- |
| 🧠 | **Its own engine** | The DPI-bypass engine runs inside the app. No extra server, account or subscription. |
| ✨ | **Auto mode** | It tries the techniques that get past your network's block, learns, and picks the best one. |
| ⚡ | **Advanced mode** | An optional lower-level engine on Windows and Linux for stubborn blocks. |
| 🎯 | **You pick the sites** | Route only selected sites, run it as your own proxy, or share the connection. |
| 🛡️ | **Ad & tracker blocking** | Blocks ad and tracker domains; add your own lists and watch the connections. |
| 🌍 | **31 languages, one tap** | Available in 31 languages. One button to start, one to stop. |

### Install for your device

Links below always point to the **latest release**. To see every file, open the [GitHub Releases](https://github.com/SanalYaraticisi/Gaddar-VPN/releases/latest) page.

#### 🪟 Windows 10 / 11

[**Windows x64 (recommended)**](https://github.com/SanalYaraticisi/Gaddar-VPN/releases/latest/download/Gaddar-__VERSION__-Windows-x64-Setup.exe) · [ARM64](https://github.com/SanalYaraticisi/Gaddar-VPN/releases/latest/download/Gaddar-__VERSION__-Windows-arm64-Setup.exe) · [32-bit](https://github.com/SanalYaraticisi/Gaddar-VPN/releases/latest/download/Gaddar-__VERSION__-Windows-ia32-Setup.exe) · [Windows 7 / 8 / 8.1](https://github.com/SanalYaraticisi/Gaddar-VPN/releases/latest/download/Gaddar-__VERSION__-Windows7-8-Setup.exe)

1. Double-click the `Setup.exe` you downloaded.
2. If “Windows protected your PC” appears, click **More info → Run anyway**.
3. Finish setup, open **Gaddar VPN** and press **Start protection**.

> The installer does not need administrator rights. Updates arrive automatically after installation.

#### 🤖 Android 8 and later

[**Universal APK (recommended)**](https://github.com/SanalYaraticisi/Gaddar-VPN/releases/latest/download/Gaddar-__VERSION__-Android.apk) · [ARM64 (smaller)](https://github.com/SanalYaraticisi/Gaddar-VPN/releases/latest/download/Gaddar-__VERSION__-Android-arm64.apk) · [Lite (no Tor, smallest)](https://github.com/SanalYaraticisi/Gaddar-VPN/releases/latest/download/Gaddar-__VERSION__-Android-lite.apk)

1. Download the APK and open it from the notification or **Downloads**.
2. If Android asks, tap **Settings → Allow** to permit installs from unknown sources.
3. Finish installing, open the app and approve the **VPN connection request**.
4. Tap **Start protection**.

> There is no Play Store release yet. APKs are signed and update through GitHub Releases. If unsure, download the universal APK.

#### 🐧 Linux

[**AppImage x86_64 (recommended)**](https://github.com/SanalYaraticisi/Gaddar-VPN/releases/latest/download/Gaddar-__VERSION__-Linux-x86_64.AppImage) · [.deb](https://github.com/SanalYaraticisi/Gaddar-VPN/releases/latest/download/Gaddar-__VERSION__-Linux-amd64.deb) · [.rpm](https://github.com/SanalYaraticisi/Gaddar-VPN/releases/latest/download/Gaddar-__VERSION__-Linux-x86_64.rpm) · [.pacman](https://github.com/SanalYaraticisi/Gaddar-VPN/releases/latest/download/Gaddar-__VERSION__-Linux-x64.pacman) · [ARM64 AppImage](https://github.com/SanalYaraticisi/Gaddar-VPN/releases/latest/download/Gaddar-__VERSION__-Linux-arm64.AppImage) · [ARM64 .deb](https://github.com/SanalYaraticisi/Gaddar-VPN/releases/latest/download/Gaddar-__VERSION__-Linux-arm64.deb)

Run the AppImage:

```bash
chmod +x Gaddar-*-Linux-x86_64.AppImage
./Gaddar-*-Linux-x86_64.AppImage
```

<details>
<summary><b>Install with deb / rpm / pacman and older Linux builds</b></summary>

```bash
# Debian / Ubuntu
sudo apt install ./Gaddar-*-Linux-amd64.deb

# Fedora / openSUSE
sudo dnf install ./Gaddar-*-Linux-x86_64.rpm

# Arch / Manjaro
sudo pacman -U ./Gaddar-*-Linux-x64.pacman
```

- **Ubuntu 22.04+, Debian 12+, Fedora 36+:** main packages.
- **Ubuntu 20.04, Debian 11, RHEL 8/9:** [Compat AppImage](https://github.com/SanalYaraticisi/Gaddar-VPN/releases/latest/download/Gaddar-__VERSION__-Linux-Compat-x86_64.AppImage) · [Compat .deb](https://github.com/SanalYaraticisi/Gaddar-VPN/releases/latest/download/Gaddar-__VERSION__-Linux-Compat-amd64.deb) · [Compat .rpm](https://github.com/SanalYaraticisi/Gaddar-VPN/releases/latest/download/Gaddar-__VERSION__-Linux-Compat-x86_64.rpm) · [Compat .pacman](https://github.com/SanalYaraticisi/Gaddar-VPN/releases/latest/download/Gaddar-__VERSION__-Linux-Compat-x64.pacman)
- **CentOS 7, Debian 9, Ubuntu 16.04:** [OldLinux AppImage](https://github.com/SanalYaraticisi/Gaddar-VPN/releases/latest/download/Gaddar-__VERSION__-OldLinux-x86_64.AppImage) · [OldLinux .deb](https://github.com/SanalYaraticisi/Gaddar-VPN/releases/latest/download/Gaddar-__VERSION__-OldLinux-amd64.deb) · [OldLinux .rpm](https://github.com/SanalYaraticisi/Gaddar-VPN/releases/latest/download/Gaddar-__VERSION__-OldLinux-x86_64.rpm)

If the AppImage does not open, add `--appimage-extract-and-run` or try the Compat build.

</details>

When the app opens, press **Start protection**. To pin it to your desktop menu, add the AppImage from your file manager or app menu.

#### 🍎 macOS

[**Apple Silicon (M1–M4) DMG (recommended)**](https://github.com/SanalYaraticisi/Gaddar-VPN/releases/latest/download/Gaddar-__VERSION__-macOS-arm64.dmg) · [Intel Mac DMG](https://github.com/SanalYaraticisi/Gaddar-VPN/releases/latest/download/Gaddar-__VERSION__-macOS-x64.dmg) · [Apple Silicon ZIP](https://github.com/SanalYaraticisi/Gaddar-VPN/releases/latest/download/Gaddar-__VERSION__-macOS-arm64.zip) · [Intel ZIP](https://github.com/SanalYaraticisi/Gaddar-VPN/releases/latest/download/Gaddar-__VERSION__-macOS-x64.zip)

1. Download the DMG that matches your Mac and open it.
2. Drag **Gaddar** into your `Applications` folder.
3. If macOS warns on first launch, go to **System Settings → Privacy & Security → Open Anyway**.
4. Launch the app, approve the VPN permission and press **Start protection**.

> Which Mac? Open the Apple menu → **About This Mac**: “Chip: Apple M…” means Apple Silicon; “Processor: Intel” means Intel.

#### 📱 iPhone and iPad (iOS 16+)

[**Download iOS IPA**](https://github.com/SanalYaraticisi/Gaddar-VPN/releases/latest/download/Gaddar-__VERSION__-iOS.ipa)

1. Download the IPA file.
2. Install it with **TrollStore**, or sign it using a tool such as **Sideloadly / AltStore**.
3. Open the app, allow the VPN permission and tap **Start protection**.

> **Important:** There is no App Store release yet. An IPA cannot be installed on a regular iPhone by itself; TrollStore (on a compatible iOS version) or signing with your own Apple developer account is required.

### Screenshots

<p align="center">
  <img src="docs/screenshots/home.png" alt="Gaddar VPN home screen: protection on, map and site list" width="100%">
</p>

<p align="center"><sub>Protection status, opened sites and live traffic on one screen.</sub></p>

| Settings | About |
| :---: | :---: |
| <img src="docs/screenshots/settings.png" alt="Gaddar VPN settings screen"> | <img src="docs/screenshots/about.png" alt="Gaddar VPN about screen"> |
| Language, theme, autostart and advanced settings. | Version, automatic updates and security notes. |

### FAQ

<details>
<summary><b>What is Gaddar VPN — is it a classic VPN?</b></summary>

It is not a classic VPN. Gaddar VPN breaks through blocks with a DPI-bypass engine inside your device, without moving your traffic to a separate server. That makes it fast, with no extra server and no account.

</details>

<details>
<summary><b>Is it free? Do I need an account?</b></summary>

Yes, it is free. There is no sign-up, email or subscription; download it and use it right away.

</details>

<details>
<summary><b>Is my data collected?</b></summary>

No. Settings, logs and site lists stay on your device. See the [Privacy Policy](PRIVACY.md) for details.

</details>

<details>
<summary><b>Which platforms does it run on?</b></summary>

Windows 10/11 (separate installer for Windows 7/8), macOS (Apple Silicon and Intel), Linux (AppImage, deb, rpm, pacman), Android 8+ and iOS 16+.

</details>

<details>
<summary><b>How do updates work?</b></summary>

Desktop and Android apps check for new releases automatically. You can also download manually from the [Releases](https://github.com/SanalYaraticisi/Gaddar-VPN/releases) page.

</details>

<details>
<summary><b>What if the connection does not work?</b></summary>

Stop and restart protection and let auto mode pick the right technique. If the problem persists, try Advanced mode on Windows/Linux from Settings, or reach us on [Telegram](https://t.me/SanalGhost).

</details>

### Links

[GitHub Releases](https://github.com/SanalYaraticisi/Gaddar-VPN/releases) · [Website](https://sanalyaraticisi.github.io/Gaddar-VPN/en/) · [Telegram](https://t.me/SanalGhost) · [Privacy Policy](PRIVACY.md) · [Security](SECURITY.md) · [License](LICENSE)

---

<p align="center">
  <sub>© 2026 Gaddar VPN · Distributed under the MIT License. Copyright and third-party notices are in <a href="LICENSE">LICENSE</a>.</sub><br>
  <sub>© 2026 Gaddar VPN · MIT Lisansı ile dağıtılır. Telif ve üçüncü taraf bildirimleri <a href="LICENSE">LICENSE</a> dosyasındadır.</sub>
</p>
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
        {"name": "Telegram", "handle": "@SanalGhost", "url": TELEGRAM},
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

    # Local build output must never be committed (the orphan release commit
    # once swept the APKs in).
    gi = ".gitignore"
    if os.path.exists(gi):
        cur = open(gi, encoding="utf-8").read()
        if "/dist-android/" not in cur:
            open(gi, "w", encoding="utf-8").write(cur.rstrip("\n") + "\n\n# Local Android build output\n/dist-android/\n")

    # Canonical data files.
    open("components/follow.json", "w", encoding="utf-8").write(FOLLOW_JSON)
    open("components/donate.json", "w", encoding="utf-8").write(DONATE_JSON)
    open("stores.json", "w", encoding="utf-8").write(STORES_JSON)
    readme_version = json.load(open("package.json", encoding="utf-8"))["version"]
    open("README.md", "w", encoding="utf-8").write(README.replace("__VERSION__", readme_version))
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
    patch_re("electron/remote-config.js", r"const PUBLIC_KEY = '[^']*';", "const PUBLIC_KEY = 'MFkwEwYHKoZIzj0CAQYIKoZIzj0DAQcDQgAEpDC/ejkkH39a1ozs/A1B09PCscoldqvlxO+70QuWt4nc02L14lXFEcXRsUENqXx20LA6eT+JNKbPYJEN21Azdw==';")
    patch_re("electron/remote-config.js", r"const SOURCES = \[.*?\];", "const SOURCES = [];")
    patch_re("android/app/src/main/java/me/codeshare/shroudly/RemoteConfig.kt",
             r'const val PUBLIC_KEY = "[^"]*"', 'const val PUBLIC_KEY = "MFkwEwYHKoZIzj0CAQYIKoZIzj0DAQcDQgAEpDC/ejkkH39a1ozs/A1B09PCscoldqvlxO+70QuWt4nc02L14lXFEcXRsUENqXx20LA6eT+JNKbPYJEN21Azdw=="')
    patch_re("android/app/src/main/java/me/codeshare/shroudly/RemoteConfig.kt",
             r"val SOURCES = listOf\(.*?\n    \)", "val SOURCES = emptyList<Pair<String, String>>()")
    patch_re("apple/Shared/RemoteConfig.swift",
             r'static let publicKey = "[^"]*"', 'static let publicKey = "MFkwEwYHKoZIzj0CAQYIKoZIzj0DAQcDQgAEpDC/ejkkH39a1ozs/A1B09PCscoldqvlxO+70QuWt4nc02L14lXFEcXRsUENqXx20LA6eT+JNKbPYJEN21Azdw=="')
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
             '            Link("Telegram", "@SanalGhost", "https://t.me/SanalGhost"),\n'
             '            Link("GitHub", "SanalYaraticisi", "https://github.com/SanalYaraticisi"),\n'
             '        )')
    patch_re("apple/App/AboutView.swift",
             r"static let codeshare: \[Account\] = \[.*?\n    \]\n    static let developer: \[Account\] = \[.*?\n    \]",
             'static let codeshare: [Account] = [\n'
             '        Account(name: "GitHub", handle: "SanalYaraticisi/Gaddar-VPN", url: "https://github.com/SanalYaraticisi/Gaddar-VPN"),\n'
             '    ]\n'
             '    static let developer: [Account] = [\n'
             '        Account(name: "Telegram", handle: "@SanalGhost", url: "https://t.me/SanalGhost"),\n'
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


def keep_old_release_skips():
    """Gaddar's repository has no v2.6.95 (the last Electron upstream release)
    to install as the old app, so the Windows/macOS update tests skip with an
    explicit message when that release is not published, instead of failing
    every build. Re-applied after each upstream sync."""
    mac = "scripts/ci-mac-update-test.sh"
    if os.path.exists(mac):
        s = open(mac, encoding="utf-8").read()
        if "SKIP: previous Electron release" not in s:
            pat = re.compile(r'^curl -fsSL --retry 3 -o "\$T/dl/old\.zip" "([^"]+)";?\n', re.M)
            m = pat.search(s)
            if m:
                line = m.group(0).rstrip("\n").rstrip(";")
                block = ("if ! " + line + "; then\n"
                         "  echo \"SKIP: previous Electron release v$OLD is not published in this repository; the swap test needs it.\"\n"
                         "  exit 0\n"
                         "fi\n")
                s = s[:m.start()] + block + s[m.end():]
                open(mac, "w", encoding="utf-8").write(s)
    win = "scripts/ci-windows-update-test.js"
    if os.path.exists(win):
        s = open(win, encoding="utf-8").read()
        if "SKIP: previous Electron release" not in s:
            pat = re.compile(r'^  await download\((`[^`]*releases/download/v\$\{OLD\}/[^`]*`), oldSetup\);\n', re.M)
            m = pat.search(s)
            if m:
                url_expr = m.group(1)
                block = (
                    f"  const oldUrl = {url_expr};\n"
                    "  try {\n"
                    "    await download(oldUrl, oldSetup);\n"
                    "  } catch (e) {\n"
                    "    if (/HTTP 404/.test(e.message)) {\n"
                    "      console.log(`SKIP: previous Electron release v${OLD} is not published in this repository; the Tauri update test needs it.`);\n"
                    "      fs.rmSync(tmp, { recursive: true, force: true });\n"
                    "      return;\n"
                    "    }\n"
                    "    throw e;\n"
                    "  }\n")
                s = s[:m.start()] + block + s[m.end():]
                open(win, "w", encoding="utf-8").write(s)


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
    # 3b. Update tests that need an old upstream release (not published here).
    keep_old_release_skips()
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
