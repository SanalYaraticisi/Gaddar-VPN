import SwiftUI

/*
 * Gaddar for iPhone, iPad and Mac: one big Start/Stop, the status, a few
 * settings, and About. The work is done by the packet tunnel (Tunnel/), the
 * same engine the desktop and Android apps run.
 *
 * As in the Google Play copy: no ad blocking, no donation links, no update
 * check (the App Store updates it), and a rating is asked for only with
 * Apple's own prompt, at a good moment (RatingPrompt).
 */
@main
struct GaddarApp: App {
    @StateObject private var controller = TunnelController()

    init() {
        RatingStore().noteLaunch()
        #if DEBUG
        // Screenshots of the screens (a debug build only): an own server as
        // if saved (-GaddarOwnServer <link>).
        if let link = UserDefaults.standard.string(forKey: "GaddarOwnServer") {
            let store = SettingsStore()
            var s = store.load()
            s.ownServer = link
            store.save(s)
        }
        #endif
    }

    // The accent chosen in Settings: the whole app follows it at once.
    @AppStorage(Accent.key) private var accent = Accent.defaultId
    @AppStorage(Accent.followKey) private var accentFollows = false
    @AppStorage(Logos.key) private var logo = "classic"
    @AppStorage(Look.key) private var look = "system"

    var body: some Scene {
        #if os(macOS)
        // The desktop app's window (electron/main.js, launch.js windowSize):
        // the wide design at first, any size after, the size kept. The id is
        // new with it, so a size kept from the narrow window does not hide it.
        Window("Gaddar", id: "gaddar-window-3") {
            root.frame(minHeight: 532, maxHeight: .infinity)
        }
        .defaultSize(width: 1180, height: 760)
        .windowResizability(.contentMinSize)
        #else
        WindowGroup {
            root
        }
        #endif
    }

    private var root: some View {
        screen
            .environmentObject(controller)
            // Light or dark: the system's, or the one picked in Settings (Look).
            .onAppear { Look.apply(look) }
            .onChange(of: look) { v in Look.apply(v) }
            .tint(Accent.color(Accent.effective(accent, follows: accentFollows, logo: logo)))
            .task {
                #if os(macOS)
                // The logo chosen in Settings, on the Dock (it forgets it when the app quits).
                Logos.apply()
                #endif
                await controller.load()
                // The remote settings, every six hours while the app is open
                // (RemoteConfig): a new one restarts protection with it.
                Task {
                    while !Task.isCancelled {
                        if await RemoteConfig.refreshIfDue(log: { SharedLog(name: "app.log").write($0) }) { await controller.remoteChanged() }
                        try? await Task.sleep(nanoseconds: 3600 * 1_000_000_000)
                    }
                }
                #if DEBUG
                // A test on a Mac (a debug build only): protection started at
                // launch (-GaddarStart YES), or stopped (-GaddarStop YES), no click needed.
                if UserDefaults.standard.bool(forKey: "GaddarStart") { await controller.start() }
                if UserDefaults.standard.bool(forKey: "GaddarStop") { await controller.stop() }
                #endif
            }
    }

    /* The main screen; in a debug build, -GaddarScreen settings|about|report opens
     * that one instead, for screenshots. */
    @ViewBuilder private var screen: some View {
        #if DEBUG
        switch UserDefaults.standard.string(forKey: "GaddarScreen") {
        case "settings": NavigationStack { SettingsView() }
        case "about": NavigationStack { AboutView() }
        case "report": NavigationStack { ReportView(watch: NetworkWatch()).pageWidth().onPage() }
        default: ContentView()
        }
        #else
        ContentView()
        #endif
    }
}
