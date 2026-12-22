// Windows x64 GUI bootstrap. No command shell, global Python or installer.
// Rebuild with the framework compiler as described in BUILD.txt.
using System;
using System.IO;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Threading;

[assembly: AssemblyTitle("TCP Video Streamer")]
[assembly: AssemblyProduct("TCP Video Streamer")]
[assembly: AssemblyFileVersion("3.0.3")]
[assembly: AssemblyVersion("3.0.3")]
[assembly: AssemblyInformationalVersion("3.0.3")]

internal static class Launcher {
    [DllImport("kernel32.dll", SetLastError=true)]
    private static extern bool SetDefaultDllDirectories(uint flags);
    [DllImport("kernel32.dll", CharSet=CharSet.Unicode, SetLastError=true)]
    private static extern IntPtr AddDllDirectory(string path);
    [DllImport("kernel32.dll", CharSet=CharSet.Unicode, SetLastError=true)]
    private static extern IntPtr LoadLibraryEx(string path, IntPtr reserved, uint flags);
    [DllImport("kernel32.dll", CharSet=CharSet.Ansi, ExactSpelling=true)]
    private static extern IntPtr GetProcAddress(IntPtr library, string name);
    [UnmanagedFunctionPointer(CallingConvention.Cdecl)]
    private delegate int MainFunction(int argc, IntPtr argv);

    private static int Fail(string message) {
        try {
            string logs = Path.Combine(AppDomain.CurrentDomain.BaseDirectory, "logs");
            Directory.CreateDirectory(logs);
            File.WriteAllText(Path.Combine(logs, "last-error.txt"),
                DateTime.Now.ToString("s") + " | Launcher" + Environment.NewLine +
                message + Environment.NewLine);
        } catch { /* The application folder may be read-only. Never start a fallback UI. */ }
        return 1;
    }

    [STAThread]
    private static int Main(string[] arguments) {
        try {
            // Stop duplicate GUI starts before loading the interpreter.
            // This separate, short startup path also covers missing runtime files.
            bool first;
            using (var gate = new Mutex(false, @"Local\TCP Video Streamer.Launcher", out first)) {
                if (!first) return 0;
                return Launch(arguments);
            }
        } catch (Exception ex) {
            return Fail(ex.Message);
        }
    }

    private static int Launch(string[] arguments) {
        string root = AppDomain.CurrentDomain.BaseDirectory;
        string runtime = Path.Combine(root, "_app", "runtime");
        string dll = Path.Combine(runtime, "python312.dll");
        string script = Path.Combine(root, "_app", "main.py");
        Directory.SetCurrentDirectory(root);
        if (!File.Exists(script) || !File.Exists(dll) ||
            !File.Exists(Path.Combine(runtime, "python312._pth")) ||
            !File.Exists(Path.Combine(runtime, "python312.zip")))
            throw new FileNotFoundException("Extract the entire viewer folder, including _app.");
        if (!SetDefaultDllDirectories(0xc00) || AddDllDirectory(runtime) == IntPtr.Zero)
            throw new InvalidOperationException("Could not initialize the bundled runtime.");
        Environment.SetEnvironmentVariable("PATH", runtime);
        IntPtr handle = LoadLibraryEx(dll, IntPtr.Zero, 0xd00);
        IntPtr symbol = handle == IntPtr.Zero ? IntPtr.Zero : GetProcAddress(handle, "Py_Main");
        if (symbol == IntPtr.Zero)
            throw new InvalidOperationException("Could not open the local Python library.");
        MainFunction run = (MainFunction)Marshal.GetDelegateForFunctionPointer(symbol, typeof(MainFunction));
        string[] options = { Assembly.GetExecutingAssembly().Location, "-I", "-B", "-u", script };
        int count = options.Length + arguments.Length;
        IntPtr argv = Marshal.AllocHGlobal((count+1)*IntPtr.Size);
        int used = 0;
        try {
            for (; used<count; used++) {
                string arg = used < options.Length ? options[used] : arguments[used-options.Length];
                Marshal.WriteIntPtr(argv, used*IntPtr.Size, Marshal.StringToHGlobalUni(arg));
            }
            Marshal.WriteIntPtr(argv, count*IntPtr.Size, IntPtr.Zero);
            int result = run(count, argv);
            if (result != 0 && result != 3)
                throw new InvalidOperationException("The viewer stopped. Run TCP_VS_debug.cmd for diagnostics.");
            return result;
        } finally {
            for (int j=0; j<used; j++)
                Marshal.FreeHGlobal(Marshal.ReadIntPtr(argv, j*IntPtr.Size));
            Marshal.FreeHGlobal(argv);
        }
    }
}
