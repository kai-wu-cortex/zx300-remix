import SwiftUI
import AppKit

enum Runtime {
    static let resources = Bundle.main.resourceURL!
    static var python: URL {
        #if arch(arm64)
        return resources.appendingPathComponent("runtime/python-arm64/bin/python3")
        #else
        return resources.appendingPathComponent("runtime/python-x86_64/bin/python3")
        #endif
    }
    static let adb = resources.appendingPathComponent("runtime/adb/adb")
    static func process(action: String, work: String, serial: String = "", stock: String = "", confirmed: Bool = false) -> Process {
        let installer = resources.appendingPathComponent("installer")
        let p = Process()
        p.executableURL = python
        p.arguments = ["-I", "-B", "-u", "-c", "import runpy,sys;sys.path.insert(0,sys.argv[1]);sys.argv=sys.argv[2:];runpy.run_path(sys.argv[0],run_name='__main__')", installer.path, installer.appendingPathComponent("macos_backend.py").path, action, "--adb", adb.path, "--work", work]
        if !serial.isEmpty { p.arguments! += ["--serial", serial] }
        if !stock.isEmpty { p.arguments! += ["--stock-backup", stock] }
        if confirmed { p.arguments!.append("--confirmed") }
        p.currentDirectoryURL = resources
        var environment = ProcessInfo.processInfo.environment
        environment["SSL_CERT_FILE"] = python.deletingLastPathComponent().deletingLastPathComponent().appendingPathComponent("lib/python3.14/site-packages/pip/_vendor/certifi/cacert.pem").path
        p.environment = environment
        return p
    }
}

