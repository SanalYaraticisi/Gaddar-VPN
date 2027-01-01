/* Gaddar VPN — OS detection, tabs, downloads, copy buttons */
(function () {
  'use strict';

  var REPO = 'SanalYaraticisi/Gaddar-VPN';
  var FALLBACK_VERSION = '2.7.26';
  var lang = (document.documentElement.lang || 'tr').toLowerCase().indexOf('en') === 0 ? 'en' : 'tr';
  var base = document.documentElement.getAttribute('data-base') || '';

  var I18N = {
    tr: {
      names: { windows: 'Windows', android: 'Android', linux: 'Linux', macos: 'macOS', ios: 'iOS' },
      detected: 'Cihazın algılandı:',
      unknown: 'Cihazın otomatik algılanamadı — aşağıdan seçebilirsin.',
      forOs: function (o) { return o + ' için indir'; },
      all: 'Son sürümü indir',
      copied: 'Kopyalandı',
      copyTitle: 'Kopyala'
    },
    en: {
      names: { windows: 'Windows', android: 'Android', linux: 'Linux', macos: 'macOS', ios: 'iOS' },
      detected: 'Your device:',
      unknown: 'We could not detect your device — pick one below.',
      forOs: function (o) { return 'Download for ' + o; },
      all: 'Download latest release',
      copied: 'Copied',
      copyTitle: 'Copy'
    }
  }[lang];

  var ASSETS = {
    'windows-x64': function (v) { return 'Gaddar-' + v + '-Windows-x64-Setup.exe'; },
    'windows-arm64': function (v) { return 'Gaddar-' + v + '-Windows-arm64-Setup.exe'; },
    'windows-ia32': function (v) { return 'Gaddar-' + v + '-Windows-ia32-Setup.exe'; },
    'windows-legacy': function (v) { return 'Gaddar-' + v + '-Windows7-8-Setup.exe'; },
    'android-universal': function (v) { return 'Gaddar-' + v + '-Android.apk'; },
    'android-arm64': function (v) { return 'Gaddar-' + v + '-Android-arm64.apk'; },
    'android-lite': function (v) { return 'Gaddar-' + v + '-Android-lite.apk'; },
    'linux-appimage-x64': function (v) { return 'Gaddar-' + v + '-Linux-x86_64.AppImage'; },
    'linux-deb-x64': function (v) { return 'Gaddar-' + v + '-Linux-amd64.deb'; },
    'linux-rpm-x64': function (v) { return 'Gaddar-' + v + '-Linux-x86_64.rpm'; },
    'linux-pacman-x64': function (v) { return 'Gaddar-' + v + '-Linux-x64.pacman'; },
    'linux-appimage-arm64': function (v) { return 'Gaddar-' + v + '-Linux-arm64.AppImage'; },
    'linux-deb-arm64': function (v) { return 'Gaddar-' + v + '-Linux-arm64.deb'; },
    'linux-compat-appimage-x64': function (v) { return 'Gaddar-' + v + '-Linux-Compat-x86_64.AppImage'; },
    'linux-compat-deb-x64': function (v) { return 'Gaddar-' + v + '-Linux-Compat-amd64.deb'; },
    'linux-compat-rpm-x64': function (v) { return 'Gaddar-' + v + '-Linux-Compat-x86_64.rpm'; },
    'linux-compat-pacman-x64': function (v) { return 'Gaddar-' + v + '-Linux-Compat-x64.pacman'; },
    'linux-old-appimage-x64': function (v) { return 'Gaddar-' + v + '-OldLinux-x86_64.AppImage'; },
    'linux-old-deb-x64': function (v) { return 'Gaddar-' + v + '-OldLinux-amd64.deb'; },
    'linux-old-rpm-x64': function (v) { return 'Gaddar-' + v + '-OldLinux-x86_64.rpm'; },
    'macos-arm64-dmg': function (v) { return 'Gaddar-' + v + '-macOS-arm64.dmg'; },
    'macos-x64-dmg': function (v) { return 'Gaddar-' + v + '-macOS-x64.dmg'; },
    'macos-arm64-zip': function (v) { return 'Gaddar-' + v + '-macOS-arm64.zip'; },
    'macos-x64-zip': function (v) { return 'Gaddar-' + v + '-macOS-x64.zip'; },
    'ios-ipa': function (v) { return 'Gaddar-' + v + '-iOS.ipa'; }
  };

  function detectOS() {
    var ua = navigator.userAgent || '';
    var plat = (navigator.userAgentData && navigator.userAgentData.platform) || navigator.platform || '';
    if (/CrOS/i.test(ua)) return '';
    if (/Android/i.test(ua)) return 'android';
    if (/iPhone|iPad|iPod/i.test(ua) || (/Mac/i.test(plat) && navigator.maxTouchPoints > 1)) return 'ios';
    if (/Win/i.test(plat) || /Windows/i.test(ua)) return 'windows';
    if (/Mac/i.test(plat) || /Mac OS X/i.test(ua)) return 'macos';
    if (/Linux|X11/i.test(plat) || /Linux|X11/i.test(ua)) return 'linux';
    return '';
  }

  function arch() {
    var nav = navigator.userAgentData;
    if (nav && nav.getHighEntropyValues) {
      return nav.getHighEntropyValues(['architecture', 'bitness']).then(function (h) {
        return h && h.architecture === 'arm' ? 'arm' : '';
      }).catch(function () { return ''; });
    }
    return Promise.resolve('');
  }

  function primaryAsset(os, a) {
    if (os === 'windows') return a === 'arm' ? 'windows-arm64' : 'windows-x64';
    if (os === 'android') return 'android-universal';
    if (os === 'linux') return a === 'arm' ? 'linux-appimage-arm64' : 'linux-appimage-x64';
    if (os === 'macos') return a === 'x86' ? 'macos-x64-dmg' : 'macos-arm64-dmg';
    if (os === 'ios') return 'ios-ipa';
    return '';
  }

  function releaseUrl(version, file) {
    return 'https://github.com/' + REPO + '/releases/download/v' + version + '/' + file;
  }

  var releaseState = { version: FALLBACK_VERSION, urls: null, html: null };

  function applyDownloads() {
    var v = releaseState.version;
    Object.keys(ASSETS).forEach(function (key) {
      var file = ASSETS[key](v);
      var url = (releaseState.urls && releaseState.urls[file]) || releaseUrl(v, file);
      document.querySelectorAll('[data-asset="' + key + '"]').forEach(function (el) {
        el.setAttribute('href', url);
      });
    });
    document.querySelectorAll('[data-version]').forEach(function (el) { el.textContent = 'v' + v; });
    if (releaseState.html) {
      document.querySelectorAll('[data-release-link]').forEach(function (el) { el.setAttribute('href', releaseState.html); });
    }
    updateHeroDownload();
  }

  var currentOS = '';
  var currentAsset = '';

  function updateHeroDownload() {
    var hero = document.querySelector('[data-hero-download]');
    if (!hero) return;
    var label = hero.querySelector('[data-hero-label]');
    if (currentOS && currentAsset) {
      hero.classList.remove('btn-ghost');
      hero.classList.add('btn-red');
      if (label) label.textContent = I18N.forOs(I18N.names[currentOS]);
      var file = ASSETS[currentAsset](releaseState.version);
      var url = (releaseState.urls && releaseState.urls[file]) || releaseUrl(releaseState.version, file);
      hero.setAttribute('href', url);
      hero.setAttribute('download', '');
    } else {
      if (label) label.textContent = I18N.all;
      hero.setAttribute('href', releaseState.html || ('https://github.com/' + REPO + '/releases/latest'));
      hero.removeAttribute('download');
    }
  }

  function setActiveOS(os, userPicked) {
    if (!os) return;
    currentOS = os;
    var a = currentAsset;
    // primary asset key depends on architecture for desktop platforms
    var key = primaryAsset(os, window.__gaddarArch || '');
    currentAsset = key;
    // architecture can only refine the asset, never the tab selection
    document.querySelectorAll('[data-os-tab]').forEach(function (tab) {
      var on = tab.getAttribute('data-os-tab') === os;
      tab.setAttribute('aria-selected', on ? 'true' : 'false');
      tab.tabIndex = on ? 0 : -1;
    });
    document.querySelectorAll('[data-os-panel]').forEach(function (panel) {
      panel.classList.toggle('active', panel.getAttribute('data-os-panel') === os);
    });
    var detected = document.getElementById('detected-os');
    if (detected) detected.textContent = I18N.names[os];
    var line = document.getElementById('detect-line');
    if (line) {
      line.innerHTML = '<span class="dot"></span><span>' + I18N.detected + ' <b>' + I18N.names[os] + '</b></span>';
    }
    var msg = document.getElementById('detect-msg');
    if (msg) {
      msg.innerHTML = (lang === 'en'
        ? 'Steps below are ready for <b>' + I18N.names[os] + '</b>. You can switch platforms with the tabs.'
        : 'Aşağıdaki adımlar <b>' + I18N.names[os] + '</b> için hazırlandı. Sekmelerden platformu değiştirebilirsin.');
    }
    var card = document.getElementById('detect-card');
    if (card) card.hidden = false;
    updateHeroDownload();
  }

  function initTabs() {
    var tabs = Array.prototype.slice.call(document.querySelectorAll('[data-os-tab]'));
    if (!tabs.length) return;
    tabs.forEach(function (tab) {
      tab.addEventListener('click', function () {
        setActiveOS(tab.getAttribute('data-os-tab'), true);
      });
      tab.addEventListener('keydown', function (e) {
        if (e.key !== 'ArrowRight' && e.key !== 'ArrowLeft') return;
        e.preventDefault();
        var i = tabs.indexOf(tab);
        var next = tabs[(i + (e.key === 'ArrowRight' ? 1 : tabs.length - 1)) % tabs.length];
        next.focus();
        setActiveOS(next.getAttribute('data-os-tab'), true);
      });
    });
  }

  function initCopy() {
    document.addEventListener('click', function (e) {
      var btn = e.target.closest && e.target.closest('.copy');
      if (!btn) return;
      var pre = btn.parentElement && btn.parentElement.querySelector('pre');
      if (!pre) return;
      var text = pre.textContent;
      var done = function () {
        btn.classList.add('ok');
        btn.setAttribute('title', I18N.copied);
        setTimeout(function () { btn.classList.remove('ok'); btn.setAttribute('title', I18N.copyTitle); }, 1600);
      };
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(text).then(done, function () {});
      } else {
        try {
          var ta = document.createElement('textarea');
          ta.value = text; document.body.appendChild(ta); ta.select();
          document.execCommand('copy'); document.body.removeChild(ta); done();
        } catch (err) {}
      }
    });
    document.querySelectorAll('.copy').forEach(function (b) { b.setAttribute('title', I18N.copyTitle); });
  }

  function initLang() {
    document.querySelectorAll('[data-set-lang]').forEach(function (a) {
      a.addEventListener('click', function () {
        try { localStorage.setItem('gaddarLang', a.getAttribute('data-set-lang')); } catch (e) {}
      });
    });
    // Remember the choice: a visitor who picked English is taken to /en/ next time.
    if (lang === 'tr' && !/[?&]stay=1/.test(location.search)) {
      var saved = null;
      try { saved = localStorage.getItem('gaddarLang'); } catch (e) {}
      if (saved === 'en' && location.pathname.indexOf('/en/') === -1) {
        location.replace('en/' + location.search + location.hash);
      }
    }
  }

  function loadRelease() {
    var api = 'https://api.github.com/repos/' + REPO + '/releases/latest';
    return fetch(api, { headers: { Accept: 'application/vnd.github+json' } })
      .then(function (r) { if (!r.ok) throw new Error('http ' + r.status); return r.json(); })
      .then(function (rel) {
        if (rel && rel.tag_name) {
          releaseState.version = String(rel.tag_name).replace(/^v/, '');
          releaseState.html = rel.html_url || null;
          releaseState.urls = {};
          (rel.assets || []).forEach(function (a) { releaseState.urls[a.name] = a.browser_download_url; });
        }
      })
      .catch(function () { /* fall back to FALLBACK_VERSION */ })
      .then(applyDownloads);
  }

  function boot() {
    document.documentElement.classList.add('js');
    initTabs();
    initCopy();
    initLang();
    var os = detectOS();
    // Let the release fetch and architecture detection race with a short cap;
    // tabs and hero button still update immediately from the fallback version.
    if (os) setActiveOS(os, false);
    else {
      var line = document.getElementById('detect-line');
      if (line) line.innerHTML = '<span class="dot" style="background:#8a8a99;box-shadow:none"></span><span>' + I18N.unknown + '</span>';
      // default tab so the guides are not empty before a choice
      var first = document.querySelector('[data-os-tab]');
      if (first) setActiveOS(first.getAttribute('data-os-tab'), false);
      currentOS = ''; currentAsset = '';
      updateHeroDownload();
    }
    Promise.race([
      arch(),
      new Promise(function (res) { setTimeout(function () { res(''); }, 350); })
    ]).then(function (a) {
      window.__gaddarArch = a || '';
      if (os) setActiveOS(os, false);
    });
    loadRelease();
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot);
  else boot();
})();
