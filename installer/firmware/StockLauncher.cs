using System;
using System.IO;
using System.IO.Compression;
using System.Reflection;
using System.Security.Cryptography;
using System.Diagnostics;
using System.Text;

// Built from locally verified public runtime/payload bytes. This is a Remix
// executable, not a Sony-signed updater and a target-bound, multi-stage stock first installer.
class FirmwareLauncher {
    static string LogPath;
    static readonly object OutputLock = new object();
    static void LogLine(string value, bool error) {
        lock(OutputLock) {
            File.AppendAllText(LogPath, value + Environment.NewLine, new UTF8Encoding(false));
            if(error) Console.Error.WriteLine(value); else Console.WriteLine(value);
        }
    }
    const string PayloadHash = "PAYLOAD_SHA256";
    const string PackageId = "PACKAGE_ID";
    static string Quote(string s) {
        if (s.IndexOf('"') >= 0 || s.IndexOf('\r') >= 0 || s.IndexOf('\n') >= 0)
            throw new Exception("Invalid command argument");
        return "\"" + s + "\"";
    }
    static int Main(string[] args) {
        Console.OutputEncoding = new UTF8Encoding(false);
        try {
            foreach (string arg in args)
                if (arg != "--check-package" && arg != "--preflight" && arg != "--apply" && arg != "--resume" && arg != "--status" && arg != "--skip-system-backup")
                    throw new Exception("Supported: --check-package | --preflight | --apply --skip-system-backup | --resume --skip-system-backup | --status");
            string home = Path.GetDirectoryName(Assembly.GetExecutingAssembly().Location);
            string runtime = Path.Combine(home, "runtime-" + Guid.NewGuid().ToString("N"));
            string work = Path.Combine(home, "first-transaction-" + PackageId);
            LogPath = Path.Combine(home, "first-" + PackageId + "-" + Guid.NewGuid().ToString("N") + ".log");
            using (Stream resource = Assembly.GetExecutingAssembly().GetManifestResourceStream("payload.zip")) {
                if (resource == null) throw new Exception("Missing embedded bundle");
                using (SHA256 hash = SHA256.Create()) {
                    string actual = BitConverter.ToString(hash.ComputeHash(resource)).Replace("-", "").ToLowerInvariant();
                    if (actual != PayloadHash) throw new Exception("Embedded bundle checksum mismatch");
                }
                resource.Position = 0;
                Directory.CreateDirectory(runtime);
                string prefix = Path.GetFullPath(runtime) + Path.DirectorySeparatorChar;
                using (ZipArchive archive = new ZipArchive(resource, ZipArchiveMode.Read)) {
                    long total = 0;
                    foreach (ZipArchiveEntry entry in archive.Entries) {
                        total += entry.Length;
                        if (total > 1024L * 1024 * 1024 || entry.Length > 512L * 1024 * 1024)
                            throw new Exception("Bundle exceeds extraction limit");
                        string target = Path.GetFullPath(Path.Combine(runtime, entry.FullName));
                        if (!target.StartsWith(prefix, StringComparison.OrdinalIgnoreCase))
                            throw new Exception("Unsafe embedded path");
                        if (entry.FullName.EndsWith("/")) { Directory.CreateDirectory(target); continue; }
                        Directory.CreateDirectory(Path.GetDirectoryName(target));
                        using (Stream input = entry.Open())
                        using (FileStream output = new FileStream(target, FileMode.CreateNew, FileAccess.Write)) {
                            input.CopyTo(output, 65536);
                        }
                    }
                }
            }
            string options = args.Length == 0 ? " --preflight" : " " + String.Join(" ", args);
            ProcessStartInfo start = new ProcessStartInfo();
            start.FileName = Path.Combine(runtime, "runtime/python/python.exe");
            start.Arguments = "-I -X utf8 " + Quote(Path.Combine(runtime, "installer/firmware/stock_host.py")) + " --work " + Quote(work) + options;
            start.WorkingDirectory = runtime;
            start.UseShellExecute = false;
            start.CreateNoWindow = true;
            start.RedirectStandardOutput = true;
            start.RedirectStandardError = true;
            Console.WriteLine("Remix stock-first installer: checked Sony recovery bootstrap, complete payload, one activation reboot.");
            Console.WriteLine("Local transaction: " + work);
            using (Process child = new Process()) {
                child.StartInfo = start;
                child.OutputDataReceived += (s,e) => { if (e.Data != null) LogLine(e.Data, false); };
                child.ErrorDataReceived += (s,e) => { if (e.Data != null) LogLine(e.Data, true); };
                child.Start(); child.BeginOutputReadLine(); child.BeginErrorReadLine();
                child.WaitForExit(); return child.ExitCode;
            }
        } catch (Exception ex) { Console.Error.WriteLine("STOPPED: " + ex.Message); return 2; }
    }
}