final class InstallerModel: ObservableObject {
    static let shared = InstallerModel()
    @Published var page = "install"
    @Published var busy = false
    @Published var progress = 0.0
    @Published var phase = "准备连接播放器"
    @Published var deviceState = "unknown"
    @Published var model = "尚未检查设备"
    @Published var serial = ""
    @Published var detail = "连接 ZX300，开启 ADB 并关闭 USB 大容量存储，然后检查设备。"
    @Published var stockPath = UserDefaults.standard.string(forKey: "stockPath") ?? ""
    @Published var workPath = UserDefaults.standard.string(forKey: "workPath") ?? FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask)[0].appendingPathComponent("ZX300 Remix/Installer").path
    @Published var log = ""
    @Published var error = ""
    @Published var packageReady = false
    @Published var success = ""
    let preview = CommandLine.arguments.contains("--preview")
    private var task: Process?

    func selectFolder(stock: Bool) {
        let panel = NSOpenPanel()
        panel.canChooseDirectories = true; panel.canChooseFiles = false
        panel.allowsMultipleSelection = false; panel.canCreateDirectories = !stock
        panel.prompt = "选择文件夹"
        panel.message = stock ? "选择已保存的原厂备份。程序不能代替完整原厂备份。" : "选择保存下载、安装记录与恢复备份的工作目录。恢复时请选择原来的目录。"
        if panel.runModal() == .OK, let url = panel.url {
            if stock { stockPath = url.path; UserDefaults.standard.set(stockPath, forKey: "stockPath") }
            else { workPath = url.path; UserDefaults.standard.set(workPath, forKey: "workPath"); deviceState = "unknown"; serial = ""; model = "请重新检查设备"; packageReady = false }
        }
    }

    func revealWork() {
        try? FileManager.default.createDirectory(atPath: workPath, withIntermediateDirectories: true)
        NSWorkspace.shared.open(URL(fileURLWithPath: workPath))
    }

    func run(_ action: String, confirmed: Bool = false) {
        guard !busy else { return }
        if preview {
            error = "当前是界面预览，不会读取或修改播放器。请正常重新打开 App 使用安装功能。"
            return
        }
        guard FileManager.default.isExecutableFile(atPath: Runtime.python.path), FileManager.default.isExecutableFile(atPath: Runtime.adb.path) else {
            error = "内置运行环境缺失。请重新下载完整的 macOS App。"; return
        }
        busy = true; error = ""; success = ""; phase = "正在启动任务"; progress = 0
        let p = Runtime.process(action: action, work: workPath, serial: serial, stock: stockPath, confirmed: confirmed)
        let pipe = Pipe(); p.standardOutput = pipe; p.standardError = pipe
        task = p
        let work = workPath
        do { try p.run() }
        catch { self.error = error.localizedDescription; busy = false; task = nil; return }
        DispatchQueue.global(qos: .userInitiated).async {
            let logs = URL(fileURLWithPath: work).appendingPathComponent("logs")
            try? FileManager.default.createDirectory(at: logs, withIntermediateDirectories: true)
            let logURL = logs.appendingPathComponent("mac-\(Int(Date().timeIntervalSince1970))-\(UUID().uuidString.prefix(6)).log")
            FileManager.default.createFile(atPath: logURL.path, contents: nil, attributes: [.posixPermissions: 0o600])
            let file = try? FileHandle(forWritingTo: logURL)
            var buffer = Data()
            while true {
                let chunk = pipe.fileHandleForReading.availableData
                if chunk.isEmpty { break }
                try? file?.write(contentsOf: chunk)
                buffer.append(chunk)
                while let end = buffer.firstIndex(of: 10) {
                    let line = String(decoding: buffer.prefix(upTo: end), as: UTF8.self)
                    buffer.removeSubrange(...end)
                    DispatchQueue.main.async { self.consume(line) }
                }
            }
            if !buffer.isEmpty {
                let line = String(decoding: buffer, as: UTF8.self)
                DispatchQueue.main.async { self.consume(line) }
            }
            try? file?.close()
            p.waitUntilExit()
            let code = p.terminationStatus
            DispatchQueue.main.async {
                self.busy = false; self.task = nil
                if code != 0 {
                    if self.error.isEmpty { self.error = "任务已停止（退出码 \(code)）。请查看日志并保留工作目录。" }
                    self.phase = "已停止，保留记录以便恢复"
                    if action == "probe" { self.deviceState = "incompatible"; self.serial = "" }
                } else if action == "install" || action == "resume" || action == "rollback" { self.deviceState = "recovery" }
            }
        }
    }

    private func consume(_ line: String) {
        log += line + "\n"
        if log.count > 40000 { log = String(log.suffix(40000)) }
        guard let data = line.data(using: .utf8), let json = try? JSONSerialization.jsonObject(with: data) as? [String: Any], let kind = json["kind"] as? String else { return }
        switch kind {
        case "phase": phase = json["title"] as? String ?? phase; progress = json["progress"] as? Double ?? progress
        case "device":
            deviceState = json["state"] as? String ?? "unknown"
            model = (json["model"] as? String).flatMap { $0.isEmpty ? nil : $0 } ?? "等待 USB ADB"
            serial = json["serial"] as? String ?? ""
            detail = json["detail"] as? String ?? ""
        case "package": packageReady = true
        case "error": error = json["title"] as? String ?? "操作失败"
        case "complete": success = json["title"] as? String ?? "操作完成"
        default: break
        }
    }
}

final class AppDelegate: NSObject, NSApplicationDelegate {
    func applicationDidFinishLaunching(_ notification: Notification) {
        NSApp.setActivationPolicy(.regular)
        NSApp.activate(ignoringOtherApps: true)
    }
    func applicationShouldTerminate(_ sender: NSApplication) -> NSApplication.TerminateReply {
        if InstallerModel.shared.busy {
            let alert = NSAlert(); alert.messageText = "任务仍在进行"
            alert.informativeText = "请等待任务结束。写入时退出程序或断开 USB 会导致安装中断。"
            alert.addButton(withTitle: "继续等待"); alert.runModal(); return .terminateCancel
        }
        return .terminateNow
    }
    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool { true }
}

