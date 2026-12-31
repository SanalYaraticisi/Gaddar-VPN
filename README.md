# Gaddar VPN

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