struct Panel<Content: View>: View {
    @ViewBuilder var content: Content
    var body: some View {
        VStack(alignment: .leading, spacing: 14) { content }
            .padding(20).frame(maxWidth: .infinity, alignment: .leading)
            .background(Color(nsColor: .controlBackgroundColor), in: RoundedRectangle(cornerRadius: 14))
            .overlay(RoundedRectangle(cornerRadius: 14).stroke(Color.primary.opacity(0.06)))
    }
}

struct InstallerView: View {
    @ObservedObject var m = InstallerModel.shared
    @State private var confirmation = ""
    let accent = Color(red: 0.13, green: 0.55, blue: 0.48)
    var body: some View {
        HStack(spacing: 0) {
            VStack(alignment: .leading, spacing: 24) {
                HStack(spacing: 12) {
                    Image(systemName: "hifispeaker.fill").font(.system(size: 26)).foregroundStyle(accent)
                    VStack(alignment: .leading, spacing: 3) { Text("ZX300").font(.title2.bold()); Text("REMIX INSTALLER").font(.system(size: 9, weight: .semibold)).tracking(1.4).foregroundStyle(.secondary) }
                }.padding(.top, 26)
                VStack(spacing: 7) {
                    nav("install", "安装", "arrow.down.circle")
                    nav("recovery", "备份与恢复", "clock.arrow.circlepath")
                    nav("logs", "运行日志", "terminal")
                }
                Spacer()
                VStack(alignment: .leading, spacing: 10) {
                    Label("macOS 原生安装器", systemImage: "desktopcomputer").font(.caption)
                    Text("内置 Python 与 ADB\n无需配置命令行环境").font(.caption).foregroundStyle(.secondary).lineSpacing(4)
                    Divider()
                    Text("0.4.1 · 安装流程修订").font(.caption2).foregroundStyle(.secondary)
                }.padding(.bottom, 20)
            }.padding(.horizontal, 22).frame(width: 190).background(Color(nsColor: .windowBackgroundColor))
            Divider()
            ScrollView {
                VStack(alignment: .leading, spacing: 18) {
                    header
                    if m.preview { notice("界面预览 · 不会读取或修改播放器", icon: "eye", color: accent) }
                    if !m.error.isEmpty { notice(m.error, icon: "exclamationmark.triangle", color: .orange) }
                    if !m.success.isEmpty { notice(m.success, icon: "checkmark.circle", color: accent) }
                    if m.page == "install" { installPage }
                    else if m.page == "recovery" { recoveryPage }
                    else { logPage }
                    if m.busy || m.progress > 0 {
                        Panel {
                            HStack { Text(m.phase).font(.subheadline.weight(.medium)); Spacer(); if m.busy { ProgressView().controlSize(.small) } }
                            ProgressView(value: m.progress).tint(accent)
                            Text("阶段进度 · 写入期间请保持 USB 连接").font(.caption).foregroundStyle(.secondary)
                        }
                    }
                    Text("本工具不替代完整原厂备份。首次引导及全新设备完整安装仍待实机验证。").font(.caption).foregroundStyle(.secondary)
                }.padding(30).frame(maxWidth: 900)
            }.background(Color(nsColor: .underPageBackgroundColor))
        }.frame(minWidth: 990, minHeight: 720)
        .tint(accent)
        .confirmationDialog(confirmation == "rollback" ? "恢复安装前的环境？" : "开始安装 Remix？", isPresented: Binding(get: { !confirmation.isEmpty }, set: { if !$0 { confirmation = "" } }), titleVisibility: .visible) {
            let action = confirmation
            Button(action == "rollback" ? "确认恢复" : "确认备份并安装", role: .destructive) { confirmation = ""; m.run(action, confirmed: true) }
            Button("取消", role: .cancel) { confirmation = "" }
        } message: {
            Text(confirmation == "rollback" ? "将核对同一设备的备份并恢复 Sony / Wampy 入口，然后重启。媒体与账号缓存保留。这不是恢复出厂固件。" : "请先暂停播放并确认已保存完整原厂备份。安装会修改播放器系统文件、保存双份入口备份并重启。请勿断开 USB。")
        }
    }

    private var header: some View {
        VStack(alignment: .leading, spacing: 7) {
            Text(m.page == "install" ? "安装 ZX300 Remix" : m.page == "recovery" ? "备份与恢复" : "安装日志")
                .font(.system(size: 27, weight: .bold))
            Text(m.page == "install" ? "保留 Sony 体验，安装音乐、视频与联网扩展。" : m.page == "recovery" ? "使用本次安装保存的记录与备份，检查或恢复播放器。" : "日志保存在所选工作目录，仅在你的电脑上留存。")
                .font(.subheadline).foregroundStyle(.secondary)
        }.padding(.bottom, 4)
    }

    private func nav(_ page: String, _ title: String, _ icon: String) -> some View {
        Button { m.page = page } label: {
            Label(title, systemImage: icon).font(.system(size: 14, weight: .medium)).frame(maxWidth: .infinity, alignment: .leading).padding(12)
                .background(m.page == page ? accent.opacity(0.13) : Color.clear, in: RoundedRectangle(cornerRadius: 9))
        }.buttonStyle(.plain)
    }
    private func notice(_ text: String, icon: String, color: Color) -> some View {
        Label(text, systemImage: icon).font(.callout).lineSpacing(3).padding(14).frame(maxWidth: .infinity, alignment: .leading)
            .background(color.opacity(0.10), in: RoundedRectangle(cornerRadius: 10))
    }
    private func folder(_ title: String, path: String, stock: Bool) -> some View {
        HStack(spacing: 14) {
            Image(systemName: stock ? "externaldrive.badge.checkmark" : "folder").font(.title2).foregroundStyle(accent)
            VStack(alignment: .leading, spacing: 5) {
                Text(title).font(.subheadline.weight(.semibold))
                Text(path.isEmpty ? "尚未选择" : path).font(.caption).foregroundStyle(.secondary).lineLimit(2).truncationMode(.middle).textSelection(.enabled)
            }
            Spacer(minLength: 12)
            Button("选择…") { m.selectFolder(stock: stock) }.disabled(m.busy)
        }
    }
    private var installPage: some View {
        VStack(spacing: 18) {
            Panel {
                HStack {
                    VStack(alignment: .leading, spacing: 5) {
                        Text("01   连接与检查").font(.caption.weight(.semibold)).foregroundStyle(.secondary)
                        Text(m.model).font(.title3.weight(.semibold))
                    }
                    Spacer()
                    Button("检查设备") { m.run("probe") }.disabled(m.busy)
                }
                Text(m.detail).font(.callout).foregroundStyle(.secondary).lineSpacing(4)
                if !m.serial.isEmpty { Text("USB · \(m.serial)").font(.caption.monospaced()).foregroundStyle(.secondary) }
                Divider()
                Text("首次使用要求：原厂系统安装 Wampy v1.14.1 并开启 USB ADB，无需 Walkman One。Mac 暂不能从无 Wampy/ADB 的大容量存储模式直接完成首次引导。")
                    .font(.caption).foregroundStyle(.secondary).lineSpacing(3)
                Link("查看首次引导说明 ↗", destination: URL(string: "https://github.com/kai-wu-cortex/zx300-remix/blob/codex/initial-release/docs/MACOS.md")!).font(.caption)
            }
            Panel {
                Text("02   备份与安装文件").font(.caption.weight(.semibold)).foregroundStyle(.secondary)
                folder("原厂备份", path: m.stockPath, stock: true)
                Divider()
                folder("下载、日志与恢复备份", path: m.workPath, stock: false)
                HStack {
                    Label(m.packageReady ? "安装包已校验" : "首次安装需要联网下载组件", systemImage: m.packageReady ? "checkmark.circle" : "arrow.down.circle").font(.caption).foregroundStyle(.secondary)
                    Spacer()
                    Button("准备安装包") { m.run("prepare") }.disabled(m.busy)
                }
            }
            HStack {
                VStack(alignment: .leading, spacing: 5) {
                    Text("03   备份 → 安装 → 重启检查").font(.subheadline.weight(.semibold))
                    Text("通过兼容检查后才能开始，不会覆盖已安装的 Remix。").font(.caption).foregroundStyle(.secondary)
                }
                Spacer()
                Button("安装 Remix") { confirmation = "install" }.buttonStyle(.borderedProminent).controlSize(.large)
                    .disabled(m.busy || m.deviceState != "ready" || m.stockPath.isEmpty)
            }.padding(.vertical, 4)
        }
    }
    private var recoveryPage: some View {
        VStack(spacing: 18) {
            Panel {
                folder("原安装工作目录", path: m.workPath, stock: false)
                Text("恢复必须使用原目录中的 mac-session.json 与 remix-backup。请先连接同一台播放器并检查设备。").font(.callout).foregroundStyle(.secondary)
                HStack { Button("检查设备") { m.run("probe") }; Button("在 Finder 打开") { m.revealWork() } }.disabled(m.busy)
                if !m.serial.isEmpty { Text("\(m.model) · \(m.serial)").font(.caption.monospaced()).foregroundStyle(.secondary) }
            }
            Panel {
                Label("检查已安装环境", systemImage: "checkmark.shield").font(.headline)
                Text("核对启动标记、运行服务和 Sony 显示组件，不重新写入固件。").font(.callout).foregroundStyle(.secondary)
                HStack {
                    Button("验证运行状态") { m.run("verify") }
                    Button("继续启动检查") { m.run("resume") }
                }.disabled(m.busy || m.serial.isEmpty)
            }
            Panel {
                Label("恢复到安装 Remix 之前", systemImage: "clock.arrow.circlepath").font(.headline)
                Text("校验电脑和播放器上的备份，恢复原入口并重启。保留媒体、账号与缓存；不会卸载 Wampy，也不会还原已有的第三方基础固件。").font(.callout).foregroundStyle(.secondary).lineSpacing(3)
                Button("检查备份并恢复…", role: .destructive) { confirmation = "rollback" }.disabled(m.busy || m.serial.isEmpty)
            }
        }
    }
    private var logPage: some View {
        VStack(alignment: .leading, spacing: 14) {
            HStack { Text("当前会话").font(.headline); Spacer(); Button("打开日志目录") { m.revealWork() } }
            ScrollView([.vertical, .horizontal]) {
                Text(m.log.isEmpty ? "任务开始后，运行日志会显示在这里。" : m.log).font(.system(size: 11, design: .monospaced)).textSelection(.enabled).frame(maxWidth: .infinity, alignment: .topLeading).padding(16)
            }.frame(minHeight: 420).background(Color(nsColor: .textBackgroundColor), in: RoundedRectangle(cornerRadius: 12))
            Text("日志可能包含设备标识与本地路径，分享前请检查。窗口仅显示最近内容，完整日志保存在工作目录。").font(.caption).foregroundStyle(.secondary)
        }
    }
}

@main struct ZX300InstallerApp: App {
    @NSApplicationDelegateAdaptor(AppDelegate.self) var delegate
    init() {
        if CommandLine.arguments.contains("--self-test") {
            let p = Runtime.process(action: "self-test", work: NSTemporaryDirectory())
            do { try p.run(); p.waitUntilExit(); exit(p.terminationStatus) }
            catch { fputs("Runtime test failed: \(error)\n", stderr); exit(1) }
        }
    }
    var body: some Scene {
        WindowGroup("ZX300 Remix 安装器") { InstallerView() }
            .defaultSize(width: 1060, height: 820)
            .commands { CommandGroup(replacing: .newItem) {} }
    }
}
