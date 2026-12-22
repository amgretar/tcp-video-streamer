# TCP Video Streamer 3.0.3 | Programmer's guide

**Official release for Windows x64 · Build 3.0.3 · 21 December 2026**

The most useful question to ask when reading this program is **which picture is being displayed?** USB normally takes its camera picture from a native HEVC stream. If the preferred USB display fails, Diagnostics can temporarily show the complete shared picture over USB. With hybrid OSD enabled, the viewer uses a second image to locate the lettering and draws it over that native picture. On Wi-Fi, the entire shared image becomes the picture. That decision determines which socket, parser and decoder to inspect, which pixels appear in a recording and what the timing numbers can tell you.

This guide follows Windows build 3.0.3. If starting from an archive, extract it in full. The **release root** is the `TCP Video Streamer 3.0.3` folder containing `TCP Video Streamer.exe`. Keep `LUTs` beside the EXE. Run commands there unless stated otherwise. Source paths start in `_app` unless they name a launcher or another root file. For operation alone, start with `quickstart.md` in the same release.

> **Wifi streaming has high latency.**  
> **Do not use for FPV flying.**

The first ordinary Wi-Fi display submission starts a five-second interval for these two lines. An [unverified recovery preview](#tcpv-wifi-preview) carries its own persistent warning in Diagnostics. Both warnings stay out of recordings.

## Find the right chapter

| Question | Start here |
|---|---|
| What changed when I saved a different source? | [Profiles and settings migration](#tcpv-profiles), then [the display loop](#tcpv-7) |
| The goggles replied. Why is there no picture? | [Wi-Fi reception](#tcpv-wifi) and [troubleshooting](#tcpv-12) |
| Why does the OSD setting say Wi-Fi on the goggles even when the PC uses USB? | [Hybrid image extraction](#tcpv-hybrid) |
| Why does the USB OSD say **Unverified** or **Check image**? | [Recovering USB symbols during a late join](#tcpv-usb-preview) |
| Why is there a full picture with flight information when USB OSD is off? | [Automatic USB fallback](#tcpv-fallback) |
| Why did the OSD disappear when I resized the viewer? | [Overlay recovery](#tcpv-hybrid) and [USB overlay checks](#tcpv-12-osd) |
| How do I use a color lookup table or bypass an effect? | [Image controls](#tcpv-profiles), [color lookup](#tcpv-color-lut) and [troubleshooting](#tcpv-12-settings) |
| How do I straighten the corners or fit a 4:3 camera picture to a square screen? | [Image settings](#tcpv-profiles) and [display geometry](#tcpv-framing) |
| Why does the warning return after reconnecting but stay on the same timer in Raw? | [The warning clock](#tcpv-warning) |
| Does an extra 20 ms come from the camera, the decoder or the display? | [Latency measurements](#tcpv-10) and [offline experiments](#tcpv-11) |
| How do I change one component and check my work? | [Rebuilding](#tcpv-13) and [source index](#tcpv-14) |

<a id="tcpv-contents"></a>

### Contents

| Chapter | What you will learn |
|---:|---|
| 1 | [Your first picture and the languages behind it](#tcpv-1) |
| 2 | [Follow one picture through the program](#tcpv-2) |
| 3 | [From double-click to a running process](#tcpv-3) |
| 4 | [Receiving video over TCP](#tcpv-4) |
| 4A | [Wi-Fi Liveview from the first datagram to a picture](#tcpv-wifi) |
| 5 | [Finding pictures in a byte stream](#tcpv-5) |
| 6 | [Queues, decoding and picture ownership](#tcpv-6) |
| 7 | [The window, shortcuts and Raw mode](#tcpv-7) |
| 8 | [From Python to the graphics card](#tcpv-8) |
| 8A | [Hybrid OSD over USB](#tcpv-hybrid) |
| 8B | [Automatic USB fallback](#tcpv-fallback) |
| 9 | [Recording without re-encoding](#tcpv-9) |
| 10 | [Reading the logs and measuring delay](#tcpv-10) |
| 11 | [Experiments you can run without a drone](#tcpv-11) |
| 12 | [Troubleshooting by finding the last successful step](#tcpv-12) |
| 13 | [Changing the code and rebuilding the native component](#tcpv-13) |
| 14 | [Source index for 3.0.3](#tcpv-14) |
| 15 | [Glossary and further reading](#tcpv-15) |

### What the evidence covers

Use the [source index](#tcpv-14) for this Windows build. The chapters below include software experiments, earlier development checks and measurements with specific hardware. A simulated sender can exercise a dropped fragment or a midstream join. A bench test with the goggles is still needed to measure actual recovery time, radio delay and display latency.

<a id="tcpv-1"></a>

## 1. Your first picture and the languages behind it

### Three profiles and four primary viewing choices

A **profile** selects the primary input. **OSD** stands for on-screen display. It is a switch within the USB profile. **Raw** and **Diagnostics** describe how the viewer presents the selected input. The Space key changes presentation while keeping the connection. It never selects a radio or a different video codec.

| Properties selection | Primary data sent to the decoder | Additional input | What V records in Diagnostics |
|---|---|---|---|
| Visor Native USB, OSD off | HEVC over TCP, normally `192.168.60.2:9100` | None | Native HEVC |
| Visor Native USB, OSD on | The same native HEVC | H.264 from the same goggles IP, UDP `9003` over USB | Native HEVC without the extracted graphics |
| DJI Standard Wi-Fi | Shared H.264 over UDP, normally `192.168.2.1:9003` | None | Shared H.264 with whatever the goggles drew |
| Custom TCP | Annex B HEVC from the configured host and TCP port | None | The HEVC supplied by that server |

Both USB rows can enter [automatic UDP fallback](#tcpv-fallback) in Diagnostics. The shared image may contain the goggles' own OSD. USB recording stays native-only.

A new installation starts on Visor Native USB with OSD off. The default Custom TCP address and port happen to equal the native defaults. The two profiles have independent settings and different handling of damaged images in Raw. The Wi-Fi warning follows the DJI Standard Wi-Fi profile. The viewer does not inspect the Windows network adapter to infer whether a custom TCP server uses a wireless route.

### A first pass without a connection

Open the extracted folder in Explorer, type `powershell` in the address bar and press Enter. Close any running copy of the viewer before checking its command line.

```powershell
& ".\TCP_VS_debug.cmd" --version
& ".\TCP_VS_debug.cmd" --help
(Get-Item -LiteralPath ".\TCP Video Streamer.exe").VersionInfo.FileVersion
```

Expect `TCP Video Streamer 3.0.3`, the usage text and `3.0.3`. The commands return before creating a viewer window. A silent exit can mean another viewer owns the Windows session. The ampersand runs a quoted command. The leading `.\` means the current folder.

Check the interpreter and packages without opening a decoder.

```powershell
@'
import sys, av, pygame, paths
print(paths.TITLE)
print(sys.version.split()[0], av.__version__, pygame.version.ver)
'@ | & ".\_app\runtime\python.exe" -I -B -u -
```

Look for Python 3.12.10, PyAV 16.1.0 and pygame-ce 2.5.6. The first live frame also needs Direct3D 11 video processing and hardware decoding of the selected primary format. A PC that can display native HEVC but cannot decode H.264 on the GPU may still handle hybrid USB, since the auxiliary H.264 decoder runs on the CPU.

Launch the EXE without an active video source. The [waiting screen](#tcpv-7) shows the gold dragon and the connection status. Resize the window and check that the whole dragon remains visible. Press **P** to check the selected source, then **Esc** to dismiss Properties. With the viewer waiting for its first picture, the window title omits the mode name. The first displayed picture replaces the dragon.

### Start with a known picture

1. **USB baseline.** Connect the powered Goggles 3 with a data cable. Enable Visor Native Video Output. Close other video clients. Open the EXE, press **P**, select **Visor Native USB**, leave **OSD** off and click **Save**. Start the disarmed air unit with the viewer already waiting for the initial stream settings.
2. **Compare the overlay.** On the goggles enable **Share Liveview to Mobile Device via Wi-Fi** and **Camera View Recording**. Leave Windows on its current network. In Properties switch **OSD** on and save. The moving scene should continue while the overlay appears. Compare several values with the goggles. If either USB warning says the OSD is unverified, follow the [late-join check](#tcpv-usb-preview).
3. **Try wireless separately.** Close competing phone viewers. Join the goggles' network in Windows. Ethernet can stay connected. Switch Properties to **DJI Standard Wi-Fi** and save. Check the picture and its warning. A healthy Wi-Fi connection should survive **R**. Press **K**, wait for **Disconnected**, then press **R** to check startup on a new connection.
4. **Observe the program.** In Diagnostics, **I** switches detail on and off. **Space** enters Raw when a recent picture is available. Press it again to return. **L** starts a log. Press **L** again after several seconds and inspect the new archive in `logs`. **Q** closes the viewer from Diagnostics. These are the default bindings.

If you have no goggles connected, go straight to [chapter 11](#tcpv-11). You can inspect the packet parser, settings migration, overlay age and warning timer without starting a live viewer.

### Which language does what?

Start in Python. It handles connection attempts, data boundaries, worker threads, hotkeys and most decisions about what to show. When you find a call that returns a pointer or a drawing command, follow it into the next layer.

| Layer | File or entry | A useful question to ask |
|---|---|---|
| C# and .NET Framework 4.x | `native/Launcher.cs` → `TCP Video Streamer.exe` | Which Python library and script are loaded when I double-click? |
| Windows batch | `TCP_VS_debug.cmd` | Which arguments does the console launch pass to the interpreter? |
| Python 3.12 | `main.py`, `receiver.py`, `gpu_view.py` and peers | Which worker owns this picture, and is it still current? |
| C-compatible interface | `gpu_native.py` and the exported functions in `native/bridge.cpp` | Do the calling convention, sizes and ownership agree? |
| C++17 | `native/bridge.cpp` and `native/renderer.cpp` → `native/videogpu.dll` | Who owns a decoded texture and which buffer will appear on screen? |
| HLSL | `native/overlay.hlsl` and `native/framing.hlsl` | How do the viewer and its shaders keep the color lookup and adjustments separate from the extracted digits? |

A **source file** contains instructions a programmer can read and edit. A **library** supplies functions to a program. Changing a Python module takes effect on the next fresh launch. Rebuild the compiled EXE for a change to the C# launcher. Changing the C++ code requires rebuilding the native DLL and checking compatibility with the overlay code. The viewer first checks the precompiled programs in `native/overlay.cso` and `native/framing.cso` for the hybrid overlay and image adjustments respectively. Both sets of programs are cached for the process.

### How the parts work together

`Display.present()` calls `self.api.call("show", self.handle)` in Python. That wrapper looks up `ft_show` in the loaded DLL. The argument is a small handle that identifies state already held by native code. The C++ side submits work to Windows. Returning to Python tells the viewer whether the submission succeeded. The monitor still has to scan out the image.

- **CPython** executes the Python modules. **PyAV** exposes FFmpeg packets, codec contexts, containers and frames. The bundled FFmpeg libraries also serve the native decoder.
- **pygame-ce** supplies window events, keyboard handling, fonts and small drawing surfaces via SDL. The primary decoded picture stays on the graphics device during playback.
- **D3D11VA**, the Direct3D 11 video processor and **DXGI** handle hardware decoding, conversion and presentation. Additional GPU passes register the slower shared image and blend its extracted graphics.
- **PowerShell** is a convenient place to run examples. End users can start directly from Explorer.

### What does one extra copy cost?

A 1440 × 1080 picture has 1,555,200 pixels. At four bytes per pixel, one full copy per picture at 100 fps would move about **622 MB/s** of pixel data. For comparison, a compressed stream averaging 56 Mb/s carries about 7 MB/s. The lowercase b means bits. The uppercase B means bytes.

The four-byte example illustrates the scale. The native decoder typically produces a video texture such as NV12. Python normally handles a reference to that resource. A 640 × 52 diagnostic strip takes at most 133,120 bytes. Hybrid adds a separate expense. A 1920 × 1080 BGRA image takes 8,294,400 bytes before row padding. Uploading 50 distinct images per second would mean about **415 MB/s** in that direction. These are estimates of data moved. Time each stage separately to measure latency. See [8A](#tcpv-hybrid) for how repeated uploads are avoided.

[Contents](#tcpv-contents)  ·  [Next — 2. Follow one picture through the program](#tcpv-2)

<a id="tcpv-2"></a>

## 2. Follow one picture through the program

### Reading the examples

Short Python fragments illustrate a section of the source and can depend on nearby variables. Full PowerShell exercises include the imports they need. A PowerShell block beginning with `@'` sends several lines of Python to the bundled interpreter through standard input. Paste the entire block, including its closing line.

### A few Python ideas you will see immediately

| When you see | Read it as |
|---|---|
| `from receiver import Receiver` | Open the module named `receiver.py` and make its `Receiver` class available here. |
| `r = Receiver(o)` | Construct one receiver object using the settings in `o`. A class describes a kind of object. An instance is one actual object. |
| `r.start()` | Call a function attached to the receiver. Such a function is a method. Inside it, `self` refers to this receiver. |
| `r.native_decoder = api.decoder` | Save a function on the receiver for later. The decoder worker will call it using `self.native_decoder(avc=self.wifi)`. Parentheses mean “call it now.” |
| `if not pair: continue` | When there is no useful result, skip the rest of this loop iteration and try again. |
| `tag, surface = pair` | Unpack two items. One describes the picture’s timing. The other refers to the picture itself. |
| `with self.lock:` | Take a lock for a short operation and release it when leaving the block, including when an exception occurs. |
| `try: ... finally: ...` | Run the cleanup block on every exit from the protected block. This matters when an early return or a dropped frame still owns a texture. |
| `None`, `True` and `False` | The absence of a value and the two Boolean answers. In a queue, `None` can deliberately mark an instruction such as “finish the current clip.” |
| `b"\x00"` and `bytes` | A binary literal containing one zero byte, and the type of a binary string. HEVC and H.264 data can contain zeros throughout, so the code passes explicit lengths. |

Indentation is part of Python syntax. A line indented under an `if` runs only when that condition is true. To understand a long method, first read only the lines at its shallowest indentation. Then expand one branch at a time.

### Where the two codecs meet

`Receiver.source` selects a TCP reader or the Wi-Fi loop. Both deliver compressed `AccessUnit` objects to `Receiver.push`. Hybrid USB runs the auxiliary receiver continuously. With OSD off the fallback controller can start one temporarily after a native outage. It has its own pair of workers, so receiving an auxiliary packet never directly fills the primary picture queue.

```mermaid
flowchart TD
    T["Native USB or Custom TCP"] --> H["Frame HEVC pictures"]
    W["DJI Standard Wi-Fi"] --> A["Reassemble and parse H.264"]
    H --> Q["Primary access units"]
    A --> Q
    Q --> V["Optional compressed recording"]
    Q --> G["Hardware decoder"]
    G --> L["Latest primary texture"]
    U["USB hybrid or fallback"] --> S["Decode shared H.264 on CPU"]
    S --> M["Extract symbols on GPU"]
    L --> M
    L --> P["Prepare picture with optional Diagnostics image adjustments"]
    M --> P
    P --> D["Add viewer text and present"]
    S -->|"USB fallback"| B["Draw full image and warning in software"]
```

Read the two arrows into **Primary access units** as alternatives. Only the hybrid case takes the extra branch through **Extract symbols on GPU**. If that branch has no fresh data, the native picture can still reach the screen. Recording takes a copy of compressed input before any display processing.

| Owner | Responsibility |
|---|---|
| Main thread | Handles keys, takes a picture, prepares and submits it, and updates the log. |
| Primary reader | Owns either the TCP socket and HEVC parser or the Wi-Fi session and H.264 parser. Hands pictures to the recorder and the decode queue. |
| Primary decoder | Tracks picture dependencies and input IDs. Replaces a waiting texture when a newer one is ready. |
| USB auxiliary reader and decoder | Handle UDP acknowledgments and software decoding independently for hybrid OSD or a temporary USB fallback. |
| Recorder worker | Writes compressed video and finishes the container when requested. |
| Archive and header workers | Package closed logs and persist validated HEVC header sets in the background. |

The GPU and driver also schedule work. Moving an operation to another thread can isolate a slow write, but locks, wakeups and CPU contention still cost time.

### Three TCP pictures and a busy monitor

Suppose the decoder has a good reference picture and the next three incoming pictures are A, B and C. The monitor is busy while the decoder works.

1. A single `recv` may contain the end of A and the start of B. The source thread timestamps the read. `AnnexB.feed` recognizes a boundary and emits A as an `AccessUnit`.
2. `Receiver.push` gives A a positive diagnostic ID, say 501, and stores timing facts in a `Stamp`. It places the compressed bytes and stamp in `q`.
3. The decode thread submits A with the ID. The native decoder eventually returns a texture carrying that ID. The thread can now match the texture with the correct stamp, even if a later input was needed before A appeared.
4. The thread places A in `latest`. The main thread has not collected A when B becomes ready. B replaces A, which releases the viewer’s reference to A. The decoder keeps whatever references it still needs internally.
5. The main thread collects B. While it asks the video processor to scale B, C can become the next waiting picture. A newer arrival cannot change which object the main thread already owns.
6. Even if the display rejects B as busy, the code closes B’s texture in a `finally` block. The next pass can try C. An accepted submission marks the end of the local timing measurement. Physical display comes later.

**Why two kinds of storage?** Imagine B contains the instruction “move part of A to the right.” Deleting A before decoding B could make B undecodable. Once B is reconstructed, omitting A from the monitor is usually fine. This is why `q` is an ordered queue while `latest` holds at most one waiting decoded picture.

The nominal period of a 100 fps source is 10 ms. A 60 Hz monitor starts a refresh roughly every 16.67 ms. If the source supplies 100 unique pictures in one second, a conventional 60 Hz full-frame view cannot give all 100 their own refresh. Skipped screen submissions therefore require interpretation. Compare them with decoder errors and queue growth before blaming packet loss.

### Four objects worth recognizing

| Object | What it contains | Typical lifetime |
|---|---|---|
| `AccessUnit` in `hevc.py` | Compressed bytes, codec, available headers, slice metadata and times. | Through decoding and, if recording, possibly until a later write. |
| `Stamp` in `receiver.py` | A diagnostic ID, session number, flags and timestamps. | From the diagnostic queue to a displayed or skipped timing row. |
| `Texture` in `gpu_native.py` | A native frame handle, returned token, dimensions and corruption flag. | Until the main thread finishes with it or a newer texture supersedes it. |
| `Log` in `telemetry.py` | Rolling status in memory, optional open CSV writers and archive jobs. | One viewer run, possibly many separate L-on/L-off intervals. |

Raw reuses the socket, parser, decoder and graphics device. For its normal fast path it bypasses `Stamp` creation and uses the negative arrival time as a decoder token. This lets the display reject an old picture without running the diagnostic statistics machinery.

### Change one fact in that example

Imagine A, B and C now arrive through Wi-Fi. The first stage must put the fragments of A back in order, then the FFmpeg H.264 parser decides where A ends. Those two steps can complete at different times. Once A reaches `Receiver.push`, the same queue, decoder worker and latest-picture logic apply. The decoder was created with `avc=True`. If it reports damage on A, the Wi-Fi path can release A before it becomes a display candidate.

There are three identifiers worth keeping separate when you debug this example.

| Identifier | Scope | What changes it |
|---|---|---|
| `r.radio` | One wireless connection attempt, represented by a Python `Session` object | A new call to `wifi_liveview.run_link` |
| `r.session` | Current primary decoding session | `Receiver.begin`, including recovery from a full queue on an existing link |
| `Stamp.idx` | One primary input in Diagnostics | The next input counted by `Receiver.push` |

Queue overflow recovery can change the second value while preserving the first. Retiring a failed USB decoder can preserve both the TCP connection and its session number. This is why the Wi-Fi warning uses the identity of the wireless connection. The application can restart a decoder without telling the viewer that a different radio connection has started.

[Contents](#tcpv-contents)  ·  [Next — 3. From double-click to a running process](#tcpv-3)

<a id="tcpv-3"></a>

## 3. From double-click to a running process

### The two entrances

A double-click on `TCP Video Streamer.exe` and a command in `TCP_VS_debug.cmd` both lead to `_app/main.py`. The first route hosts Python in a Windows GUI process. The second starts a child process with a console where you can read startup messages. If you are comparing copies of the viewer, check the EXE's **File version** in Windows Properties. The build described here is `3.0.3`. Its product version is `3.0.3`.

Begin in `_app/native/Launcher.cs`. The C# method `Main` opens a named Windows mutex and checks whether it just created that object. A previous instance causes an immediate return. Otherwise `Launch` resolves the release directory from `AppDomain.CurrentDomain.BaseDirectory` and changes to it. This is why the start directory of an Explorer shortcut has no bearing on where the program looks for Python.

Follow the handoff to the interpreter.

1. Verify that `_app/main.py`, `python312.dll`, `python312._pth` and `python312.zip` are present in their expected locations. The last three live under `_app/runtime`.
2. Set the process DLL search directories and `PATH`, load the bundled `python312.dll` by its full path and look up `Py_Main`. A managed delegate turns that function pointer into a callable function.
3. Allocate an array of pointers to UTF-16 strings. The arguments are the EXE path, `-I`, `-B`, `-u`, the full path to `main.py` and the arguments supplied by the user. A null pointer follows the final argument.
4. Call the delegate. Its return value is the interpreter exit code. The `finally` block frees the allocated strings and pointer array, including on failure.

For the console route, read `TCP_VS_debug.cmd` from top to bottom.

| Line or fragment | Interpretation |
|---|---|
| `setlocal EnableExtensions DisableDelayedExpansion` | Scope environment changes to the script and preserve literal exclamation marks in paths. |
| `pushd "%~dp0"` | Switch to the drive and directory of the script, even when called from another directory. |
| `set "PATH=%CD%\_app\runtime"` | Use the local runtime for this invocation. |
| `if not exist ... goto missing` | Check for the interpreter, import configuration, standard library archive, main script and `native/videogpu.dll`. |
| `".\_app\runtime\python.exe" -I -B -u ".\_app\main.py" %*` | Run the same Python entry point with the supplied arguments. |
| `popd` and `exit /b` | Restore the previous working directory and return a status to the caller. |

The switches request an isolated interpreter, suppress bytecode writes and keep output unbuffered. The packaged `_app/runtime/python312._pth` supplies the import roots. Its entries refer to `python312.zip`, `DLLs`, `..\packages` and `..`, relative to the runtime. The final entry makes the application modules importable, even from another working directory.

### The entry point and its arguments

Read `main.py` from its final guard, `if __name__ == "__main__"`. Importing the module runs its initialization and defines the functions. Executing it also calls `start_viewer()`. Before importing the viewer it sets `SDL_FRAMEBUFFER_ACCELERATION` to `0` so the idle software screen can coexist with native presentation. After the single-viewer check, Python evaluates `options()` before calling `run_gpu`. Help and version requests can exit at this point.

**Choose the primary source first.** With no source option, the program uses the saved selection. A fresh copy starts on Visor Native USB with OSD and image adjustments off, live details on and the factory shortcuts. The three entries in `preferences.MODES` describe the three possible values of `opts.source` after parsing.

| Profile | Primary input | Factory address and remote port | How the viewer handles OSD |
|---|---|---|---|
| `usb` · Visor Native USB | Native HEVC over TCP | `192.168.60.2`, TCP `9100` | Optional hybrid graphics from a second USB feed on the same host, UDP `9003`. |
| `wifi` · DJI Standard Wi-Fi | Shared H.264 over UDP | `192.168.2.1`, UDP `9003` | The whole shared picture is the video, including any graphics the goggles supply. |
| `tcp` · Custom TCP | Annex B HEVC over TCP | `192.168.60.2`, TCP `9100` | The viewer displays the supplied picture and starts no USB overlay receiver. |

USB and Custom TCP have independent settings even when their addresses match. Wi-Fi uses an editable primary UDP port, normally `9003`. Join the goggles’ network in Windows for that profile. The viewer pins its wireless socket to a matching Wi-Fi interface on each attempt. Ethernet can stay connected. The USB shared feed uses the fixed remote port `OSD_PORT` (`9003`) and local port `12346`. For hybrid OSD and USB fallback, enable **Share Liveview to Mobile Device via Wi-Fi** and **Camera View Recording** on the goggles. Both feeds travel over USB and Windows can stay on its usual network.

**USB fallback is automatic with OSD on or off.** After two seconds without usable native pictures, or if hybrid rendering persistently fails, Diagnostics can show the full shared H.264 picture. If the shared feed is unavailable, any working native picture continues. Fallback leaves `opts.source` set to `usb`, preserves the OSD choice and keeps recordings native-only. The viewer leaves Raw, displays a five-second warning on the first fallback picture of each connection and retries native video automatically. [Chapter 8B](#tcpv-fallback) follows this display path.

**Use one source selector per launch.** The parser puts these choices in a mutually exclusive group.

| Selector | Effective selection |
|---|---|
| `--source usb` | Visor Native USB with its remembered OSD setting. |
| `--source wifi` | DJI Standard Wi-Fi with its saved address, UDP port and buffer. |
| `--source tcp` | Custom TCP with its own saved endpoint and buffer. |
| `--native` | Force Visor Native USB with OSD off. |
| `--osd` or `--hybrid` | Force Visor Native USB with hybrid OSD on. |
| `--source osd` or `--source hybrid` | Compatibility spellings for the same USB hybrid selection. The help text lists the three current profiles. |

`--native` disables the hybrid overlay for this launch. Saved image adjustments still apply in Diagnostics. Raw always bypasses them. The automatic fallback can still show any graphics already present in the shared picture. The word `native` is an internal value used while processing this flag. Passing `--source native` fails argument validation.

| Other argument | Meaning and default |
|---|---|
| `--version`, `-h`, `--help` | Print the product title or public options. Use the debug launcher to see the output. |
| `--host` | Override the selected primary host. This also changes the host used by the USB auxiliary feed. |
| `--port` | Override the selected primary port, from 1 through 65535. The protocol follows the profile. |
| `--buffer-kib` | Request 0 through 65536 KiB. All profiles default to zero. Zero leaves TCP sizing to Windows and requests 4096 KiB for each active UDP receiver. A nonzero USB value applies to both the primary and shared sockets. |
| `--logs` | Set the project-local destination for timing captures. The default is `logs`. Press **L** with factory shortcuts to start a capture. |
| `--seconds` | Set a diagnostic duration in seconds. Zero disables the deadline. The outer Diagnostics loop checks elapsed time from creation of `Log`. Time in Raw counts, and the check resumes when you leave Raw. |
| Positional `settings_from` | Supply a matching local HEVC `.mkv` or `.hevc` recording to seed startup settings for USB or Custom TCP. The viewer still connects to the live source. Wi-Fi rejects a clip argument. |
| `--direct-gpu` | Hidden compatibility option. The release already uses the native GPU viewer. |

In PowerShell beside the EXE, the first command below prints help. Each subsequent command starts an independent live session. Run one at a time on a disarmed bench setup. A timed run can finish before usable video arrives. **Wi-Fi streaming has high latency. Do not use it for FPV flying.**

```powershell
& ".\TCP_VS_debug.cmd" --help
& ".\TCP_VS_debug.cmd" --native --seconds 15
& ".\TCP_VS_debug.cmd" --osd --logs "logs\comparison"
& ".\TCP_VS_debug.cmd" --source wifi
& ".\TCP_VS_debug.cmd" --source tcp --host 192.168.1.50 --port 9200
```

### Settings, safe paths and two different kinds of identity

`paths.APP` is the directory holding `paths.py`. `HOME` is its parent, the folder beside the EXE. `local_path` resolves supplied paths and checks them against `HOME`. A relative path such as `logs\comparison` follows the application when moved. An unrelated absolute path or a relative escape outside the release is rejected. The command-line parser checks that a settings clip exists as a file. Later, `header_cache.from_clip` checks the extension and video codec before attempting to import HEVC parameters.

A **Windows session** determines which processes can see the named viewer mutexes. A **receiver session** identifies pictures belonging to the same decoding history. A network reconnect can create a new receiver session while the same Windows process and both of its startup gates remain in place.

| Gate | Scope | Purpose |
|---|---|---|
| `Local\TCP Video Streamer.Launcher` in C# | GUI bootstrap | Stop duplicate GUI launches before starting Python. |
| `Local\TCP Video Streamer.LiveViewer` in `instance.single_viewer` | Cooperative Python viewers, including the debug launch | Keep a second viewer from taking the stream, even from another portable copy. Other programs may still occupy ports. |

The lifetime of each kernel object supplies the exclusion. A duplicate exits quietly with status zero. This also explains why a debug command, even `--help`, may appear to do nothing while a viewer is open. The objects disappear when the last handles close. There is no lock file to delete.

For a fatal viewer error, `main.record_error` attempts to print the message and write `logs\last-error.txt` under the release directory, independently of `--logs`. The GUI launcher passes through exit codes 0 and 3. Its own startup failures and other unexpected interpreter statuses reach `Fail`, which tries to write the same error file and returns 1. The debug script preserves the interpreter’s status, including 2 for an argument error. A read-only directory can leave no file. Ordinary connection changes appear in the viewer.

<a id="tcpv-profiles"></a>

### How profiles are saved and migrated

Start with `settings/preferences.json` in the release folder. `Preferences.load()` reads UTF-8 JSON, calls `migrate` on the resulting dictionary, builds a `Preferences` object and validates it. A missing file gives factory defaults. A load or validation failure normally prints a diagnostic and returns a fresh default object. The old file stays untouched until a successful save.

**Three values explain an apparent contradiction.** A settings file can say `"osd": true` and still start a single Wi-Fi connection. The saved flag belongs to USB. It survives a change of source.

| Name | What it represents |
|---|---|
| `prefs.osd` | The saved USB choice. |
| `opts.usb_osd` | The USB choice for this running process, including any launch override. |
| `opts.osd` | Whether this source requests the hybrid USB overlay. The USB fallback can use the shared feed even when this is false. |

The last line of `set_source_flags` makes the distinction explicit.

```python
opts.osd = opts.source == "usb" and opts.usb_osd
```

Suppose you enabled USB OSD, changed the USB TCP port to `9191`, then selected Wi-Fi and saved with a square crop for a 4:3 source. The file can look like this. The top-level fields describe the active connection. Each inactive profile stores the host, remote port and receive buffer in KiB, in that order.

```json
{
  "host": "192.168.2.1",
  "port": 9003,
  "buffer_kib": 0,
  "details": true,
  "hotkeys": {
    "properties": "P",
    "raw": "Space",
    "fullscreen": "F",
    "logging": "L",
    "recording": "V",
    "details": "I",
    "disconnect": "K",
    "reconnect": "R",
    "quit": "Q"
  },
  "source": "wifi",
  "profiles": {
    "usb": ["192.168.60.2", 9191, 0],
    "tcp": ["192.168.1.50", 9200, 256]
  },
  "osd": true,
  "framing": {
    "lens": 0,
    "zoom": 100,
    "left": 12.5,
    "right": 12.5,
    "top": 0,
    "bottom": 0,
    "enabled": true,
    "edge": 0,
    "lens_on": true,
    "edge_on": true,
    "zoom_on": true,
    "crop_on": true,
    "lut_on": false,
    "lut": "Mild contrast.cube"
  }
}
```

The `framing` object is shared by every profile. The two 12.5% crops leave 75% of the width, so a 1440 x 1080 picture becomes 1080 x 1080 in Diagnostics. If you switch sources, the percentages stay the same even when the new source has a different aspect ratio.

Read each row as a separate launch from this same file, with no intervening save.

| Arguments | Primary connection | `opts.usb_osd` | `opts.osd` |
|---|---|---|---|
| None | Wi-Fi, UDP `192.168.2.1:9003` | True | False |
| `--source usb` | USB, TCP `192.168.60.2:9191` | True | True |
| `--native` | USB, TCP `192.168.60.2:9191` | False | False |
| `--osd --port 9100` | USB, TCP `192.168.60.2:9100` | True | True |
| `--source tcp` | Custom TCP, `192.168.1.50:9200` | True | False |

To reproduce the result in the second row, trace these steps through `preferences.py` and `main.options`.

1. The parser selects `usb` and carries the remembered OSD choice forward. `Preferences.endpoints()` combines `DEFAULTS`, the saved inactive profiles and the active top-level values. Later entries win. The result contains all three profiles.
2. `options()` fills each missing host, port and buffer independently from the chosen profile. An explicit argument wins for that field, including an explicit buffer of zero. The result is copied into `opts.profiles[opts.source]`.
3. `endpoint(opts)` returns `("192.168.60.2", 9191)`. It always returns the primary host and port. `source_name(opts)` builds the label used in status messages and log events. For this row the label is `Visor Native USB + Hybrid OSD | 192.168.60.2 | TCP 9191 + UDP 9003`.
4. The USB receiver can now start its second connection. A true `opts.osd` records the request. It cannot tell you whether any usable overlay has arrived.

**Validation depends on the entry point.** `validate_endpoint` requires an IPv4 address string and integer port and buffer values in the ranges shown above. It checks the active endpoint and each retained profile during preferences validation. The `osd`, `details` and all six switches inside `framing` must be Booleans. The hotkey dictionary must contain exactly the nine actions, each with a unique name from `KEY_CODES`. The command line converts and checks the two numeric fields but passes `--host` through as text. A host accepted by the parser can therefore fail a later Properties save.

**Migrating older files.** To reuse settings, close the viewer and copy just the earlier `settings/preferences.json` to that relative location in the new release. The program reads the file in its own directory. It does not search adjacent releases. The migration runs in memory on every load.

| Earlier selection or field | How `migrate` interprets it |
|---|---|
| 2.9 file without `source` | Select USB. Keep its saved native host, TCP port and buffer. Either a true `osd` or a true legacy `hybrid` flag requests OSD. |
| Earlier `source: hybrid` | Select USB with OSD on. Keep the active native TCP values. A saved hybrid profile can fill missing fields. |
| Earlier `source: osd` | Select USB with OSD on. Discard all three old active UDP fields, even with a custom UDP port. Recover a native profile as described below. |
| Older inactive `profiles.osd` | Drop this UDP-only profile. It has no use as a native TCP endpoint. |
| Older inactive `profiles.hybrid` | Use its TCP values for USB if the saved USB profile is absent or equals the complete factory USB triple. A customized USB profile otherwise takes priority. |
| Existing Wi-Fi and Custom TCP profiles | Retain their independent settings. A missing active field normally comes from the matching profile, then the corresponding factory default if that profile is absent. |
| No `framing` object | Start with the master switch and Color LUT off, zoom at 100% and the other six numbers at zero. The four geometry switches start on, ready for editing. |
| A valid `framing` object with missing keys | Missing keys take their defaults. Existing corrections, crops, zoom and the master switch are retained. Missing `edge` starts at 0%. Missing `lens_on`, `edge_on`, `zoom_on` and `crop_on` are true so older edits remain effective. Missing `lut_on` is false and `lut` defaults to `Mild contrast.cube`. |

For instance, suppose the old selection was `osd`, its top-level port was UDP `9003`, its inactive USB entry was the factory triple and its hybrid entry was `["192.168.60.8", 9191, 128]`. Migration promotes that hybrid entry and replaces **all three** top-level connection fields with it. The next session requests native TCP `192.168.60.8:9191`, a 128 KiB receive buffer and OSD from UDP `9003` on the same host. If the old file contained neither profile, the program uses the USB defaults. A malformed profile can still fail validation.

To inspect the precedence rules without reading or saving your own settings, run this small example from PowerShell beside the EXE. It calls the same migration and option-copying methods on an in-memory dictionary. The script opens no viewer or sockets.

```powershell
@'
import os
from types import SimpleNamespace
os.environ['PYGAME_HIDE_SUPPORT_PROMPT'] = '1'
from preferences import Framing, Preferences, endpoint, migrate, source_name

old = {
    "source": "osd", "host": "192.168.60.2", "port": 9003, "buffer_kib": 0,
    "profiles": {
        "usb": ["192.168.60.2", 9100, 0],
        "hybrid": ["192.168.60.8", 9191, 128]
    }
}
prefs = Preferences(**migrate(old))
prefs.validate()
opts = SimpleNamespace()
prefs.apply_to(opts)
print(endpoint(opts), opts.buffer_kib, opts.usb_osd, opts.osd)
print(source_name(opts))
assert opts.framing == Framing() and not opts.framing.active
square = Framing(left=12.5, right=12.5, enabled=True)
square.validate()
assert square.active and not Framing(left=12.5, right=12.5).active
legacy_image = migrate({"framing": {"lens": 50, "enabled": True}})["framing"]
assert legacy_image == Framing(lens=50, edge=0, enabled=True)
assert Framing(edge=-10, enabled=True).active
assert not Framing(edge=-10, edge_on=False, enabled=True).active
assert Framing(enabled=True, lut_on=True).active
assert not Framing(enabled=False, lut_on=True).active
'@ | & ".\_app\runtime\python.exe" -I -B -
```

Expect `('192.168.60.8', 9191) 128 True True` on the first result line. The next line names both transports. The assertions check the defaults, crop bypass, migration of an older lens setting and independent bypass of geometry and color adjustments.

`Preferences.save()` validates first, writes a temporary JSON file in the settings directory and calls `os.replace`. Command-line overrides remain local to the process until you save a Properties draft containing them. `Preferences.apply_to` copies the profile map, active connection, USB switch, hotkeys, statistics setting and framing into the running options. [Chapter 7](#tcpv-7) traces how the viewer applies those changes to an existing connection.

### Image controls and what survives a restart

Press **P** and choose **Image settings**. With video running, watch the Diagnostics picture as you change a value. One set of adjustments covers native USB, hybrid USB, USB fallback, DJI Standard Wi-Fi and Custom TCP. **F** keeps them in fullscreen Diagnostics. **Space** enters Raw, bypassing every adjustment, including the color table. Return to Diagnostics to see the same settings again. Recordings keep the original framing and colors.

| Control | Range | Effect |
|---|---|---|
| **Adjustments** | Off or on | Master switch. Turning it off preserves every individual switch, number and filename. |
| **Lens correction** | −100% to +100% | Start at 0%. Use a grid to judge overall curvature. Try positive values for barrel distortion. |
| **Edge correction** | −100% to +100% | Start at 0%. Tune the remaining curvature near the perimeter. This control also works alone. The separate crop controls trim the picture. |
| **Zoom** | 100% to 300% | Magnify around the center of the remaining picture. At 100% the crop fits the window. |
| **Crop edges** | Off or on | Bypass or restore all four crop percentages as a group. |
| **Left**, **Right** | 0% to 45% each | Remove a percentage of the original width at each edge. |
| **Top**, **Bottom** | 0% to 45% each | Remove a percentage of the original height at each edge. |
| **Color LUT** | Off or on, with a `.cube` filename | Apply a 3D color lookup table to the Diagnostics picture. The default `Mild contrast.cube` starts off. The other supplied table, `Shadow lift.cube`, brightens darker tones. |

**Switches and edits.** Lens correction, Edge correction and Zoom each have a switch. Turning any effect on also enables **Adjustments**. Editing a percentage enables its group and the master switch. Bypassing one effect keeps its values so you can compare it with the rest of the image unchanged. For example, leave a square crop on and toggle only Color LUT.

Start with the full image at 100% zoom. Adjust **Lens correction** first and then **Edge correction**. At high positive settings, the viewer may limit the applied edge correction and show an amber hint. Reduce the positive Lens setting to give Edge correction more range. Both requested values are retained. See the [radial mapping](#tcpv-framing) for the calculation.

**Choose a color table.** Opening the image page refreshes the files listed from `LUTs` beside the EXE. Click the left arrow for the previous file. Click the filename or the right arrow for the next. With the selector focused, **Left** chooses the previous file. **Right**, **Enter** and **Space** advance. The list wraps around. Changing the selection enables Color LUT and the master switch. A missing saved table stays selected with a `Missing file -` label. Choose another file or turn off Color LUT. See [the supported format](#tcpv-color-lut).

Drag a slider or enter a percentage with up to one decimal place. **Tab** moves down the page from **Adjustments** through the switches and controls shown above, then to the buttons. Each switch comes before its associated field or group. **Shift+Tab** moves back. In a number field, **Up** and **Down** change the value by 0.1 percentage point. Hold **Shift** for a full point. **Back** returns to the connection controls. **Reset image** restores just the image defaults. **Restore defaults** on the main page includes the image settings too.

**Save** writes both pages. **Cancel** or **Esc** discards the preview. Closing Properties with **X** or exiting the viewer with a changed image preview keeps the latest valid image settings alone. Use **Save** to retain other draft edits.

In `preferences.py`, `Framing.active` requires the master switch. It also requires either an enabled color table or at least one enabled geometry effect with a non-neutral value. `Framing.geometry_active` tests just the master and effective geometry. A selected LUT can be unavailable, so the draw path also checks whether a valid table is ready. The seven numbers must be finite and within the limits above. `color_lut.valid_name` checks the selected filename even when the effect is off. A valid name with no corresponding file leaves the saved settings intact. A malformed image object falls back to disabled defaults while preserving other valid settings. The image-only writer `save_framing` reads the current file, updates just `framing`, validates a migrated copy and uses the same temporary-file replacement as a full save. A new file from this path can contain only `framing`. Existing connection choices survive, including any legacy fields. Launch overrides stay out of this write.

Keep the `LUTs` folder with the rest of the release. When transferring just the preferences, copy custom `.cube` files separately to `LUTs` in the new release. The settings store only the filename.

### Runtime inventory

The interpreter, Python packages and native dependencies travel with the application. `_app/packages/av` contains PyAV 16.1.0. The adjacent `av.libs` contains the FFmpeg 8.0.1 libraries used by the release, including libavcodec 62.11.100 and libavutil 60.8.100. `_app/packages/pygame` contains pygame-ce 2.5.6, its SDL components and the default font. `_app/runtime` holds CPython 3.12.10 x64, the standard library, DLLs and runtime components. The host supplies the Windows graphics stack, a compatible driver, .NET Framework 4.x and the shader compiler `d3dcompiler_47.dll`. Keep `native/framing.hlsl` and its precompiled shader bundle `native/framing.cso` together. Keep `native/overlay.hlsl` and `native/overlay.cso` together too. A source change or a bundle mismatch activates the Windows compiler for that group of shaders. Keep the bundled license files and package metadata with their binaries. See [chapter 14](#tcpv-14) for their locations.

[Contents](#tcpv-contents)  ·  [Next — 4. Receiving video over TCP](#tcpv-4)

<a id="tcpv-4"></a>

## 4. Receiving video over TCP

### Which profiles use this code?

The `source` option selects a primary receiver. `Receiver.source()` checks `self.wifi` first. Wi-Fi goes straight to `wifi_liveview.stream(self)`, described in [chapter 4A](#tcpv-wifi). Both other profiles continue through the TCP code in this chapter.

| Profile in Properties | `opts.source` | Default primary endpoint | Picture supplied to the decoder |
|---|---|---|---|
| Visor Native USB | `"usb"` | `192.168.60.2` on TCP 9100 | Native HEVC, with an optional independent OSD feed |
| Custom TCP | `"tcp"` | `192.168.60.2` on TCP 9100 | Annex B HEVC from the selected server |
| DJI Standard Wi-Fi | `"wifi"` | `192.168.2.1` on UDP 9003 | Full shared H.264 image, including any graphics sent by the goggles |

The profiles have separate host, port and receive-buffer settings. `--source tcp` chooses Custom TCP. `--host` and `--port` override the chosen profile's destination for this run. Switching between USB and Custom TCP at the same address still changes the rules for overlays and damaged pictures. See [chapter 6](#tcpv-6).

### What travels over USB

On the test PC, the goggles appeared as a Windows network adapter as well as a storage device. The adapter driver handles USB. The viewer uses ordinary network calls. If Windows shows a removable drive, check separately for the DJI USB network adapter. A drive letter alone tells us nothing about the network path.

In the usual configuration, the goggles listen at `192.168.60.2` on TCP port `9100`. The computer **initiates** a connection. A **socket** is the program's handle to its end of that connection. Windows selects the outgoing interface, local address and a temporary local port. You might see a local address such as `192.168.60.1` and a five-digit local port. That port can change every time the program reconnects.

The code opens an IPv4 stream socket with `AF_INET` and `SOCK_STREAM`. Once it connects, the viewer simply reads. For USB, Visor Native Video Output must already be available at the other end. For Custom TCP, the server must likewise start sending a continuous stream of compressed HEVC video bytes with Annex B start codes. The viewer sends no URL, login, request or format negotiation. A server that waits for an RTSP request can accept the connection and then sit silent.

**The USB OSD switch keeps this connection.** The viewer remembers the USB checkbox in `opts.usb_osd`. `preferences.set_source_flags()` makes `opts.osd` true only while USB is selected and the box is checked. Enabling OSD adds DJI Liveview on UDP port 9003 at the USB host, even if the primary TCP port has been customized. Sharing on the goggles supplies the auxiliary H.264 video from which the viewer extracts graphics. Windows can stay on its usual Wi-Fi. If the auxiliary feed fails, native video can continue. See [chapter 8A](#tcpv-hybrid) for how the two images are combined.

**A shared picture can also appear with USB OSD switched off.** In build 3.0.3, if native or hybrid presentation fails, Diagnostics can temporarily show the full shared USB image with a high-latency warning. The viewer reuses the hybrid feed when available, or opens a temporary USB Liveview feed when needed. This requires sharing on the goggles. Native TCP keeps trying in the background. Seeing a fallback picture tells you the shared feed is working. Check the TCP milestones below separately. [Chapter 8B](#tcpv-fallback) follows the display decision.

Use four milestones to narrow down a TCP connection problem.

| Milestone | What it establishes | What could still be missing |
|---|---|---|
| The selected host answers a ping, if enabled | A network path can carry an echo request and reply | A listening service on the chosen TCP port |
| `connected` is set | A TCP connection succeeded | Any video bytes |
| `Video data received` | The parser returned its first picture-sized unit of compressed data for this attempt | Decoder configuration or usable reference pictures |
| `First picture decoded` | The decoder produced a matched output that passed the startup checks | A clean image, successful display submission and light from the monitor |

### Which thread does what?

Start at `run_gpu()` in `gpu_view.py`. It creates `r = Receiver(o)`, where `o` holds the parsed command-line options. The constructor sets up queues, flags, counters and a slot for the latest picture. Creating this object opens no network connection. The viewer supplies `r.native_decoder = api.decoder`. The absence of parentheses matters. The viewer stores a function that the decoder thread can call later to create a decoder. It also calls `enable_recording()` to prepare the optional recorder. Recording begins only on request.

`r.start()` starts any auxiliary OSD workers, then launches the two primary workers, requesting the decoder thread first. Their actual scheduling is up to the operating system.

| Thread | Work it owns |
|---|---|
| Main window thread | Keyboard events, Diagnostics, display submission and USB fallback decisions |
| `Receiver.source` | Own the primary socket. Frame HEVC and choose startup settings on TCP, or run the Wi-Fi Liveview session and deliver H.264 pictures. |
| `Receiver.decode` and `_decode` | Manage the primary decoder, match outputs to inputs and publish the latest decoded picture |
| `Auxiliary._source` and `Auxiliary._decode` | Receive USB Liveview and decode it in software for the overlay or a temporary full shared picture |

Recording, saving confirmed HEVC headers and packaging logs can start additional workers. Each network worker owns its own socket. The window requests a disconnect by setting flags. This prevents a user-interface handler from closing a handle while another thread is reading it.

`instance.single_viewer()` limits cooperating viewer instances in a Windows session. Other applications can still try to connect. Closing this viewer releases its own connections only.

### How the window and workers communicate

A `threading.Event` is a flag that another thread can test or wait for. `.set()` raises it, `.clear()` lowers it and `.is_set()` checks it. Repeated calls to `.set()` collapse into one raised flag. Use a queue when every individual item matters.

| Flag | Meaning in `receiver.py` |
|---|---|
| `stop` | End the workers for this receiver |
| `reset` | Leave the current attempt and begin a new one, or leave the disconnected state |
| `cut` | Disconnect and remain disconnected |
| `connected` | TCP connect succeeded or the Wi-Fi client accepted a session reply. The flag clears when the attempt ends. |
| `released` | The source has entered the user-requested disconnected state |
| `raw_available` | The Raw display loop should check for a picture or a problem |

`cancelled()` tests `stop`, `reset` and `cut`. The outer loop then handles the reason for cancellation. The text in `r.status` is the most recent message from `say()`. Different workers can change that text. Use the flags when deciding what the program should do.

### Follow one TCP connection attempt

1. `source()` calls `begin()`. This assigns a new session number, clears the old waiting picture and compressed queue, and resets the header indicator, the last-read time and the wait-for-keyframe flag. A **session** identifies a run of data that belongs together. Even a failed connection attempt can consume a number. A later recovery within one TCP connection can also change it.
2. The source constructs a new `AnnexB` parser and a `Startup` object for choosing HEVC settings, then enters `with video_socket() as s`. The `with` block provides cleanup even on an exception or a `continue`. The endpoint's `Cache` lives across attempts in this receiver.
3. If `--buffer-kib` is positive, the source requests `SO_RCVBUF` in bytes by multiplying that number by 1,024. Zero, the default, leaves the operating system's setting alone. After connection, `getsockopt` reads back the actual capacity into `r.buf`. Capacity and current occupancy are separate quantities.
4. `connect()` puts the socket in nonblocking mode. `connect_ex()` returns zero on immediate success. The accepted pending or interrupted results are `EINPROGRESS`, `EWOULDBLOCK`, `EALREADY`, `EINTR` and Windows codes 10035, 10036 and 10037. Other nonzero results trigger an error.
5. For a pending attempt, `select.select` waits up to 80 ms at a time for the socket to become writable or report an exceptional condition. The code checks `SO_ERROR` to determine whether the connection succeeded. It can check for cancellation between waits. It abandons an unresolved attempt after about three seconds.
6. On success, `sock.settimeout(0.1)` gives each receive operation a 100 ms timeout. The source marks the connection active and begins reading.

The 80 ms and 100 ms values are limits on how long to wait before rechecking. Ready sockets can make progress immediately. Adding these numbers together to estimate video delay would give a meaningless result.

A buffer setting of zero has a different meaning for Liveview. Both UDP clients explicitly request 4,096 KiB in that case. With a positive value they request the specified number of KiB. USB hybrid applies the same user setting independently to each socket.

### The central read loop

This is the TCP path after the stream has supplied its decoding settings. The excerpt omits counters, timeout handling and the startup checks explained in chapter 5.

```python
b = s.recv(65536)
t = now()
if not b:
    raise ConnectionError("Stream closed by goggles")
for a in p.feed(b, t):
    self.push(a)
```

TCP delivers bytes in order. One call to `recv(65536)` can yield as few as one byte or as many as 65,536. A picture might occupy several reads. A read might contain the end of one picture and the beginning of another. The parser may produce zero, one or several **access units**, each grouping the compressed data for a picture. Chapter 5 explains how it does that. An empty byte string means the peer closed its sending side. A quiet connection instead raises a timeout when the wait expires.

`now` is an alias for `time.perf_counter_ns`. Its increasing values are useful for measuring intervals. `MS = 1_000_000` converts milliseconds to nanoseconds, so `(now() - t) / MS` gives elapsed milliseconds. All bytes returned by one read share its read-completion time. That observation says when the application obtained them. The camera, network and operating system may have held them earlier.

During Diagnostics the source adds the byte count to `total`, saves `lastread` and calls `unread(s)` to sample the bytes still available in the socket. On Windows, `ctypes` calls Winsock's `ioctlsocket` with the `FIONREAD` request, encoded here as `0x4004667F`. The alternate implementation uses `fcntl.ioctl`. A failed query returns -1. Zero means the socket reported no immediately readable bytes at that instant. The sample excludes data elsewhere in the video path. Raw skips these three bookkeeping operations. The separate local variable `t` still advances with each read, which keeps the silence timeout working in both modes.

### Silence, interruption and deliberate release

| Condition | Response |
|---|---|
| No new bytes for about 6 seconds | Post one waiting message and keep the connection open |
| No new bytes for over 30 seconds | Raise a timeout and leave the socket block |
| Peer closes, socket fails, or the source catches a `BufferError` or `ValueError` | Leave the attempt and normally retry after about 3 seconds |
| User requests a reset, disconnect or exit | Interrupt the attempt or retry delay as soon as the loop sees the flag |

The silence timer resets on each successful read, even if those bytes never produce a valid picture. A resumed stream also permits a future warning. This distinction matters when diagnosing a connection that receives a steady stream of unusable bytes.

The six-second message for Custom TCP asks you to check the TCP source and HEVC output. The USB message points to Native Video Output in Visor. A Custom TCP peer closing its end can still produce the literal diagnostic `Stream closed by goggles` because the two profiles share this read loop. Wi-Fi has separate reply and video timers in [chapter 4A](#tcpv-wifi).

A USB display can switch to a fresh shared picture before the six-second TCP warning. `UsbFallback` uses a separate two-second grace period in Diagnostics. For example, native video may have stalled while the socket is still connected. A successful native presentation can return the display to its usual path without a TCP reconnect.

`video_socket()` attempts `shutdown(SHUT_RDWR)` in a `finally` block and lets the socket context close the handle. Shutdown can fail on an unconnected or already closed socket, so the function tolerates that error. The outer `finally` clears `connected` and reports the close if connection had succeeded. The retry loop checks for cancellation at roughly 100 ms intervals. The old parser goes out of use. A partial live picture at the end of a broken stream may be incomplete, so the code discards it.

By default, **K** requests a deliberate disconnect in Diagnostics. The window stops fallback and closes any temporary USB feed. If a hybrid receiver exists, the window sets its cut flag as well. After leaving the socket, the source clears any earlier reset, sets `released` and calls `hold()`. That method stops recording, stamps `cut_ns`, and gives the decoder queue up to 50 ms to accept a special pair, `(None, session)`. This asks the decoder to return any delayed outputs it still holds. If the queue is full, a message records the incomplete drain. The source clears `cut` and waits for **R** or exit. The window rejects pictures while disconnected, so a decoder drain does not guarantee a visible sequence of buffered frames.

**R** retries the selected input. Wait for the primary `cut` flag to clear after **K**. TCP gets a fresh connection and restarts any active auxiliary feed. An active Wi-Fi feed can keep its socket, parser and decoder when [the progress checks](#tcpv-wifi) pass. **K**, followed by **R** after release, always requests a new connection. **Space** changes only presentation on an eligible picture. USB fallback and a Wi-Fi recovery preview stay in Diagnostics.

### Which settings cause a reconnect?

Follow `gpu_view.reconfigure()` from the Save button. The function copies the current options, applies the new preferences and compares the source name, primary endpoint and receive buffer. Here is what to expect in a live session.

| Change | Effect |
|---|---|
| Only USB OSD | The window resets fallback and closes any temporary feed. `toggle_overlay()` starts or closes the hybrid `Auxiliary` and `display.reset_overlay()` discards the old overlay pipeline. The existing TCP socket, decoder, recording and timing log stay active. |
| OSD on while deliberately disconnected | The new auxiliary receiver starts with its cut flag raised. Reconnect resumes the feeds. |
| Source profile, host, port or receive buffer | The viewer closes the previous receiver, releases its display resources and starts a replacement. The active log continues. If a recording was active, the viewer requests a new clip. |
| Source profile, host or port changed | The viewer also clears `settings_from`. The previous clip selection might be incompatible with the new input. |
| Statistics or hotkeys only | Update the options and bindings in place. |

The replacement inherits `session`, `idx`, `errors`, `total` and `pictures` so the next attempt can be recognized in a continuing log. Changing only the receive buffer restarts the receiver but keeps the selected settings clip. Changing from USB to Custom TCP at the same address creates a new receiver and clears that selection. Both can still find the same saved HEVC settings on disk because the cache key depends only on the host and port.

[Contents](#tcpv-contents)  ·  [Next — 4A. Wi-Fi Liveview from the first datagram to a picture](#tcpv-wifi)

<a id="tcpv-wifi"></a>

## 4A. Wi-Fi Liveview from the first datagram to a picture

When the user selects **DJI Standard Wi-Fi**, `Receiver.source` calls `wifi_liveview.stream(self)`. The program now receives a shared picture. A voltage number supplied by the goggles is already part of that picture. The warning about latency is drawn locally at presentation. These look like two pieces of text on the same screen, but only the first can survive in a recording.

The details below describe what **this client implements**. They are useful for reading its behavior and maintaining compatibility. Unknown fields in the protocol remain uninterpreted. A successful exchange with the software peer confirms the client's assumptions against that peer. Actual device and firmware compatibility still needs a bench check.

### How the two Liveview clients select their adapters

`wifi_liveview.py` imports `AVC`, `MS`, `message` and the base `Session` from `liveview.py`. The inherited receive logic is common. The network setup is deliberately different.

| Decision | DJI Standard Wi-Fi | USB Liveview for hybrid OSD or fallback |
|---|---|---|
| Call path | `Receiver.source` → `wifi_liveview.stream` | `Auxiliary._source` → `liveview.stream` |
| Receiver with the UDP socket | Primary `Receiver` | Separate `Auxiliary` object |
| Default remote address | `192.168.2.1`, configurable UDP port `9003` | Native USB host, normally `192.168.60.2`, fixed UDP port `9003` |
| PC endpoint | Pin the Wi-Fi interface and local IPv4 address. Windows assigns a temporary port. | Bind `192.168.60.1:12346` for the stock host. Bind port `12346` on the wildcard address for another host. |
| Initialization | `wifi_liveview.Session.hello` and the wireless `INIT` bytes | `liveview.Session.hello` and the wired `INIT` bytes |
| Periodic acknowledgment when no immediate kind is requested | Kind 4 | Kind 6 |
| Live transport object | `r.radio` | `r.aux.link` when OSD is on, or the temporary reader's link during OSD-off fallback |
| Destination of each parsed picture | `Receiver.push` → recording when selected and primary GPU decode | `Auxiliary.push` → software decode for the overlay or the [full fallback picture](#tcpv-fallback) |
| If the connection stops | Main picture stops updating. The receiver retries. | Native camera video can continue without symbols. |

Both paths begin with a 48-byte hello and can use the same remote port. Port number, packet size and video codec alone cannot identify which path you are observing. Check the selected profile and local endpoint. The receiver never joins a network for the user. A connected UDP socket establishes a default peer for the operating system. The application still needs a reply from that peer.

On each attempt, `wifi_adapter.py` calls Windows `GetAdaptersAddresses`. It considers active 802.11 interfaces whose IPv4 subnet contains the configured peer. When several match, it prefers a unique match with that peer as the gateway. If there is no match or the choice is still ambiguous, the receiver reports the problem and retries. Ethernet and the DJI USB interface are ineligible, even if Windows would otherwise select them.

Before sending the hello, `bind_wifi(sock, host)` passes the four-byte interface index in network byte order to `IP_UNICAST_IF` and binds the local IPv4 address with port zero. No Windows route, interface metric or Wi-Fi association changes. A loopback destination is allowed for local tests. The selection uses addresses and interface types. It does not verify the network name. Confirm in Windows that the PC has joined the goggles' network.

### What counts as connected?

`stream` owns the outer retry loop. `run_link` owns one attempt. On each attempt the outer loop calls `r.begin()`, clears `r.radio` and calls `run_link`. The latter constructs a new `Session`, stores it in `r.radio` and constructs a new `AVC` parser. It requests a receive buffer of `(buffer_kib or 4096) × 1024` bytes. The value later reported as `r.buf` is the size returned by Winsock. A timeout on a single `recv` lets the loop service its timers.

```mermaid
flowchart TD
    S["Select Wi-Fi adapter"] -->|"Bound"| H["Send hello"]
    S -->|"Unavailable or ambiguous"| X["Close and retry"]
    H --> R{"Accepted reply?"}
    R -->|"No reply yet"| H
    R -->|"Yes"| C["Mark connected"]
    C --> F["Collect video fragments"]
    F --> P["Parse H.264 pictures"]
    P --> D["Decode primary picture"]
    D --> V["First successful present"]
    V --> W["Start warning clock"]
    R -->|"Reply timeout"| X
    D -->|"No IDR at startup"| B["Try neutral reference"]
    B -->|"Unflagged after warm-up"| U["Warn on each preview"]
    U -->|"Clean IDR"| V
    D -->|"Decoder stalled"| X
    F -->|"Stream timeout"| X
    X --> S
```

This diagram follows initial acquisition. After acquisition the receiver continues processing packets while the decoder and display work. The return value from `Session.receive` is particularly easy to misread.

- `None` means the message was rejected. The rejected-message counter advances. The reply clock does not.
- `0` means the message was accepted and did not request a particular immediate acknowledgment. It may still be time for a periodic acknowledgment.
- `4` or `6` means the message was accepted and requests an acknowledgment of that kind now.

This explains the test `if ack is not None`. Replacing it with `if ack` would discard a valid zero result. Any accepted reply can set `r.connected`. Only an accepted kind-2 datagram advances `link.last_video`. A video datagram may still be only a fragment. A complete unit may be only part of a compressed picture. Even a decoded picture can encounter a busy display.

### Clocks that govern an attempt

`now` is `perf_counter_ns`. `MS` is 1,000,000 nanoseconds. These thresholds are tested when control returns to the loop. A scheduling delay or a busy decoder can change observed intervals. Several timers are active together.

| Threshold | Measured from | Consequence in `wifi_liveview.run_link` |
|---|---|---|
| 8 ms | One socket receive | Wake on a quiet socket. A single timeout leaves the connection open. |
| 250 ms | Previous hello | While there has been no accepted reply, send another hello when due. The first is immediately eligible. |
| 16 ms | Most recent ACK transmission | Once replies have started, send a periodic ACK if due. An immediate ACK sets the next deadline again. |
| About 2,200 ms | Last video packet, or the first accepted reply while waiting for video | Post a waiting-for-video message once. A video packet resets the message flag. |
| About 3,000 ms | First video packet | Report missing H.264 settings if headers are still absent. |
| About 5,500 ms before video begins | Last accepted reply, or start if none | End the attempt if the peer stops replying. |
| About 12,000 ms | First accepted reply | End the attempt if replies continue but no video packet arrives. |
| About 3,000 ms | Latest new video fragment on a running feed | Retry if the video stops advancing. Repeated duplicates and control replies alone cannot keep it alive. |
| Initially 5,000 ms | First video packet, then warm-up progress and the latest usable or provisional picture | A flagged or primed join with no usable picture, preview or IDR gets at least 15 s. A picture stall doubles the next base allowance up to 20 s. Thirty ordinary usable decodes return it to 5 s. |
| About 1,300 ms | After leaving an attempt | The outer `stream` loop waits in interruptible steps before an automatic retry. Manual control can interrupt it. |

Suppose hello is sent at 0 s, an accepted control packet arrives at 0.8 s and then the peer goes silent. The waiting-for-video indication becomes eligible around 3.0 s. The no-reply timeout becomes eligible around 6.3 s. If the peer keeps sending only control packets, the no-video timeout becomes eligible around 12.8 s. In both cases the **five-second display warning has yet to start**. It belongs to [chapter 7](#tcpv-warning).

A retry must distinguish an inactive link from a decoder still waiting for a reference. `Session.check_progress` supervises packet delivery and the decoder separately. Both Diagnostics and Raw report to `Session.decoded`. A decoded picture can reach the worker even when the display cannot present it. The decoder timeout is evaluated only when a video datagram arrived within 500 ms. During initial recovery, each unflagged picture withheld for warm-up extends the startup allowance. Generating a neutral reference or receiving duplicate packets cannot extend it. After warm-up the clock follows the latest ordinary usable decode or eligible preview.

On a connected Wi-Fi feed, **R** consults `Session.keep_connection`. It keeps the link if both the most recent new fragment and the latest of the first video packet, warm-up picture, ordinary usable decode or provisional output are less than three seconds old. Look for `Wi-Fi active. Keeping the decoder. Disconnect first for a new session.` A full retry starts a new socket and decoder. **K** waits in the disconnected state until **R** or exit. Never carry compressed or decoded reference pictures from a previous connection into the new one.

### Read a datagram with the same field boundaries as the code

The common first eight bytes are handled by `liveview.message` and `liveview.unpack`. The struct format `<HHHB` specifies little-endian integers and gives a seven-byte prefix. The next byte completes the header. Offsets here start at zero and ranges include both ends.

| Byte offset | Meaning used by the client |
|---|---|
| 0–1 | Total byte count with bit 15 set. `unpack` checks both the flag and the received size. |
| 2–3 | Session identifier. Incoming messages must match the current session. |
| 4–5 | Sequence field. `& 0xfff8` recovers the aligned sequence. The low three bits mark a retransmission when nonzero in a video packet. |
| 6 | Message kind. The reader uses this byte to distinguish video from control traffic. |
| 7 | XOR of the preceding seven header bytes. XOR across all eight must be zero. This check covers the header only. |

Each new `Session` chooses an odd 16-bit session ID and a sequence seed aligned to eight. `hello` sends the seed followed by the 38 initialization bytes for this connection type. The session identifier on the wire is distinct from the integer `r.session` in the log and the object identity used by `WifiWarning`.

For kind 2, the client accepts a total length greater than 20 and at most 4,096 bytes. It reads a video-window floor at offset 8 and uses byte 16 as a unit label. The fragment count and index share two bytes. The following fragment mirrors the receiver.

```python
count = data[17] & 127
part = (data[17] >> 7) | ((data[18] & 31) << 1)
payload = data[20:]
```

Only `part < count <= 64` is accepted. The fragment index is zero-based. A single-fragment unit has `part == 0` and `count == 1`. The last-fragment test is evaluated first, so this case requests an immediate kind-4 acknowledgment. For a multi-fragment unit the base receiver requests kind 6 on the first fragment, kind 4 on the last and zero on a middle fragment. On Wi-Fi, a change in the number of missing interior packets overrides this with kind 4, including when a middle fragment closes a gap. The wireless receiver also answers an accepted kind-1 status packet immediately with kind 4. Receipt and delivery are separate. An accepted duplicate can advance the packet count without delivering another byte to the parser.

### The acknowledgment window and the assembly queue have separate jobs

**`Window` tells the peer which sequences still need retransmission.** The video and control windows advance separately. `start` tracks the contiguous frontier, `end` the furthest observed sequence and `stored` the out-of-order arrivals still above the frontier. `collapse` consumes adjacent arrivals. `advance` can move the floor past data the peer will no longer supply. `note` bounds the tracked span to 512 original packet positions. `encode` reports the frontiers, a missing count and up to 32 missing values per window.

**`Reorder` decides when to deliver payload bytes.** Each unit is identified by the aligned base sequence `(seq - 8 * part) & 0xfff8`. The receiver retains the first local arrival time, expected count, label and accepted fragments. It joins the parts in index order. A new arrival for an already delivered unit, a repeated part or a conflicting label or count increments `duplicates`. `recovered` advances when a retransmitted fragment is accepted into storage. That fragment need not complete a usable picture.

The sequence field wraps, with 8,192 original packet positions per cycle. `distance(a, b)` returns the signed separation in original packets. For example, `distance(0, 65528)` is 1. Sorting the raw integers would give the wrong order across that boundary.

#### Worked example with a missing middle fragment

One unit has parts A, B and C. Their original sequences are 65528, 0 and 8. D is the first and only part of the next unit. The table assumes the peer's window floor stays behind the missing part.

| Arrival | Window and delivery |
|---|---|
| A at 1 ms | Sequence 65528 is contiguous. The assembly queue holds one of three parts. |
| C at 2 ms | Highest sequence is 8. The ACK lists 0 as missing. The decoder has received nothing from this unit. |
| D at 4 ms | A complete successor is waiting behind the gap. Its age for the skip decision starts at 4 ms. |
| B retransmitted at 7 ms | The gap closes. The receiver can deliver ABC and then D. The first-arrival times retained for those units are 1 and 4 ms. |

A new Wi-Fi session allows 100 ms from D's first fragment while waiting for a repair, so the gap normally expires around 104 ms. After decoding usable or preview video, the allowance returns to 50 ms and the same gap expires around 54 ms. USB retains 22 ms and expires around 26 ms. A complete in-order unit leaves immediately. `drain` can skip sooner with at least 12 pending units. Without a complete successor the queue has nothing to deliver. When adding a new base with 48 pending units, `add` clears the pending set, restarts at that base and counts one loss event. A gap event counts a decision to skip ahead. It cannot be converted directly to a count of lost packets or lost pictures.

### Keeping Wi-Fi requests in step with reassembly

The Wi-Fi receiver drains complete units before sending feedback and passes their bytes to the parser afterward. The Wi-Fi `Session.feedback` method advances the video acknowledgment through the last sequence already delivered or skipped. The next request starts at the earliest gap that still matters. The control window and USB client keep their original behavior.

In the example above, a delayed B can still complete ABC before the deadline. Once D has been delivered, a request for B would be obsolete. If D never arrives and the queue has only an incomplete unit, `Session.feedback` allows 200 ms from the most recent new fragment. Duplicate packets and status messages cannot renew that allowance. At expiry the receiver clears the remaining partial units, counts a discontinuity, advances to the end of its video window and sends kind 4. It keeps the socket, session, H.264 parser and decoder. It never fills missing bytes or waits on a complete in-order unit. The existing three-second video timeout remains active.

For a loopback check, send part 0 of a 34-part unit at sequence 65528 and part 33 at 256. The 32 requested sequence IDs should run from 0 through 248 in increments of eight. Continue sending status messages without further video. After about 200 ms, both video frontiers should be 256 and the request count in each new ACK should be zero. Send a complete picture starting at 264 and confirm the same session resumes. Also verify that an early retransmission still completes a pending group and that skipping a group leaves later gaps eligible for recovery.

### Missing packets at the end of a burst

Ordinary gap detection relies on seeing a later packet. When the last part of a group is lost, `Session.tail_count` can infer the outstanding count from the part number and the declared unit size. If an entire later unit is missing, a type-1 status message no more than 200 ms old can supply a second hint. The advertised upper boundary must be 1 to 128 packet positions ahead after wrap handling. A status message alone cannot advance the local high sequence or complete a frame.

The next ordinary ACK becomes eligible for this request after 16 ms without a new fragment. Duplicates do not renew the timer. Interior gaps take priority. Each type-4 request contains up to 16 consecutive missing IDs in sequence order. There are at most three attempts per unchanged receive end, spaced at least 32 ms apart. A discarded tail cannot generate more requests while waiting for a new complete unit. Late responses pass the usual validation and assembly checks. Nothing here holds an in-order picture.

For a loopback check, receive only the first of four fragments at 60296 and keep advertising 60320 in status packets. Both receiver boundaries must remain 60296 while the missing list requests 60304, 60312 and 60320. Return the fragments, then send the next picture on the same socket. Repeat with a complete unit ending at 65528 and a recent status reporting 16. Expect 0, 8 and 16, including the wrap. A synthetic peer verifies the receiver's behavior. Live testing must establish which requests the goggles actually honor.

### From ordered payload to a decoder packet

`liveview.AVC.feed` uses FFmpeg's H.264 parser through PyAV. A transport unit can straddle a picture boundary. One picture can span several units. For each delivered chunk, the parser records its byte count, the first-arrival time of that unit and the current drain tick. As FFmpeg returns packets, the client removes the corresponding byte counts from the front of this list.

| Field in the resulting `AccessUnit` | How the Wi-Fi path obtains it |
|---|---|
| `first_ns` and `first_vcl_ns` | Both receive `begin`, the first-arrival estimate associated with the oldest contributing bytes. A prefix can precede the coded slice. |
| `last_ns` | The latest drain tick among the chunks consumed for this packet, bounded below by `begin`. It can include a wait for reordering. |
| `ready_ns` | Current parser feed tick when the packet became available. A later chunk can provide the lookahead. |
| `headers` and `nal_types` | Latest accepted SPS and PPS in this parser and the NAL types in the packet. |
| `key`, `slices` and `codec` | Presence of type 5, count of types 1 through 5, and `"h264"`. |

The parser remembers parameter sets of types 7 and 8 up to 65,536 bytes each. It emits a picture only if it sees at least one coded slice and has both parameter sets. A new connection creates a fresh parser. The HEVC cache and dropped settings clips never supply Wi-Fi headers. If the number of unconsumed bytes exceeds 8 MiB on input, the parser resets and raises an error. The outer connection loop handles the retry.

In Diagnostics, `Receiver.push` can forward the original compressed access unit to the recorder before the decoder evaluates it. The primary Wi-Fi decoder uses `avc=True` and closes flagged outputs. An unflagged output can still depend on unavailable earlier pictures.

<a id="tcpv-wifi-preview"></a>

### Rejoining between keyframes

A type-5 IDR picture lets the decoder start a new chain of reference pictures. The goggles can also refresh parts of the picture gradually. A viewer joining between keyframes can receive SPS, PPS and valid predicted slices for seconds without a reference picture. A decoder flag in this situation alone cannot establish packet loss.

The Wi-Fi worker tries ordinary decoding first. An original IDR input or an unflagged ordinary output ends the startup search. Otherwise `wifi_join.Join.consider` can try recovery on the input after eight flagged outputs or 24 inputs without output. If a recovery-point message in supplemental enhancement information (SEI) appears during the search, the first such message gives the original decoder another 90 input pictures from that point.

The helper examines up to eight candidate inputs to find one that it supports. It checks H.264 sequence and picture settings, a matching first predicted slice, progressive video and bounds on image size. Unsupported input leaves the original decoder running. See `_sequence` for the supported profiles, picture order modes and limits. `wifi_bootstrap.make_reference` reads the current H.264 headers and the first suitable predicted picture. On supported input it builds a neutral gray reference for the preceding frame number. A new decoder consumes this locally generated reference. No stored picture from an earlier connection enters the decoder. The dummy picture is never displayed, recorded or counted as an IDR. This method needs no new command to the goggles.

The helper reuses the stream's parameter sets, adds a temporary picture parameter set for a single intra-coded picture, and signals an inexact local recovery point. Only the local candidate decoder sees this temporary data. The candidate decoder takes over only after accepting the temporary input. A rejected candidate closes without replacing the original decoder. The temporary packet uses timestamp zero, reserved so delayed output can be recognized and released.

After priming, the viewer suppresses the first 48 unflagged camera pictures and waits at least 750 ms from priming. A genuine unflagged IDR bypasses the remainder of the wait. The goggles can progressively replace gray regions during that interval. These thresholds give the encoder time to refresh the scene. They cannot establish that every pixel has been refreshed.

| Output | Viewer behavior |
|---|---|
| Neutral reference or decoder-flagged output | Discard the surface. |
| Unflagged provisional picture past warm-up | Show the [persistent preview warning](#tcpv-warning) in Diagnostics. Only accept a new preview less than 350 ms old by its first contributing PC arrival. A [paused redraw](#tcpv-wifi-pause) keeps the unverified warning. Block Raw. |
| Unflagged IDR from the goggles | Release the provisional restriction and return to ordinary Wi-Fi handling. |

Use the last column of `frames.csv` to distinguish a preview from synchronized output. A preview can look complete while small regions or OSD digits remain wrong. It can continue indefinitely without an IDR. The [recorder](#tcpv-9) writes the original compressed stream, so a file may start late or stay blank even when Diagnostics has a moving preview.

### What to protect when changing the client

- Keep immediate acknowledgments and the **periodic** ACK kind separate. A change in the common parser can affect both the Wi-Fi picture and USB OSD.
- Keep the timer on the actual connection. A new `r.radio` permits a new warning. Merely rebuilding the decoder under load must leave the timer alone.
- Let the attempt loop close its socket and log the transport summary. **K** holds until reconnect or stop. A retry on a healthy Wi-Fi stream preserves its decoder. Do not transfer a previous connection's reference pictures to a new decoder.
- Check the clocks before attributing delay to the radio. `last_ns - first_ns` can include reassembly and the time waiting for a missing part. It cannot include an unknown interval spent producing or buffering the shared picture before its first bytes reached the PC.

[Chapter 11](#tcpv-11) reproduces the wrapped sequence, the wait for a successor, and parser lookahead entirely in memory. [Chapter 12](#tcpv-12) follows the evidence when a real link stops at one of these stages.

[Contents](#tcpv-contents)  ·  [Next — 5. Finding pictures in a byte stream](#tcpv-5)

<a id="tcpv-5"></a>

## 5. Finding pictures in a byte stream

Open `_app/hevc.py` alongside `Receiver.source()` in `_app/receiver.py`. This chapter follows the HEVC parser used by Visor Native USB and Custom TCP. The main puzzle is how the receiver can identify a picture when the network never tells it where one ends. Wi-Fi uses the H.264 parser from [chapter 4A](#tcpv-wifi). The two parsers meet at the same `AccessUnit` data class.

Look again at `s.recv(65536)`. The limit means **up to** 65,536 bytes. One read might end halfway through a picture. Another might finish that picture, contain two more, and end halfway through the next header. Even if the sender writes exactly one picture per call, the receiver gets no such guarantee. The `for a in p.feed(b, t)` loop works because `feed()` returns a list containing zero, one or several completed pictures.

### What the parser is looking for

**HEVC**, also called H.265, is the compression format. **Annex B** describes the byte-stream layout this viewer expects. Picture data and instructions for interpreting it travel in units called **NAL units**. NAL stands for Network Abstraction Layer. Each unit begins here with a recognizable start code, followed by a two-byte header and a payload. In hexadecimal, a start code looks like `00 00 01` or `00 00 00 01`.

A **slice** carries compressed data for part or all of a picture. A picture can contain several slices. An **access unit**, abbreviated AU, groups the slices of one picture with associated instructions. In this program, the result is an `AccessUnit` object. Its `data` remains compressed. Turning those bytes into image pixels is the decoder's job.

The parser treats NAL types below 32 as video coding layer units, abbreviated VCL. It recognizes several other types by number.

| Type | Meaning in this viewer |
|---|---|
| 0-31 | Coded picture data. The parser examines a flag indicating whether this is the first slice of a picture. |
| 16-23 | A subset of VCL. The parser sets `key=True` for this range on a first slice. It includes IDR and CRA random-access pictures. |
| 32, 33, 34 | Video, sequence, and picture parameter sets, often written VPS, SPS, and PPS. These carry decoding settings such as picture dimensions and coding options. |
| 35 | Access unit delimiter. It can announce the next group of units. |
| 39 | Prefix supplemental enhancement information, or SEI. It accompanies the following picture. |
| 41-44, 48-55 | Additional types the program treats as prefixes. |
| Other non-VCL types | They can follow the current picture. A standalone suffix before any slice is discarded. |

In `_PREFIX`, the expression `*range(41, 45)` supplies 41 through 44. Python excludes the upper endpoint.

**Two independent requirements matter when joining a live feed.** The decoder needs settings from the parameter sets. It may also need earlier pictures because a predicted picture can tell the decoder how to modify an image it already holds. A random-access picture can provide a new starting point. IDR means instantaneous decoding refresh. CRA means clean random access and has different rules for pictures around that point. The flag classifies these units. The decoder can still report damage.

This distinction explains why a fresh connection may receive many bytes before a usable image appears. Copying the three parameter sets into a new decoder cannot reconstruct missing reference pictures. It also explains the value of keeping the working decoder alive when you press Space.

### How the code recognizes a boundary

`AnnexB.__init__()` starts with an empty mutable byte buffer, an empty header cache, an empty queue of arrival times, and counters set to zero. That state persists across calls to `feed()`. Constructing a new parser for every read would discard partially received units.

1. **Append one read.** `feed(chunk, arrival_ns)` extends `_buf`, a Python `bytearray`, and adds a timestamp entry to `_marks`. An empty chunk returns an empty list. The socket reader handles connection closure separately.
2. **Find a start code.** The parser searches for the three-byte pattern `_START`. If there is an extra zero immediately before the match within the current span, it assigns that zero to the next unit. If the search fails, it preserves a possible split start code by resuming the search near the last two bytes. It retains the unfinished unit in the buffer.
3. **Read only the necessary header bytes.** `head` points to the first byte after the three-byte pattern. The expression `(b[head] >> 1) & 63` shifts right by one bit and retains six bits for the type. A first header byte of `0x02` therefore gives type 1. For VCL, the parser needs one more byte after the two-byte header. The high bit of that byte, tested with `& 128`, indicates the first slice. If the header or flag is incomplete, the next call resumes at the same match.
4. **Finish the preceding NAL.** The start of this unit reveals where the preceding unit ended. `_close_nal(start, pos)` considers the interval from `start` through `pos - 1`. It copies a retained unit, including its start code, into immutable `bytes`. The temporary `memoryview` lets it select that interval without making an extra mutable slice first.
5. **Check the new header.** A set forbidden bit in byte one or zero in the low three bits of byte two makes this header invalid. The parser sets `_current` to `None`. It will count the invalid span as discarded once it knows where that span ends.
6. **Decide whether a picture is ready.** If the accumulated group contains slices and the new unit starts a picture or belongs to `_PREFIX`, `_emit()` finishes the old group. Another slice with its first-slice flag clear continues the current picture. The parser saves the new unit's type and first-slice flag in `_current`.
7. **Retain unfinished work.** `_discard(n)` removes the consumed bytes, advances the absolute offset `_base`, and discards expired timestamp entries. The parser adjusts `_scan` so its next search begins at the correct position in the shortened buffer.

The boundary test never assumes a frame rate or a fixed slice count. It also introduces **lookahead**. The last byte of a picture can already be in memory while the program waits for enough of the following unit to recognize the boundary. This can cost part of a frame interval. It can also cost zero additional reads when the following header is already in the same chunk.

### A split start code, byte by byte

Consider three invented reads. The bytes exercise the parser only. They do not form playable video. The clock values are arbitrary nanoseconds chosen to make the arithmetic visible.

| Read | Time | Absolute byte positions | Bytes in hexadecimal |
|---|---:|---|---|
| A | 100 | 0-9 | `00 00 01 02 01 80 AA BB 00 00` |
| B | 200 | 10-13 | `00 01 02 01` |
| C | 300 | 14 | `80` |

After A the parser knows a first slice has started. It cannot tell where the slice ends. After B it sees the next four-byte start code spanning positions 8-11. It also sees a type 1 header at positions 12-13. The first-slice flag is still missing. Both calls return `[]`.

Read C supplies the flag at position 14. Its high bit is set. The three-byte search found a match at 9, and the extra preceding zero moves the true boundary back to 8. The first picture therefore occupies positions 0-7. The parser emits those eight bytes and keeps the new unit beginning at position 8.

How does the parser remember that byte 7 arrived earlier? `_marks` holds pairs of **exclusive end offset** and **read time**. The three entries are `(10, 100)`, `(14, 200)`, and `(15, 300)`. An exclusive end of 10 means the last included position is 9. For a buffer index `i`, `_time_of(i)` computes the absolute position `_base + i` and removes entries whose ends are less than or equal to that position. The first remaining entry supplies the time. This works because lookups proceed forward. Calling the private method to inspect older bytes could change the parser's state.

For the first picture, `first_vcl_ns` and `last_ns` both equal 100. Its `ready_ns` is 300. The recorded read span is zero and the boundary wait is 200 ns. The second picture's start code also began in A, so its first-byte timestamp is 100 too. Many bytes can share one read timestamp. The clock measures when the PC received a chunk from the socket API. It cannot establish the arrival time of individual bits on the cable.

You can reproduce this result from the release root in PowerShell. The example keeps all bytes in memory and opens no sockets.

```powershell
@'
from hevc import AnnexB

p = AnnexB()
assert p.feed(bytes.fromhex("00 00 01 02 01 80 AA BB 00 00"), 100) == []
assert p.feed(bytes.fromhex("00 01 02 01"), 200) == []
first, = p.feed(bytes.fromhex("80"), 300)
assert first.data == bytes.fromhex("00 00 01 02 01 80 AA BB")
print(first.first_vcl_ns, first.last_ns, first.ready_ns)
second, = p.flush()
print(second.first_vcl_ns)
'@ | & ".\_app\runtime\python.exe" -I -B -
```

Expect `100 100 300` and then `100`. The comma in `first, =` unpacks exactly one result. This makes a missing or extra picture easy to catch. Here `flush()` tells the parser this short input has ended.

### What leaves the parser

`_close_nal()` accumulates `_parts`, `_types`, `_slices`, and `_size` for the current group. It updates `_first`, `_vcl`, `_last`, and `_key` as it learns about the picture. `_emit()` joins the compressed parts and creates a frozen data class. Freezing prevents ordinary reassignment of fields. The receiver and recorder can share the same immutable picture safely.

| `AccessUnit` field | Meaning for TCP HEVC |
|---|---|
| `data` | Original retained Annex B bytes, in order, including any in-band parameter sets. |
| `first_ns` | Read time of the first retained byte, which may belong to a prefix. |
| `first_vcl_ns` | Read time of the start code of the first coded slice. This is the starting point used for local frame timing. |
| `last_ns` | Read time of the final retained byte belonging to this group. |
| `ready_ns` | Read time when there was enough evidence to release the group. |
| `key` | Random-access classification from the first slice's NAL type. |
| `headers` | The parser's complete VPS, SPS and PPS, concatenated in that order. The receiver can supply a saved block when live headers are incomplete. |
| `nal_types` | Ordered tuple of retained NAL type numbers. Repetitions are meaningful. |
| `slices` | Count of retained VCL units in this picture. |
| `partial` | A snapshot of the live `(type, bytes)` pairs while only one or two parameter sets have arrived. Empty before any arrive and once all three are available. |
| `cached` | Initially false. The startup logic sets this on copies using saved settings in the diagnostic path. |
| `codec` | Defaults to `"hevc"`. The Liveview parser explicitly sets `"h264"`. |

`_reset_au()` clears the current group. The parser's `_params` dictionary survives. It stores the latest complete NAL unit of each type in `_PARAMS`. Once all three exist, the parser rebuilds `headers` in VPS, SPS, PPS order. A running decoder retains its own configuration. This implementation assumes one active set of each type and a single video layer. It does not resolve multiple parameter set IDs.

### How the receiver joins an HEVC stream already in progress

Imagine connecting just after the goggles have transmitted the decoding settings. Waiting for the next set can dominate startup. The viewer keeps three sources of information separate.

| Source | Lifetime | Use |
|---|---|---|
| `AnnexB._params` in `hevc.py` | One parser on one TCP connection | The sets that actually arrived live. |
| `Cache.data` in `header_cache.py` | One receiver, across connection attempts | A candidate block read from disk, imported from a clip or learned during decoding. |
| `Startup` in `header_cache.py` | One connection attempt, until complete live settings arrive | Compares the candidate with available live evidence and decides which pictures may go to the decoder. |

Wi-Fi takes a separate route. Its `AVC` parser emits a picture only when both H.264 parameter sets are available. These settings belong to the current connection. A fresh Wi-Fi attempt starts a new parser, while recovery from a full decoder queue on the same link can still use the current sets.

`Receiver.source()` calls `startup.choose(a, a.partial, self.begin)` for each completed access unit while startup is pending. The last argument is a function the decision code can call to invalidate a provisional decoder session. Passing `a.partial` is deliberate. A single `feed()` can complete several pictures and update the parser's current settings. Each picture carries the partial settings that were known when that picture was assembled.

1. **Prefer complete live settings.** If `a.headers` is present, mark startup ready and use the live data. If saved settings had already been activated and the complete live block differs, call `begin()` so the new input starts a new decoder session. Future access units on this connection follow the usual live path.
2. **Allow a short wait for missing settings.** The first access unit without a complete set establishes a deadline at `a.ready_ns + WAIT_NS`. Here `WAIT_NS` is 750 million nanoseconds, or 750 ms. The clock starts with a parsed picture. A connection that has delivered no complete pictures cannot reach this decision by waiting alone.
3. **Reject contradictory evidence.** When partial sets change, compare each available NAL with its saved counterpart after removing the start code and trailing zero padding. A mismatch discards the candidate for this attempt. If the decoder was already using it, `begin()` invalidates that session too. The code never constructs a new block by mixing unrelated live and saved sets.
4. **Take an early opportunity.** If a compatible candidate exists, try it immediately on a key picture, even during the 750 ms grace period. Otherwise the first picture at or beyond the deadline can activate it. With no suitable settings, `Receiver.source()` increments `idx` and withholds the picture from `push()`. The input counter can therefore increase while the decoder queue is empty.
5. **Check the decoded result.** On the diagnostic path, `dataclasses.replace` gives the access unit the candidate headers and `cached=True`. While starting from saved settings the decoder withholds damaged output and waits for an unflagged key picture to establish synchronization. Chapter 6 traces this decision. The parser remains free to report new live settings.

**Example.** Suppose the first headerless picture arrives at time zero and a key picture appears 240 ms later. A compatible saved block can be tried at 240 ms. If it works, the picture can appear before the deadline. In a second run, suppose all pictures up to 750 ms are predicted pictures. The receiver can start submitting those at 750 ms, but a usable key picture might first arrive at 1,400 ms. The configured 750 ms is a threshold for trying a candidate. It places no upper bound on the wait for an image.

### How settings reach the next launch

The cache filename is the hexadecimal SHA-256 digest of the lowercased host, a colon and the decimal TCP port, followed by `.bin`. Look in `settings/headers` beneath the release directory. A USB and a Custom TCP profile using the same host and port share a cache key, so even an intact cache file can be inappropriate after an air-unit or mode change.

Each file holds a 32-byte digest of its payload and then the three parameter sets. `read_file()` checks the digest. `split_sets()` enforces a 65,536-byte payload limit, checks the order and header bytes and rejects extra NALs. These checks catch malformed files. Only a decoder can test the result against the live stream.

When a clean diagnostic key picture returns, the decoder passes its header block to `Cache.confirm()`. An eligible changed block is remembered in memory, and a single-worker executor writes a temporary file and replaces the target with `os.replace`. This keeps file writing off the decoder thread. If writing fails, the working settings can still help in the current run. Look for the message about folder access before assuming the next launch will benefit.

You can also supply a trusted `.mkv` or `.hevc` file from a matching setup as the optional positional argument. Select Visor Native USB or Custom TCP and keep the file inside the release directory. The argument parser rejects a settings clip with Wi-Fi. `from_clip()` checks that the first video stream is HEVC, uses the `hevc_mp4toannexb` bitstream filter and examines up to 601 demuxed packets, indexed 0 through 600. A valid block becomes the in-memory candidate for a live check. The recorded picture stays out of the display path. Import alone does not write the cache. A ZIP of timing logs has no such parameter sets.

### Incomplete data and recovery

- When a viewer connects in the middle of a picture, continuation slices arrive without the first slice. `orphan_slices` counts those discarded VCL units. `dropped_bytes` counts discarded bytes, including unrecognized leading data. The two counters have different units.
- If `_emit()` sees only prefixes, it counts the bytes as dropped. It never queues a picture with zero slices.
- After scanning a read, the parser checks `_size + len(_buf)` against `max_bytes`, which defaults to 16 MiB. When the unfinished data exceeds that limit, it counts the discarded bytes, resets the group and search state, and keeps up to three trailing bytes for a split start code. This limit covers pending picture bytes. It excludes temporary copies, emitted pictures, and the header cache.
- A known complete file has a definite end. `flush()` closes the final NAL, emits the remaining picture if possible, and clears the remaining buffer and scan state. It uses the last available read time. Calling it after every read would manufacture false boundaries.
- A live disconnect may interrupt a slice. `Receiver.source()` abandons that parser and creates a new one on reconnect. The separate `c.decode(None)` call used during a manual disconnect asks the decoder to drain pictures it has already received. It cannot complete a missing NAL.

### Inspect a local HEVC recording without opening the viewer

For an optional exercise, place a copy of a short, trusted Annex B HEVC elementary stream named `sample.hevc` beside `TCP Video Streamer.exe`. An MKV container requires demultiplexing first. Renaming an MKV file will not convert it. The example below reads a complete file, collects the compressed pictures and deliberately uses small reads to exercise the parser. Use a brief clip because the final comparison keeps the parsed pictures and two copies of the compressed bytes in memory.

Run this block in PowerShell from the release directory. It uses the embedded Python interpreter and does not start the viewer.

```powershell
@'
from pathlib import Path
from time import perf_counter_ns
from hevc import AnnexB

parser = AnnexB()
pictures = []
path = Path("sample.hevc")
with path.open("rb") as source:
    while chunk := source.read(97):
        pictures.extend(parser.feed(chunk, perf_counter_ns()))

print("Before flush", len(pictures))
pictures.extend(parser.flush())
print("After flush", len(pictures))
if pictures:
    print("First picture", pictures[0].nal_types)
print("Slice counts", sorted({p.slices for p in pictures}))
print("Random access", [i for i, p in enumerate(pictures) if p.key])
print("Dropped bytes", parser.dropped_bytes)
print("Orphan slices", parser.orphan_slices)
print("Exact byte match", b"".join(p.data for p in pictures) == path.read_bytes())
'@ | & ".\_app\runtime\python.exe" -I -B -
```

The `:=` operator saves each read in `chunk` and tests whether it contains any bytes. `extend()` adds the individual pictures from each result. If a final picture is still waiting for a boundary, `flush()` releases it. A stream that starts in the middle of a picture may legitimately show discarded bytes and a failed byte comparison.

Repeat with `65536` in place of `97`. Expect the same pictures, slice counts and random-access positions for an ordinary well-formed recording. Read times can differ substantially, since the clock measures local file reads in this exercise. An exact byte match confirms that framing preserved the data, without proving the stream is decodable.

For more offline exercises, see [chapter 11](#tcpv-11).

[Contents](#tcpv-contents)  ·  [Next — 6. Queues, decoding and picture ownership](#tcpv-6)

<a id="tcpv-6"></a>

## 6. Queues, decoding and picture ownership

### Why there are two different places to wait

Picture 101 might tell the decoder how to change parts of picture 100. Picture 102 may depend on the result. Dropping compressed picture 101 can therefore damage picture 102. Once the decoder has reconstructed those pictures and retained its own references, the viewer can usually skip showing 101 and put 102 on screen instead. That distinction drives the design of `Receiver`.

The same primary queue handles both HEVC and H.264. On USB only native HEVC enters that queue. `Auxiliary` has its own queue and software decoder. The normal decoder can supply either graphics for the hybrid picture or the full shared picture during fallback. Two temporary software decoders can also supply [unverified graphics in Diagnostics](#tcpv-usb-preview). On Wi-Fi the shared H.264 picture itself goes through the primary GPU decoder.

| Object | Contents | Policy |
|---|---|---|
| `q` | Complete compressed access units and a tag, plus an occasional drain request | First in, first out, up to 40 items |
| `latest` | One decoded GPU picture and its tag | Replace a waiting picture when a newer one is available |
| `frames` | Diagnostic timing records for pictures replaced in `latest` | The UI collects these as skipped pictures |
| `events` | Timestamped messages from `say()` and other session or decoder events | The UI collects these for status and optional logging |

A **FIFO** is a first-in, first-out queue. Python's `queue.Queue` coordinates the producer and consumer. The other two queues, `frames` and `events`, are unbounded `SimpleQueue` objects. Their entries hold bookkeeping data. They can retain metadata such as parameter sets without retaining GPU textures. They can still grow if the UI stops consuming them.

At a steady 100 pictures per second, 40 queued pictures represent about 400 ms of input. At 30 pictures per second they represent about 1.33 seconds. These are examples of a full queue. Decoding normally begins as soon as one item becomes available.

### The three shapes of a queue item

The decoder takes `a, m = self.q.get(timeout=0.1)`. It wakes as soon as an item arrives. The timeout gives it a chance to check `stop` on an idle stream. Before reading deeper, identify the shape of the tuple.

| First element `a` | Second element `m` | Purpose |
|---|---|---|
| `AccessUnit` | `Stamp` | Diagnostics, including establishing decoder state |
| `AccessUnit` | Integer session number | Raw, using the working decoder |
| `None` | Integer session number | Drain the decoder after a manual cut |

Both Raw and the drain use an integer. This is why the Raw branch tests `a is not None` as well as `isinstance(m, int)`.

### Following a diagnostic picture through `push`

In Diagnostics, `push(a)` first offers the compressed access unit to `recorder.feed()` if the recorder exists. That call returns immediately when recording is inactive or the picture lacks headers. An active recorder can keep data even if the display path subsequently falls behind. Pictures withheld earlier by `Startup.choose()` never reach this point.

On USB, the recorder sees native HEVC even when the window shows shared UDP video. If native input stops, there are no replacement video bytes to record. Conversely, an unavailable hardware decoder can leave a healthy HEVC recording running behind the shared picture. On Wi-Fi the recorder sees the shared H.264 bytes with any graphics that the goggles included. A Wi-Fi picture skipped after a decoder error can still be in a recording. Warnings drawn by the PC stay out of all recordings.

The source increases `idx`, checks for overload and, on the normal path, creates a `Stamp`. This small Python data object travels with the picture. The `slots=True` setting gives its instances a fixed set of fields. The fields acquire values at different stages.

| Fields | Meaning |
|---|---|
| `session`, `idx` | Stream generation and positive input identifier |
| `first`, `last`, `ready` | Local input, completion and boundary times in nanoseconds, with transport-specific meanings below |
| `pending` | Most recent unread TCP byte sample, or -1 for Wi-Fi |
| `size`, `slices`, `key` | Compressed byte count, picture slice count and parser's random-access flag |
| `start`, `done` | Beginning of the decode call and the time a decode call returned this output |
| `clean`, `corrupt`, `hw`, `provisional` | Synchronization history, current decoder error flag hardware decoding indicator and Wi-Fi preview status |
| `settings`, `cached` | Header block carried for confirmation on a key picture, and a flag indicating use of provisional settings. The header field is empty for other pictures. |

The three input timestamps come from `a.first_vcl_ns`, `a.last_ns` and `a.ready_ns`. Their interpretation depends on how the picture reached the parser.

| Field | TCP HEVC | Wi-Fi H.264 |
|---|---|---|
| `first` | Read containing the first coded slice's start code. Prefixes can arrive earlier. | Earliest fragment read among all contributing units. In Wi-Fi mode, `AVC(earliest=True)` checks every chunk because a later unit in stream order may have arrived first. Units may include prefixes or other pictures. |
| `last` | Read containing the last retained picture byte. | Latest time at which a contributing transport unit was passed from reassembly into the parser. |
| `ready` | Read that revealed the boundary. | Processing tick when `AVC.feed()` emitted the packet. |

For TCP, `pending` belongs to the read that let the parser emit the picture. Several pictures can share the same sample. For Wi-Fi, `last - first` can include waiting for a missing fragment or an earlier unit. A value of -1 in `unread_B` means there was no measurement. It cannot establish that a receive queue was empty.

**Worked example.** A Wi-Fi unit starts arriving at 10 ms. Reassembly releases it at 31 ms and a later unit lets the parser emit its picture at 43 ms. If that picture fits in the first unit, the log attributes 21 ms to receive and 12 ms to lookahead. Both quantities start from events on the PC. Neither measures time spent in the goggles before transmission.

After setting `self.headers` to indicate whether configuration bytes are available, the producer uses `put_nowait`. It can do this after a capacity check because a single producer adds compressed items. Adding a second producer would require revisiting that assumption.

### When the decoder falls behind

On seeing the queue full, `push()` increments `overflows`, raises `await_key` and removes outstanding compressed entries. It counts the entries it removes in `dropped`. Then it tests the incoming picture, including the one that first triggered the overload.

| Input | What can restart decoding after overflow? |
|---|---|
| USB or Custom TCP | A key picture with HEVC headers. Other pictures count as dropped until both conditions hold. |
| Wi-Fi | Any picture with the current H.264 SPS and PPS available. The decoder can try a predicted picture immediately. It may still need a later IDR to recover. |

When a suitable picture arrives, `begin()` advances the session, clears old state and allows that picture into the ordinary diagnostic path. The receiver keeps the existing socket and parser. Raw notices `await_key` or the session change and returns to Diagnostics. A long interval between HEVC keyframes can therefore make a single overload visible for several seconds.

**Which session changed?** `r.session` identifies a run of decoder input. `r.radio` holds the Wi-Fi `Session` object created for a particular link attempt. A USB overlay has its own `r.aux.link`. The distinction matters when tracing a reset.

| Event | Primary decoder | Network state |
|---|---|---|
| Enter or leave Raw | Keep it | Keep the current link and parser |
| Change only USB OSD | Keep it | Close any temporary fallback feed and start or close the hybrid receiver |
| USB decoder failure that triggers `retry_usb()` | Retire it and wait for an eligible retry. The input session number stays the same. | Keep the TCP link and parser. The window can independently use the shared feed. |
| Overflow or a conflict with active provisional HEVC settings | Invalidate old input through `begin()`. Replace the decoder when new input reaches it. | Keep the primary link and parser |
| New connection attempt | Start a new input session | New socket and parser. Wi-Fi gets a new `r.radio` object. **R** on a progressing Wi-Fi link can leave all three unchanged. |

For example, a Wi-Fi overflow can take `r.session` from 7 to 8 while `r.radio` remains the same object. The five-second Wi-Fi warning tracks the link object, so recovering from this backlog does not restart its timer. A new Wi-Fi connection starts its own interval on the first successful presentation. The recorder follows the input session number. Because `push()` feeds the recorder before checking queue capacity, the picture that triggers recovery can still go into the old clip. The next eligible input with a changed session number starts another clip, even on the same link.

The counters answer different questions. `idx` advances before the overload decision and also when startup withholds a picture. Some IDs never reach the decoder. A decoded picture that was replaced before presentation can still have a log row. An access unit discarded before decoding has no completed frame record. The usual Raw path bypasses `idx` entirely. A gap in the log cannot tell you how many pictures the camera generated.

### Establishing decoder state and matching output

`Receiver.decode()` creates an `ExitStack` to own the active decoder and calls `_decode(owner)`. The decoder thread keeps its own local `session` value. `self.session` belongs to the receiver as a whole. This distinction lets the worker detect that the source changed while it was busy. It also lets USB restart just the decoder by resetting the local number to -1.

1. Ignore a diagnostic item from an obsolete session. When a current item has a different session number from the local one, check any pending USB retry delay. Once eligible, close the previous decoder if present and call `self.native_decoder(avc=self.wifi)`. False selects HEVC for USB and Custom TCP. True selects H.264 for Wi-Fi. Register `c.close` with the stack, clear the matching table and reset the local readiness, synchronization, output and error state.
2. Before the first successful send, require an available header block. If the current access unit lacks any required parameter type in its own bytes, prepend `a.headers`. HEVC requires 32, 33 and 34. H.264 requires 7 and 8. Once the decoder has accepted input, it can reuse this configuration.
3. Wrap the compressed bytes in an `av.Packet`. Put the positive `m.idx` in `pkt.pts` and store `index[m.idx] = m`. A PTS usually denotes a presentation timestamp. Here the viewer uses the field to carry an identifier through FFmpeg. There is no scheduled wait until that number is reached.
4. Record `m.start`, call `c.decode(pkt)` and read the clock again. A successful call sets `sent` even if it returns an empty list. The decoder may need further input before it can produce a picture.
5. For a diagnostic output, retrieve `index.pop(f.pts, None)`. This removes and returns the corresponding stamp. Apply the damage and saved-settings checks below. For pictures that pass, use the completion time of the call that produced the picture, record flags, check the session and publish if still in Diagnostics.

For an illustrative sequence, suppose the decoder accepts packet 41 and returns no picture. The call for packet 42 then returns a picture carrying ID 41. The viewer looks up stamp 41. Its decode interval runs from the start of the earlier call through the end of the later call. That interval includes waiting for packet 42. It cannot be read as the number of milliseconds the GPU spent doing arithmetic.

The lookup table retains at most 256 tags, evicting the oldest insertion first. On a missing tag, the worker closes the output texture and increments `errors`. This bounds memory if inputs fail to produce matched outputs.

### Waiting, errors and confidence in a picture

`sent` means a packet was accepted. `outputs` counts matched diagnostic outputs that passed the damage and saved-settings checks. `clean` records evidence of synchronization. These variables answer different questions.

- With no accepted output after 60 attempts, a subsequent non-key input causes a waiting message and resets the attempt counter. The viewer keeps trying.
- For a diagnostic packet error handled without retiring the decoder, the worker increments both the local failure counter and `errors`, clears `clean` and removes that packet's tag. The first failure and every hundredth report error text and guidance. Receiving output in the diagnostic loop resets the failure counter. USB has a separate rule for repeated rejections, described below.
- With complete **live HEVC** settings, a damaged output can still be displayed on USB or Custom TCP. Its `corrupt` flag clears `clean`. A later unflagged key picture establishes `clean` again. Diagnostics marks damage with `CHECK IMAGE` and uncertain synchronization with `VERIFY PICTURE`.
- With **Wi-Fi H.264**, the worker closes flagged output. During startup, repeated flagged pictures can lead to the [recovery preview](#tcpv-wifi-preview). An unflagged provisional picture still carries a warning. A genuine unflagged IDR restores the ordinary display rules.
- With **saved HEVC** settings, the worker closes a corrupt output before publishing it. It also closes an unflagged predicted picture while still unsynchronized. An unflagged key picture can establish `clean`. A key picture rejected for damage can trigger `Saved settings did not work`. It is worth checking both the camera mode and the quality of the input.
- Only after the current-session check can a clean HEVC diagnostic key picture with settings reach `Cache.confirm()`. The receiver skips confirmation while Raw is active.
- The manual drain calls `c.decode(None)` only for the current, already started decoder. Any returned pictures pass through the same matching code. A USB drain failure can retire the decoder, but the viewer stays disconnected until asked to reconnect.

An unexpected exception reaching `worker()` prints a traceback, records `failure`, posts an event, sets `end` and requests `stop`. The window checks this state. Ordinary connection retries happen in the TCP loop or `wifi_liveview.stream()`, so they need not terminate the viewer.

### Recovering a USB decoder without reconnecting

A valid TCP stream can keep delivering HEVC while the hardware decoder is unavailable. The receiver handles this case inside `_decode()`. It keeps the network worker independent so a recording can continue and the window can use [USB fallback](#tcpv-fallback).

1. **Classify the failure.** `USB_DECODER_ERRORS` includes `GPUError`, `OSError`, `RuntimeError`, `av.FFmpegError` and `ValueError`. During USB decoder creation or drain, any of these triggers `retry_usb()`. During a normal packet submission, an isolated `ValueError` can mean damaged input. The worker retries on the existing decoder until three consecutive submissions raise `ValueError`. A successful call clears this count even when it returns no pictures. Other listed exceptions retire the decoder immediately. A returned picture flagged corrupt is a separate case governed by the picture rules above.
2. **Discard failed decoder state.** `retry_usb()` removes and closes the waiting texture, clears packet tags, resets the local session and `sent`, then closes the decoder through the stack. It increments `errors` and posts `Retrying USB video decoder` with the reason. It keeps the TCP socket, live parser, header cache, input session and recorder. It opens no socket of its own.
3. **Wait for fresh input.** `USB_RETRY_NS` sets a one-second delay. The worker keeps consuming queue items during that interval. When the delay expires, a current diagnostic picture with headers can create a new decoder. An empty queue causes no retries. If the new decoder needs references, there can be a further wait for a usable picture.

For example, suppose the decoder fails at 10.0 seconds. At 10.5 seconds the recorder may still be receiving compressed pictures. The first eligible input processed at or after 11.0 seconds can trigger another decoder creation. The separate display grace period runs from the window's own presentation history. The two waits can overlap. A new decoder can produce a working image before a shared picture is ever needed.

This retry policy applies to the Visor Native USB profile with either OSD setting. Custom TCP and Wi-Fi keep their own error handling. Loading the bundled GPU component at startup happens earlier, before this worker runs.

### How Raw preserves a running decoder

The full shared USB fallback picture is available in Diagnostics only. When Space is accepted on a primary picture, `switch_raw(session)` stops any active recording, sets `raw_session` under a lock, clears a previous error and empties the waiting picture slot. Returning uses `switch_raw(None)`. Neither direction flushes a working decoder or resets the compressed queue. Dependencies already in transit can still be decoded.

On the normal Raw path, `push` sends only `(a, self.session)`. The decoder requires agreement between the item's session, its local session and the receiver's current session, plus a successful previous send. It calls `c.compressed(a.data, -a.first_vcl_ns)`. This avoids constructing a diagnostic stamp and a Python `av.Packet` for every new picture.

The minus sign is intentional. A positive token identifies a diagnostic packet. A negative token encodes a Raw frame's local input time from `first_vcl_ns`. A delayed diagnostic output can emerge during a Raw call. The worker removes its old lookup entry and closes that texture. A delayed Raw output emerging in Diagnostics is likewise released. This avoids displaying a leftover picture with the wrong interpretation of its timestamp.

`raw_picture()` publishes only when the requested Raw session, the frame's session and the receiver's current session agree under the lock. `allow_flagged` depends on the primary source. Both `gpu_view.raw_blocker()` on entry and `Receiver.raw_picture()` during playback use this policy.

| Primary source | May a fresh decoder-flagged picture appear in Raw? |
|---|---|
| Visor Native USB, OSD off | Yes. Raw can show breakup during a late join. |
| Visor Native USB, OSD on | Yes for native video. The auxiliary decoder independently rejects damaged shared images. |
| Custom TCP | No. A flagged diagnostic picture blocks entry. A flagged Raw output clears the waiting picture and signals a problem. |
| DJI Standard Wi-Fi | No. Wi-Fi recovery preview is restricted to Diagnostics even when its decoder flag is clear. A flagged Raw output signals a problem. |

Read `corrupt` and `provisional` separately. A frame with `clean=False` may still be unflagged. While entering Raw from Diagnostics, the viewer also checks the connection, session, queue recovery and picture age. Raw hides the usual status strip. An unexpired Wi-Fi latency warning or USB recovery confirmation continues across the mode change. Return to Diagnostics to check suspected breakup.

On a rejected Raw surface, `raw_issue` becomes `Decoder flagged damaged pictures`. An isolated Raw decode `ValueError` sets it to `Decoder rejected video input`. Both paths signal the window. A valid publication clears the issue. If the frame's session no longer matches, the worker closes it.

If the USB decoder must be retired during Raw, `retry_usb()` sets `raw_issue` to `USB video decoder unavailable` and raises `raw_available`. The worker discards subsequent Raw inputs because the decoder has lost its state. The window returns to Diagnostics when the recovery deadline expires. Diagnostic items can then supply the headers needed for a new decoder. USB fallback decisions also resume there.

The Raw display loop recovers the positive input time with `-surface.pts` and adds 120 ms to determine expiry. That clock starts with the first slice's read for TCP or the contributing transport unit's first recorded arrival for Wi-Fi. It cannot detect delay already accumulated upstream. After a successful presentation, the separate recovery deadline is 800 ms from that same input time. Prolonged failure to present a fresh picture returns the viewer to Diagnostics. [Chapter 7](#tcpv-7) follows the display loop.

### Who must release each picture?

The shared slot `latest` acts as a one-item mailbox. In Diagnostics it holds `(stamp, texture)`. In Raw it holds `(session, texture)`. A texture here is a Python wrapper retaining a native decoded frame, which in turn holds graphics resources. Leaving these references alive indefinitely can exhaust the decoder's available surfaces.

- The decoder publishes under `self.lock`. A thread holding this lock has exclusive access to the mailbox operation. A replaced texture is closed. The old diagnostic stamp can still go to `frames` without keeping the pixels alive.
- After a resize, `fresh_pending(tick)` checks the slot under the same lock without taking ownership. It accepts only a Diagnostics stamp from the current session with less than 350 ms since the first contributing read on Wi-Fi or since decode completion on other sources. The [display loop](#tcpv-7) can then try the latest primary picture before switching to the waiting screen or USB fallback.
- `fetch()` or `fetch_raw()` takes the pair and clears the slot in one locked operation. The Raw version also clears the signal under that same lock. A later publication can raise it again.
- The window owns a fetched texture. Its `finally` block calls `surface.close()` for skipped pictures and for accepted pictures outside Wi-Fi Diagnostics. A successful Wi-Fi Diagnostics submission transfers ownership of that one surface to [`WifiHold`](#tcpv-wifi-pause). New frames can arrive in the mailbox during drawing. In `gpu_native.py`, `Texture.close()` clears its handle and calls `ft_release` once. Releasing the wrapper's native frame allows FFmpeg to reclaim the surface when all references are gone.
- A session reset, mode change, USB decoder retirement or shutdown releases any texture still waiting in the slot. A batch returned after a session change can contain multiple stale surfaces. The worker closes each of them. In new code, prefer explicit release in a `finally` block.

The lock protects the handoff. It cannot freeze the network or make checks performed at different times into one atomic operation. A session can change while the decoder is inside a native call or while the UI holds a fetched texture. This explains why session and mode tests recur on both sides of the mailbox.

The window owns and closes a temporary fallback feed. `Receiver.close()` sets `stop`, closes the optional hybrid receiver, waits up to one second for each primary worker other than the caller and closes the recorder and header cache if present. It releases the last waiting texture. The workers are daemon threads. A timed `join` limits how long the caller waits, without forcibly stopping a stuck native call. The cache's executor waits for submitted writes during shutdown. A one-second join therefore gives no bound on total shutdown time.

`owner.close()` runs the active decoder's registered close callback on session replacement or USB decoder retirement. The stack can then own the next decoder. Leaving the `with ExitStack()` block also closes any remaining decoder, including when the worker exits through an exception.

[Contents](#tcpv-contents)  ·  [Next — 7. The window, shortcuts and Raw mode](#tcpv-7)

<a id="tcpv-7"></a>

## 7. The window, shortcuts and Raw mode

Start with Visor Native USB and turn **OSD** on. Wait for a moving native picture, then press **Space**. The keyboard legend disappears while the flight voltage can stay visible. Return to Diagnostics, select DJI Standard Wi-Fi and press **Space** again as soon as video starts. Now the goggles' graphics and a two-line warning can both remain visible. Why does the same key produce different results?

Follow `run_gpu(o)` in `_app/gpu_view.py` in `3.0.3`. The main thread owns the video window. Diagnostics runs in its outer loop. Raw is a second loop called `play_raw`, entered through `switch_view`. Both take pictures from the same receiver and draw into the same window. Properties opens a second, temporary window when you request it. Changing how you view a stream and changing which stream you receive are separate operations.

### What changes when you press Space?

```mermaid
flowchart TD
    A["Diagnostics"] -->|"P"| B["Properties draft"]
    B -->|"Cancel or save"| A
    A -->|"Space"| C{"Eligible primary picture and no active USB fallback?"}
    C -->|"No, show reason"| A
    C -->|"Yes"| D["Stop recording and enter fullscreen Raw"]
    D --> E["Draw the current source with its graphics policy"]
    E -->|"Space"| A
    E -->|"P, leave Raw first"| B
    E -->|"Picture expires"| F["Try to blank the screen"]
    F -->|"Fresh picture accepted"| E
    F -->|"Recovery deadline"| A
    E -->|"Session interrupted"| A
```

The diagram uses the default bindings. The key to predicting what survives in Raw is to identify who supplied each graphic.

| Pixels on the screen | Who draws them? | What does Raw do? |
|---|---|---|
| Gold dragon and connection message | SDL draws the waiting screen before a picture is available. | Raw requires a fresh primary picture and never draws the dragon. |
| Shortcut keys, counters and status | The viewer draws the ordinary diagnostic strip. | Omits them. |
| USB hybrid OSD | The viewer extracts symbols from a second USB stream and draws them over the native picture. | Uses only symbols from fresh, normally decoded shared pictures. Unverified graphics stay in Diagnostics. |
| Goggles graphics in the Wi-Fi picture | The goggles encode them into the shared video sent to the viewer. | Displays them as part of the picture. |
| Temporary Wi-Fi warning | The viewer supplies a separate two-line strip. | Keeps it for the remainder of the same five-second interval. |
| Wi-Fi recovery preview | The viewer adds a persistent warning to unverified images. | Blocks Raw until a genuine IDR decodes successfully. |
| USB fallback picture and warning | A software display path shows the complete shared USB picture while the primary path recovers. | Raw entry is blocked during fallback. |
| Image adjustments | The live preview or saved settings apply when enabled. **F** retains them. | Always bypasses both corrections, zoom, all four crops and the color LUT. |
| USB recovery message | The viewer draws `Native/Hybrid mode recovered.` on the restored primary picture. | Keeps the message for the remainder of the same one-second interval. |

[Chapter 4A](#tcpv-wifi) follows the wireless video to the receiver. [Chapter 8A](#tcpv-hybrid) explains how a second USB picture supplies symbols. [Chapter 8B](#tcpv-fallback) covers the distinct case where Diagnostics temporarily displays that whole second picture.

### What happens when the window opens

The argument `o` holds the options from `main.py`. The viewer creates a `Log` for the live statistics and a `Receiver` for the stream. It loads the native API and hands the receiver a reference to `api.decoder`. The receiver can now create a decoder when it gets input. Merely opening the window leaves file logging and recording off.

Pygame handles windows, fonts, the mouse and keyboard. It uses a lower-level library called SDL. The app initializes display and font support, shows the pointer and prepares the recording controls. It also restores FFmpeg's default logging callback and limits FFmpeg messages to fatal errors. The **L** key independently controls the viewer's own logs.

The initial window uses the first reported desktop's dimensions. The width is the desktop width minus 96 pixels, limited to 700-1340 pixels. The height is the desktop height minus 105 pixels, limited to 460-820 pixels. On a 1920 x 1080 desktop this gives 1340 x 820. You can resize the window down to 480 x 300.

The `Display` object connects the native renderer to this window. The call `r.start()` launches the receiver workers. The first screen can appear before the connection succeeds. The program also creates a `WifiWarning` object if `r.wifi` is true. Initially it has no link and no running countdown. On the USB profile the program instead creates `UsbFallback(r, now())` to track availability of the native picture. Custom TCP has neither object.

### How a key press becomes an action

The app imports Pygame under the short name `pg`. A window event is a small object describing something that happened. The Diagnostics loop first asks SDL to collect Windows events, then takes them from Pygame's queue with `pg.event.get(pump=False)`. The window must have keyboard focus to receive the shortcuts.

**Dragging a window border.** Windows can keep the GUI thread inside the event pump until the mouse button is released. `gpu_native.diagnostics_events` calls `SDL_PumpEvents` on that same thread. The cached `window_api()` opens the bundled `SDL2.dll` through `ctypes.CDLL`. The call releases the Python interpreter lock, allowing the receive and decode workers to run during the drag. The GUI thread can still pause drawing. Reading the queued events with `pump=False` avoids a second pump. Raw keeps the usual `pg.event.get()` call.

The loop returns immediately on `pg.QUIT` or a close event for the video window. A Properties window, when open, handles its own events. Outside Properties, a shortcut needs a `pg.KEYDOWN` event. Both viewing loops ignore repeats and shortcuts carrying Ctrl, Alt or the operating system key. Key release cannot toggle a control a second time.

`preferences.ACTIONS` maps stable action names to labels and factory bindings. The viewer translates the saved key names through `KEY_CODES` for dispatch. It also calls `bindings_for` to generate the shortcut legend. If you change a binding, the displayed key and the active command both change on Save.

| Default in Diagnostics | Effect | Code to follow |
|---|---|---|
| **P** | Open Properties, including while waiting for video. | `Properties(win, o, hud)` |
| **Space** | Enter Raw if the current primary picture passes the entry checks. Active USB fallback keeps the viewer in Diagnostics. | `fallback.active`, `raw_blocker`, `switch_view` |
| **L** | Start or end a timing capture. | `log.toggle(r)` |
| **V** | Request or stop recording the compressed primary video. Wi-Fi recordings include the goggles' encoded graphics. USB recordings use native HEVC even during fallback. | `r.recorder.toggle()` |
| **F** | Toggle desktop fullscreen while keeping Diagnostics active. Refresh the Windows window handle. | `full`, `hwnd_for(win)` |
| **I** | Toggle live details. The counters continue to update. The Wi-Fi warning and USB recovery message have independent timers. | `hud` |
| **K** | Stop any USB fallback, then request disconnection on the primary and any hybrid receiver. | `fallback.restart`, `r.cut`, `r.aux.cut` |
| **R** | Preserve a progressing Wi-Fi feed or request a fresh connection. Reset any USB fallback. A pending cut blocks this action. | `fallback.restart`, `r.reset`, `r.aux.reset` |
| **Q** or **Esc** | Leave the outer loop and run shutdown. Esc remains fixed when Quit is rebound. | `command == "quit"`, `pg.K_ESCAPE` |

In Raw, `keys` handles only the assigned Raw and Properties keys and window-close events. Press **Space** to return to Diagnostics or **P** to return and edit settings. The other single-key commands, including **Q** and **Esc**, have no effect inside the Raw loop. Windows can still request closure, for example through **Alt+F4**.

### What a Properties edit changes

`properties_dialog.Properties` makes a draft from the current options and live statistics switch. It copies the hotkey and profile dictionaries. The viewer keeps presenting pictures behind the dialog. Clicking the main window during an edit redirects focus to the dialog.

The viewer shares its palette through `theme.py`. The Properties and Image settings pages use charcoal backgrounds, warm gray fields, cream labels and sand-colored hints. Gold marks the selected source, active switches and focus outlines. Red flags input errors. These colors apply only to the viewer controls and messages. Camera color adjustments use the separate [color LUT](#tcpv-color-lut).

The three source buttons come from `preferences.MODES`. A **profile** remembers an address, port and receive buffer for one source. Selecting a button only changes the draft. In `activate`, the dialog validates the fields for the source you are leaving. It keeps valid edits in `self.profiles` and discards invalid ones with an inline explanation. It then loads the next profile's fields. Save and Cancel still apply to the whole draft. The **Image settings** page also previews changes live. Closing Properties with **X** returns just the changed `Framing` value, which the controller saves without applying draft network or shortcut changes.

| Source button | Address and primary port by default | Controls and picture |
|---|---|---|
| Visor Native USB | `192.168.60.2:9100` over TCP | The OSD switch adds a hybrid input on UDP 9003. The primary remains HEVC. Automatic USB fallback can also request UDP with OSD off. |
| DJI Standard Wi-Fi | `192.168.2.1:9003` over UDP | The port field reads **UDP port**. The full H.264 picture already includes any shared goggles graphics. |
| Custom TCP | `192.168.60.2:9100` over TCP | The user supplies an HEVC server. The custom profile has its own saved values. |

Only the USB profile draws an OSD switch. `controls()` also drops that switch from keyboard traversal and mouse hit testing on the other two profiles. The dialog remembers the draft USB selection across these changes. When the draft is applied, `opts.usb_osd` holds that remembered choice and `opts.osd` tells the receiver whether to use it on the active source. [Chapter 3](#tcpv-3) covers saved settings and migration.

Try tracing a key swap. With the defaults loaded, select **Properties** in the shortcut grid and press **V**. `assign` finds that Recording already uses V, assigns the former Properties key P to Recording, then sets Properties to V. **Cancel** discards both edits. **Esc** first cancels an active key assignment, then cancels the draft. **Restore defaults** changes the draft and still needs **Save**.

The address field accepts a pasted IPv4 and port pair such as `192.168.60.2:9100`. `Properties.activate("save")` constructs a `Preferences` value. Its `save` method validates the address, port, buffer, switches and unique key names, writes JSON to a temporary file beside `settings/preferences.json` and calls `os.replace`. A validation or write error leaves the dialog open with an inline message. A successful save returns preferences to the main loop, which destroys the dialog and calls `reconfigure`.

### Follow an OSD-only change

Imagine an active native recording on Visor Native USB. Turn **OSD** on and save without editing the host, port or receive buffer. To see which branch ran, check whether `reconfigure` returns the same receiver object.

First look just above the call to `reconfigure`. When the USB OSD choice changes, the caller runs `fallback.restart(log, now())` and clears `last_stamp`. This stops a temporary UDP reader before the hybrid receiver might need the same local port, 12346. A change of source, primary endpoint or receive buffer also resets the USB fallback state.

1. `prefs.apply_to(opts)` updates a shallow copy of the running options. `endpoint` returns the active primary host and port. The source name, address, port and buffer all stay the same in this example.
2. `r.toggle_overlay(opts)` starts the auxiliary USB receiver when enabling OSD. If the primary was manually disconnected or a cut was requested, the new auxiliary also gets a cut request. Disabling OSD detaches and closes the auxiliary.
3. `display.reset_overlay()` releases the previous overlay pipeline and clears its error state. The next native draw can initialize a fresh pipeline. The primary decoder, its reference pictures, TCP socket, active log and native recording survive the edit.
4. `reconfigure` returns `r`. The caller checks `updated is not r`, which is false here. It rebuilds the keyboard lookup and legend and reports that settings were saved. A new successful primary submission supplies a fresh stamp for Raw entry.

### Why switching to the same address can reconnect

The two TCP profiles have identical defaults. With USB selected, choose **Custom TCP** and press **Save**. Both endpoints can still be `192.168.60.2:9100`. Read the condition in `reconfigure`.

```python
changed = old.source != opts.source or endpoint(old) != endpoint(opts)
if not changed and old.buffer_kib == opts.buffer_kib:
    ...
```

The first comparison is true. The profile determines the decoder and Raw policies as well as the endpoint. Changing profile therefore replaces the receiver. Editing the current address or port also replaces it. A buffer-only change takes the replacement branch even though `changed` is false. Only a source or endpoint change clears `opts.settings_from`, the optional startup clip.

The program remembers whether recording was active, closes the old receiver, updates the log and blanks and closes an existing display handle. It gives the new receiver the decoder factory, a new recorder and the previous cumulative session, packet index, error, byte and picture counters. An active recording continues in a **new clip**. The same log remains open. `log.resume(new)` resets its short-term rate calculations and the replacement starts its workers.

The caller recognizes the new object with `updated is not r`. It discards the previous picture stamp, returns to the waiting state and sets up a new tracker for the selected source. Wi-Fi gets `WifiWarning` and uses the window's `WifiHold`. USB gets `UsbFallback`. Custom TCP uses none of these. A change confined to shortcuts, details or an inactive profile preserves the current receiver and countdown.

### Following one pass through Diagnostics

After processing events, the main loop checks for worker failures and calls `log.update(r)`. Some information, including the reported input rate, is calculated in memory even when logging is off. If the stream's session number changes, the viewer clears its recent timing history and the previous picture stamp.

`last_stamp` identifies the last primary picture whose GPU submission succeeded. On USB and Custom TCP, Diagnostics sets `live` while that stamp exists, less than 350 ms have elapsed since its **decode completion**, and `await_key`, `released` and `cut` are clear. On Wi-Fi, `live` means the window can still show a previously accepted surface, even during an automatic rejoin. The controller clears `last_stamp` when a picture goes stale to prevent entry to Raw. The picture can be paused during that time. See [how Wi-Fi gaps are displayed](#tcpv-wifi-pause).

**Return from a resize.** A long drag can leave the last displayed stamp older than 350 ms even while the decoder has fresh video. A `WINDOWRESIZED` or `WINDOWSIZECHANGED` event for the video window sets `resized`. On USB and Custom TCP, before closing a previously active display, the loop checks `Receiver.fresh_pending(t)` for a current-session Diagnostics picture under 350 ms old by the applicable clock. Wi-Fi uses the earliest contributing read. Other sources use decode completion. A pending cut, release, reset, keyframe wait or overlay error prevents this shortcut.

When these checks pass, `resume_resize` gives the primary picture one submission attempt before the idle screen or USB fallback. The loop clears `last_stamp` so a failed attempt cannot defer fallback again. Only a successful preferred presentation renews the USB deadline. Wi-Fi keeps its last accepted surface during a resize and gives a pending fresh frame one opportunity before drawing a pause warning. The 350 ms primary check is independent of the 120 ms limit on the auxiliary picture.

**Check the USB alternative.** Once the USB fallback deadline arrives, the loop normally calls `fallback.poll` before deciding whether to draw the idle screen. A true result sets `shared` for this iteration and clears `last_stamp`. The software picture has no primary GPU stamp. The loop still checks `r.fetch()` for a usable native picture on the same pass.

**While waiting**, the viewer uses `idle_screen` when `live`, `shared` and `resume_resize` are all false. When leaving video, it attempts to blank the previous image and releases the native display resources before drawing the waiting screen. The Python `Display` object remains available to prepare a later picture. SDL draws directly on a software surface, a rectangle of pixels in memory. The setting `SDL_FRAMEBUFFER_ACCELERATION=0` in `main.py` keeps this path separate from the native Direct3D renderer.

The two shortcut rows stay at the top of the waiting screen. The gold dragon sits above the product name and a message from the receiver, a reconnect prompt or another notice. While waiting, both the screen and the window title omit the **Diagnostics** label. The live viewer still uses Diagnostics for its ordinary display mode.

`_dragon_source()` loads the transparent 1254 × 1254 image in `native/dragon.png`. If loading fails, it tries `native/viewer.png`. If neither loads, the viewer still shows the text and shortcuts. `_scaled_dragon(height)` preserves the aspect ratio. The visible dragon spans about 61.8% of the window's client height, with its size capped at the available width minus 40 pixels. A 1,000-pixel-high window with sufficient width shows a dragon about 618 pixels tall. The loader trims transparent margins at an alpha threshold of 128 and premultiplies the color channels before scaling. `idle_screen` uses `pg.BLEND_PREMULTIPLIED` when drawing the result. The two single-entry caches keep the trimmed source and the most recent scaled size. Changing the status message alone reuses both.

The waiting screen redraws when its size, message or switch states change, on key handling, or after about 500 ms. Drawing the first video picture replaces the waiting screen. Live presentation, Raw, hybrid OSD extraction and recording do not draw the dragon. The transition out of video uses a separate 100 ms guard against switching too quickly after a blank check or manual return from Raw.

**Check the primary picture**, `r.fetch()` takes the latest pair of a timing stamp and a video surface. An empty result makes the Diagnostics loop sleep for 1 ms before trying again. This sleep applies only to the empty case.

1. For Wi-Fi, capture `r.radio` for this picture. Reject a pair from a different session, a pending cut, a released connection or a wait for a new keyframe. For USB, also respect `fallback.retry_at`. While a fallback picture is showing, a native candidate must come from a connected receiver and have been decoded less than 350 ms ago. A new Wi-Fi picture requires a connected receiver and an age below 350 ms. Measure from `tag.first` for all Wi-Fi pictures. An overdue picture still contributes to decoder history. Skipping its presentation avoids restarting its age when decoding finishes.
2. Build the ordinary strip if its contents changed. For Wi-Fi, `warning.strip(radio, draw, strip, tag.provisional)` selects the persistent preview warning, the temporary latency warning or that strip. On USB, the loop selects `recovery_badge()` when `fallback.recovering(draw)` is true and `display.overlay_error` is clear. Outside fallback and its recovery interval, the loop can offer `usb_preview_badge(warn)` to `Display.prepare` for a fresh native picture. A flagged or unsynchronized native picture requires the combined warning. It draws the primary image, any [eligible hybrid symbols](#tcpv-usb-preview) and the selected warning or strip in that order.
3. If `prepare` reports an overlay error while the shared picture is showing or the recovery message is selected, the loop skips presentation. With a shared picture showing, it also closes the display handle and defers that retry. Before submitting any new Wi-Fi picture, recheck its age, session and connection. Call `display.present()` only if the checks still pass. A declined draw or presentation counts as a skip.
4. On success, `post` records the return time of `display.present()`. For USB, the controller reports an overlay error to `fallback.hybrid_failed` or calls `fallback.native_ok` to restore the normal path and renew its grace period. For ordinary Wi-Fi pictures only, the loop calls `warning.presented`. Update `last_stamp` and give the timing points to `log.frame`. Windows has accepted the submission. Actual panel light follows later.
5. For an accepted Wi-Fi picture, `hold.remember` takes over the texture and the loop sets `surface = None`. The `finally` block closes any remaining surface, including a skipped picture.

<a id="tcpv-wifi-pause"></a>

### How Wi-Fi gaps are displayed

Wi-Fi Diagnostics keeps the last successfully presented GPU surface visible through a stall, a decoder restart or an automatic reconnect. The warning stays visible for as long as the picture is paused. The receiver continues decoding. A new picture takes over as soon as it passes the existing freshness checks and presentation succeeds. No playback queue or extra delay is needed.

| Condition | What Diagnostics shows |
|---|---|
| Before the pause warning is due | The picture and its original strip. No additional draw is needed. |
| Pause deadline reached, link lost, session changed or decoder waiting for a keyframe | Hold the image with a persistent **Wi-Fi paused** warning. The camera image and OSD values can be arbitrarily old. |
| Manual disconnect, leaving Wi-Fi, replacing the receiver in Properties, entering Raw or exiting | Release the retained picture. Press **K** to clear it explicitly. |

The 350 ms limit for a **new** Wi-Fi picture starts at the earliest contributing read (`tag.first`). The receiver keeps decoding overdue pictures for their references. Check `flip_start_ms - first_ms` for a submitted picture. A call to present can return after the threshold. A previously displayed picture can remain paused indefinitely. It never enters the new decoder or recording as a replacement frame.

On a connected stream, `pause_due` adds the label 350 ms after decode completion (`tag.done`) for an ordinary picture or 350 ms after `tag.first` for a preview. For example, if a synchronized picture takes 200 ms from the first read to decode, the warning is due at 550 ms. A lost connection, decoder reset or change of session can require the warning earlier. Neither timestamp measures exposure time.

`show_pause` first gives a fresh pending picture one chance to replace the old one. Otherwise it calls `Display.prepare` on the retained texture with the image settings and pause warning, then presents it. Once marked, a steady pause needs no new draws. A resize or interrupted display handover can require another draw. If the GPU is busy or the window minimized, the first retry delay is 8 ms and subsequent delays double up to 250 ms. The retry timer never blocks a fresh picture. A hard GPU error during the pause draw releases the picture and logs the error.

`WifiHold.can_keep` checks whether the same viewer can retain the image. `current` checks its original link, session, connection and decoder. When the session changes the old image is display-only and visibly stale. `ft_prepare` in `native/bridge.cpp` can replace the display device when given a frame from the new decoder. The controller retains the original frame until a new presentation succeeds. If the switch fails or the candidate expires during preparation, `redraw` schedules restoration of the marked image. This does not alter USB, Custom TCP, the 120 ms Raw check or network recovery.

### Drawing and interpreting the shortcut strip

In `diagnostic_strip.py`, `badge` returns the pixels, width and height as one tuple. Each pixel uses four bytes in blue, green, red and alpha order, abbreviated **BGRA**. A full 640 x 52 strip occupies 133,120 bytes. The same format works on the software waiting screen and in the native renderer.

- `_keys` lays out five columns. The first four each contain two commands. Quit and Esc share the last column. Shortcut keys and the active logging label appear in gold. The recording label turns red when recording is active. A recording request can be active before a file contains any video.
- The code tries font sizes from 14 down to 10. It reserves room for wider switch labels so that keys stay in place. `_ink` trims empty space around each piece of text.
- The shortcuts take 36 pixels of height. A nonempty status adds 16 pixels. The status line uses pale sand for ordinary details and yellow gold for warnings. The layout uses at least 560 pixels of width internally and scales down for a narrower window. The returned pixels fit the native 640 x 52 limit.
- `@lru_cache(maxsize=12)` saves recent keyboard layouts by width, logging, recording and bindings. The `last_label` check in `run_gpu` also reuses the finished strip while its content and size stay the same.

On primary video, the mode at the start of the details row reads `NATIVE`, `OSD`, `WI-FI` or `TCP`. The label `OSD` means the USB auxiliary receiver exists. A separate check determines whether it has a usable frame. The displayed `fps` estimates the input rate from the change in `r.idx`. The `ms in app` figure is a rolling median from the first local input timestamp for a picture through display submission.

On Wi-Fi the row also shows `radio.units.lost` as gaps and `radio.units.recovered` as recovered. A gap counts a reassembly discontinuity, which may cover multiple missing packets. Recovery counts accepted retransmitted fragments. Subtracting one number from the other would mix different units. **I** hides the statistics. Warnings can still appear.

| Strip text | What the test establishes |
|---|---|
| `CHECK IMAGE` | The displayed primary picture has a decoder damage flag. Wi-Fi discards these pictures before they reach this strip. |
| `VERIFY PICTURE` with the reconnect key | The picture lacks a confirmed clean chain of references. |
| `Wi-Fi recovery preview / Unverified` | A local neutral reference helped the decoder start. The current picture can contain incorrect pixels. Keep the goggles as the flight display. |
| `Wi-Fi paused` | The last picture and any OSD values are stale. See the [pause timing and logs](#tcpv-wifi-pause). |
| `Native only / Waiting for clean OSD` | No fresh, clean shared image was available at this check. Native video continues while the [auxiliary feed recovers](#tcpv-hybrid). |
| `USB OSD / Unverified` | The native camera picture carries [provisional USB graphics](#tcpv-usb-preview). Check the gauges in the goggles. The two decoders can agree on a wrong digit. |
| `Check image / USB OSD unverified` | The native picture has a damage flag or lacks a confirmed reference chain. The USB graphics are also provisional. Check both in the goggles. |
| `OSD feed live` | A fresh auxiliary image was available at the status check. Individual symbols still depend on the extraction step. |
| `OSD unavailable / Native only` | The overlay renderer failed. The viewer can retry on fresh input while continuing to show native video. A persistent error can lead to [USB fallback](#tcpv-fallback). |

Within the ordinary strip a recording error takes priority over other text. A temporary notice can replace a label when the primary picture has no damage flag. The five-second Wi-Fi warning and one-second USB recovery notice each temporarily replace the regular strip. Wi-Fi preview has its own persistent warning. A provisional USB overlay always replaces the regular strip with the appropriate two-line warning. The title bar identifies the source and can carry recording and logging state, auxiliary receiver status or an overlay error.

The title bar normally updates at most about four times per second. A change in `live or shared` updates `caption_live` immediately and adds or removes the Diagnostics label. Keyboard handling can also force an earlier update. A Raw refusal or automatic return sets a five-second notice. A log notification can replace it with a three-second notice. The title can thus explain a refusal even while the strip is showing a picture warning.

### Recognizing USB fallback

If the USB viewer stops presenting usable native video or the hybrid renderer fails, it can temporarily show the full shared H.264 picture. A two-second grace period gives the ordinary path time to recover first. With OSD enabled the viewer can use the existing auxiliary feed. With OSD disabled it can start a temporary one. The USB profile stays selected throughout. A healthy native stream with a missing auxiliary image can keep showing native video alone.

Look for **USB UDP fallback** and **HIGH LATENCY** in the title. The first successful software display on a new fallback connection starts a five-second warning. These are the two lines drawn by `udp_picture.py`.

```text
Fell back to high-latency UDP stream because the native stream was unavailable.
Do not use this high-latency stream for fpv flying.
```

After the banner, the strip identifies the high-latency USB fallback and says `Native recording only`. The goggles' graphics can now be visible even with the USB OSD switch off, because they are part of the shared picture. **V** still requests a recording of the native stream. A moving fallback image alone gives no assurance that a native clip is receiving data. **Space** reports `Raw unavailable during USB fallback`. **F** is available for fullscreen Diagnostics.

The USB controller tracks the feed object and its session. A brief pause and resumption on the same connection preserve the warning deadline.

#### How the viewer confirms recovery

After at least one shared picture has appeared, the first accepted return to native or hybrid video carries **Native/Hybrid mode recovered.** The text is identical for both OSD settings. Opening a shared reader without displaying a picture leaves the message off. The message confirms that the viewer has returned to the primary USB picture. Individual OSD symbols still depend on a fresh auxiliary image and the extraction step.

`diagnostic_strip.recovery_badge()` caches a 397 x 52 strip with cream text and a gold stripe on a dark bronze background. The viewer prepares it before presentation. A failed first submission leaves the timer unarmed. On success, `fallback.native_ok(log, post)` sets `recovered_until` once to `post + RECOVERY`, where `RECOVERY` is 1,000 milliseconds. Later successful frames leave the deadline fixed. The first draw at or beyond the deadline restores the ordinary strip in Diagnostics or removes the message in Raw. The message stays out of recordings.

[Chapter 8B](#tcpv-fallback) traces the selection and retry rules. The next section covers the separate timer used when you intentionally select DJI Standard Wi-Fi.

<a id="tcpv-warning"></a>

### Five seconds from the first Wi-Fi picture

Why start the clock when Windows accepts the first picture? The viewer might spend several seconds waiting for a Wi-Fi reply, then for H.264 headers, then for a frame the display can accept. A timer started when the user selected the profile could expire before any video appeared.

A normal first Wi-Fi picture carries these two lines in the upper left.

```text
Wifi streaming has high latency.
Do not use for FPV flying.
```

`diagnostic_strip.wifi_badge` uses cream for the first line and yellow gold for the second line and side stripe. Both lines sit on a dark rust background. It uses the bundled font at size 23 through `bundled_font`, with bold enabled. The width is the longer trimmed line plus 36 pixels. This build produces a 414 x 52 image, small enough for the minimum window and the native status texture. The two lines bypass the ordinary single-line shortening logic. `@lru_cache(maxsize=4)` lets the loops reuse ordinary, provisional and paused variants.

The warning temporarily occupies the whole strip area. Shortcut keys still work. Hiding details, saving settings that leave the connection intact, a logging notice and a recording error all leave the warning in place. They can still affect the regular strip or title. Once the interval ends, the ordinary strip is available from its own cache. The warning touches the display buffer only. It never enters a recording or opens a window.

#### The recovery preview warning takes precedence

A new unverified Wi-Fi picture must carry the two lines below, even when the normal timer expires, details are hidden or another notice is waiting. Raw is blocked. The locally generated reference and the warning stay out of recordings. The preview uses size 21 with the same colors and stripe. A preview submission never starts the ordinary five-second timer. When the first regular picture on that link is accepted, the viewer starts the full five seconds.

```text
Wi-Fi recovery preview / Unverified
Do not use for FPV flying.
```

For an ordinary paused picture the first line reads `Wi-Fi paused / Stale picture`. For a paused preview it reads `Wi-Fi paused / Stale / Unverified`. Both keep `Do not use for FPV flying.` on the second line. This warning takes priority over the ordinary strip and remains visible even with details hidden. The Wi-Fi window title also identifies a paused picture and can show reconnect status.

The countdown example below assumes regular pictures throughout.

#### Identify the connection and choose the frame

`WifiWarning` keeps two values. `link` is the Wi-Fi session object associated with the last accepted warning interval. `until` is its deadline on the local `perf_counter_ns` clock. Its initial state is `link = None` and `until = 0`. A millisecond is `MS = 1_000_000` nanoseconds.

1. `wifi_liveview.run_link` creates a new `Session` for each connection attempt and stores it as `r.radio`. A successful handshake can set `r.connected` while the timer is still idle. The software waiting screen never calls the timer.
2. The display loop captures the current radio object before checking the picture's session. If a reconnect occurs during presentation, the old picture can only start a timer for the captured object. The next connection retains its full interval.
3. `strip(link, tick, fallback=None, provisional=False, paused=False)` makes a selection without changing the timer. A provisional picture always selects an unverified warning. `paused=True` selects the corresponding pause heading. For a regular picture a nonempty link qualifies if it is a different object from the stored one or if `tick < self.until`. The operator `is not` compares object identity. A missing link returns the fallback. Diagnostics supplies its usual strip as the fallback. Raw omits the argument so its fallback is `None`.
4. The warning has to be drawn **before** the result of presentation is known. If preparation fails or `present()` returns zero, the code skips the call that arms the timer. The next frame on a new link still qualifies.
5. On an accepted non-provisional Diagnostics picture, `warning.presented(radio, post)` uses the time just after `present()` returned. Only a new, nonempty link changes the state. The deadline becomes `post + 5000 * MS`. Calling this on every success for the same link leaves the deadline fixed.

#### Follow a connection through Raw and a reconnect

Suppose the following events occur on a local clock in milliseconds. The example omits intervening fresh frames. Video is flowing continuously during the switch to Raw.

| Time in ms | Event | Result |
|---:|---|---|
| 0 | The viewer requests Wi-Fi video. | The waiting screen can show progress. No interval has started. |
| 2,000 | The first draw for link A includes the warning, but Windows declines the submission. | The timer stays unarmed. |
| 8,000 | The viewer prepares a later picture on A. | It still selects the warning. |
| 8,020 | That picture's submission succeeds. | Store A and set the deadline to 13,020 ms. |
| 9,500 | The user enters Raw. | The same warning remains for another 3,520 ms. The shortcut legend is absent. |
| 10,000 | Another picture succeeds. | The deadline remains 13,020 ms. |
| 13,019 | A Raw draw checks the timer. | The warning still qualifies. |
| 13,020 | A draw checks exactly at the deadline. | Raw passes a null strip. Diagnostics would pass the regular strip. |
| 15,000 | The decoder recovers from a queue backlog while A stays connected. | The frame session number can change. The warning stays expired. |
| 23,000 | After a disconnect and reconnect the first picture on link B reaches the draw step. | It carries a new warning. |
| 23,010 | That submission succeeds. | The new deadline is 28,010 ms. |

`switch_view` passes the tracker to `play_raw`. The Raw loop checks the same interval and calls `presented` only if a different link has actually succeeded. Returning to Diagnostics keeps the original deadline. An interruption can itself end Raw. On automatic reconnect, or after **K** and **R**, a different `r.radio` object makes the next interval possible. Rebuilding the receiver for a saved Wi-Fi endpoint or buffer change creates a fresh tracker. Selecting USB or Custom TCP clears it.

Two identifiers matter here. `r.session` guards the decoder and its pictures. An overloaded queue can call `Receiver.begin()` and advance this number on the same connection. `r.radio` identifies the actual Wi-Fi link. Using the decoder number for the countdown would repeat the warning during recovery on the same link.

The test runs at draw time. If a draw begins just before expiry, its warning can still be present when Windows accepts the frame just afterward. The next accepted frame prepared at or beyond the deadline carries the fallback. A stall or a minimized window can reduce how long the user sees the message. No background timer repaints the display at an exact monitor refresh.

#### Check the countdown without opening the viewer

Open PowerShell in the release folder beside `TCP Video Streamer.exe` and paste the whole block. The two plain objects represent distinct connections. A third stands in for the ordinary shortcut strip. Integer timestamps replace real waiting. Pygame initializes only its font subsystem.

```powershell
@'
import os
os.environ["PYGAME_HIDE_SUPPORT_PROMPT"] = "1"
import pygame as pg
from gpu_view import MS, WifiWarning

pg.font.init()
try:
    state = WifiWarning()
    a, b = object(), object()
    keys = object()
    assert state.strip(None, 0, keys) is keys

    # The preview warning outlasts the ordinary countdown.
    preview = state.strip(a, 1, keys, provisional=True)
    assert preview[1] <= 480 and preview[2] == 52
    assert state.strip(a, 7000 * MS, keys, provisional=True) is preview
    assert state.link is None and state.until == 0

    # A failed first presentation. No call to presented().
    banner = state.strip(a, 2000 * MS, keys)
    buf, width, height = banner
    assert 0 < width <= 480 and height == 52
    assert preview != banner
    assert len(buf) == width * height * 4
    assert state.link is None and state.until == 0

    # The first success comes more than five seconds later.
    assert state.strip(a, 8000 * MS, keys) is banner
    state.presented(a, 8020 * MS)
    assert state.until == 13020 * MS

    # Raw passes no fallback. An intervening success keeps the deadline.
    assert state.strip(a, 9500 * MS) is banner
    state.presented(a, 10000 * MS)
    assert state.strip(a, 13020 * MS - 1) is banner
    assert state.strip(a, 13020 * MS) is None
    assert state.strip(a, 13020 * MS, keys) is keys

    # Pause headings preserve the deadline and stay distinct.
    pause = state.strip(a, 12000 * MS, paused=True)
    paused_preview = state.strip(a, 14000 * MS, provisional=True, paused=True)
    assert pause != banner and paused_preview != preview and pause != paused_preview
    assert state.strip(a, 14000 * MS, paused=True) is None
    assert state.until == 13020 * MS

    # A new Wi-Fi link has its own interval.
    assert state.strip(b, 23000 * MS, keys) is banner
    state.presented(b, 23010 * MS)
    assert state.until == 28010 * MS
    assert state.strip(b, 28010 * MS, keys) is keys
    assert not pg.display.get_init()
    print("PASS", width, height, "deadline in ms", state.until // MS)
finally:
    pg.font.quit()
'@ | & ".\_app\runtime\python.exe" -I -B -u -
```

The expected output with the bundled runtime is `PASS 414 52 deadline in ms 28010`. The last check before the cutoff uses exactly one nanosecond of margin. Replacing `<` with `<=` in `strip` would fail the next assertion. Moving the deadline on every call to `presented` would also fail the test. This exercise checks the timer, cache and in-memory image dimensions. It leaves network reception, DXGI and physical panel timing outside its scope.

### Tracing a switch to Raw and back

Follow this sequence in the source. If you also try it on hardware, keep the aircraft disarmed on the bench.

1. Wait for moving video. Press **L** if you want to capture the mode changes. Press **Space**.
2. The outer loop first refuses entry during active USB fallback. Otherwise `raw_blocker(r, last_stamp)` checks for a pending cut, release or reset, a missing live connection, an explicit wait for a keyframe, a missing or wrong-session stamp, damage disallowed by the source, a provisional Wi-Fi picture, and a picture older than 120 ms measured from `tag.first`. A refusal leaves recording and logging in their existing states.
3. On success, `switch_view` sends a mode event to the logger. `r.switch_raw(tag.session)` stops recording, clears the latest decoded-picture slot and selects the active session for Raw. The decoder keeps its reference pictures. New pictures can depend on ones received before the key press.
4. The pointer disappears. If Diagnostics was windowed, the viewer enters desktop fullscreen and refreshes `display.hwnd`. If Diagnostics was already fullscreen it stays there.
5. `play_raw` calls `display.prepare(surface, strip, r)`. Normally `strip` is `None`. It can carry the Wi-Fi warning or, on USB, a recovery message. `switch_view` passes `recovered_until` to `play_raw` so a quick switch to Raw uses the remaining time. Passing the receiver allows USB hybrid symbol extraction to continue. Raw never calls `fallback.poll` or draws a full shared USB picture. The Raw loop produces no diagnostic frame rows.
6. Press **Space** again. `keys` returns `"diagnostics"`. The `finally` block in `switch_view` clears Raw mode, shows the pointer, restores the previous windowed state if needed and resets rate calculations through `log.resume(r)`. An active log stays open. Recording stays off. **P** uses the same restoration path before opening Properties.

**Freshness and integrity are separate.** The viewer can receive a picture recently and still lack all the reference pictures used to encode it. In `receiver.py`, `self.allow_flagged = opts.source == "usb"`. Two checks enforce this choice. `raw_blocker` inspects the most recently submitted diagnostic stamp on entry and `raw_picture` inspects each new output while Raw runs.

| Source | Decoder flags a primary image in Diagnostics | Decoder flags a new primary image in Raw |
|---|---|---|
| Native USB picture, with either OSD setting | An accepted flagged image can show `CHECK IMAGE` or the [combined USB warning](#tcpv-usb-preview). | A fresh flagged image may be shown. The diagnostic warning and any provisional USB overlay are absent. |
| Custom TCP | An accepted flagged image can show `CHECK IMAGE`. Raw entry from that image is blocked. | The receiver discards the flagged image and sets `raw_issue`. |
| Wi-Fi | The decode worker discards the image and increments `errors` before publishing a stamp. | The receiver discards the flagged image and sets `raw_issue`. |

When a TCP decoder is starting with cached settings, it also rejects damaged output and waits for a clean key picture before relying on dependent pictures. An explicit `await_key` blocks Raw on every source. The `tag.clean` flag tracks reference history and can be false even when `tag.corrupt` is false. `raw_blocker` also blocks a Wi-Fi recovery preview with `provisional=True`. A rejected compressed packet can set `raw_issue` on any source. The USB auxiliary decoder separately rejects flagged shared frames before either extraction or fallback display. Keep the goggles as the primary flight view.

### The two Raw picture deadlines

Raw waits on `r.raw_available` for up to 5 ms at a time. A signal can wake it sooner. Each timeout gives the program another opportunity to check the keyboard and deadlines. The decoder supplies an arrival timestamp as a negative token in `surface.pts`. Negating it recovers `first_vcl_ns`. For HEVC this marks the first coded slice. For Wi-Fi it comes from the locally timed input that contributed the start of the parsed H.264 picture.

| Deadline | Action |
|---|---|
| Freshness, 120 ms from the input timestamp | Discard a picture that is already too old. Attempt to clear the previous picture when its lifetime expires or the receiver reports a Raw issue. If blanking fails, subsequent iterations can retry. |
| Recovery, initially 800 ms from entering the loop | After each accepted Raw picture, move this deadline to 800 ms after that picture's input timestamp. If it expires, return to Diagnostics with a reason. |

For example, suppose a picture's first slice arrives at 1000 ms on the local clock and submission succeeds at 1020 ms. Its expiry is 1120 ms and its recovery deadline is 1800 ms. The initial 20 ms have already used part of both budgets. The viewer keeps accepting newer pictures as soon as they are ready. These deadlines add no deliberate playback delay.

A session change, explicit wait for a keyframe or lost live connection can end Raw immediately. At a recovery timeout, a receiver issue takes precedence. Otherwise, a rejection within the preceding 120 ms can identify stale pictures or a display that declined a new picture. Without a recent rejection the message is `No new decoded picture`. These are observations about the final loop iterations. They cannot identify the failing component with certainty.

A USB `GPUError` during Raw preparation or presentation returns `USB display unavailable` to Diagnostics. A reported hybrid overlay error with a fresh auxiliary picture also ends Raw, with `Hybrid rendering unavailable`. The viewer can then consider full-picture fallback in Diagnostics. If the auxiliary feed simply has no usable image, the native picture can continue in Raw without symbols.

The loop checks deadlines in software. A stalled driver can prevent the check from running, and repeatedly received identical camera images can have fresh arrival times. A visually plausible image alone cannot prove the feed is current.

### Returning, closing and handling errors

An ordinary return resumes Diagnostics and clears the old stamp. On USB, `fallback.restart` also begins a fresh grace period. A return to Diagnostics or Properties passes `resume=True` to preserve the original recovery message deadline. An interruption clears it. Entering Raw again requires another accepted diagnostic primary picture. The optional `--seconds` limit is checked in the Diagnostics loop against elapsed time since `Log` was created. Time spent in Raw counts toward that limit. The check runs again when Raw returns control to Diagnostics.

If Wi-Fi is selected when that limit is reached, the program prints `DJI Wi-Fi frames presented` with `log.count`. A zero count returns an error with the current receiver status. The counter belongs to this log object and counts accepted diagnostic submissions. Raw pictures bypass it and changing sources preserves it. To measure just the Wi-Fi path with this option, keep that profile selected for the whole timed run and stay in Diagnostics.

Closing the window in Raw runs the same restoration block and then propagates `"exit"` to the outer loop. An unhandled exception in a primary worker sets `r.end`. The outer loop treats that as a fatal error. Recognized rendering or window exceptions that reach the outer handler leave `run_gpu` with an error message. Its outer `finally` block saves a changed image preview if Properties was still open. It then closes any temporary USB fallback feed, closes the receiver, releases the display, destroys any Properties window and the video window, shuts down Pygame and finalizes logging. `main.py` attempts to write fatal errors to `logs/last-error.txt`. Routine disconnection updates stay in the viewer. The **P** command is a deliberate user request to open Properties.

[Contents](#tcpv-contents)  ·  [Next — 8. From Python to the graphics card](#tcpv-8)

<a id="tcpv-8"></a>

## 8. From Python to the graphics card

Take a single decoded picture, 1440 pixels wide and 1080 pixels tall. If we represented it as four bytes per pixel in Python, one image would occupy 6,220,800 bytes. At 100 pictures per second, moving that much data once per picture would mean about 622 MB/s, before any further copies. That calculation describes a hypothetical full-size color buffer. The compressed HEVC or H.264 stream and the decoder's own video surfaces use different representations.

TCP Video Streamer keeps the **decoded primary picture** on the graphics device for all three profiles. Python receives a small object identifying the picture, its dimensions, the corresponding compressed input and any decoder damage flag. The GPU handles conversion and scaling. On USB with hybrid OSD, a CPU decoder prepares a second image for upload. The two paths meet after the GPU has drawn the native picture into the window's back buffer. If USB fallback takes over, the viewer instead draws the entire CPU-decoded shared image through SDL. The primary decoder can continue working in parallel.

Which decoder handles an H.264 image? First identify the image's role.

| Profile and role | Compressed video | Where it is decoded | What reaches the display |
|---|---|---|---|
| Visor Native USB, primary | HEVC over TCP | Hardware decoder in the C++ bridge | Full native video with or without the optional extracted overlay |
| Visor Native USB, hybrid | H.264 over USB networking | Normal software decoder in `auxiliary.py` plus an optional temporary comparison in `usb_recovery.py` | Selected symbol pixels drawn by the hybrid pipeline |
| Visor Native USB, fallback | H.264 over USB networking | Same software decoder path, using the existing feed or a temporary reader | The entire shared picture on the SDL window surface, in Diagnostics only |
| DJI Standard Wi-Fi, primary | H.264 over Wi-Fi | Hardware decoder in the same C++ bridge | The entire shared picture, including its encoded OSD |
| Custom TCP, primary | HEVC over TCP | Hardware decoder in the C++ bridge | Video supplied by the selected server |

For example, both DJI Liveview paths use the H.264 parser in `liveview.py` to find picture boundaries. The parser can assemble a compressed access unit without rendering a single pixel. The next step depends on whether that access unit goes to `Receiver` for primary display or to `Auxiliary` for symbol extraction or software display.

### Source files to read together

| File under `_app` | Job | Good first function to read |
|---|---|---|
| `gpu_native.py` | Gives Python access to the compiled code and manages its handles. | `Decoder._receive` |
| `native/bridge.cpp` | Calls FFmpeg, retains each decoded picture and connects the decoder's device to the renderer. | `ft_get` |
| `native/renderer.cpp` | Creates display resources, converts and scales each primary picture and requests presentation. | `ft_draw` |
| `overlay.py` | Adds the optional hybrid graphics and the diagnostic strip to the prepared back buffer. | `Pipeline.apply` |
| `framing.py` | Applies the active geometry and color effects before viewer overlays. | `Framer.apply` |

**Native code** means code compiled to instructions for this computer architecture. The two C++ files form one Windows dynamic-link library, `native/videogpu.dll`. The Python interpreter loads it into the viewer's own process. Its CPU instructions include calls to the video decoder and graphics driver, which arrange the hardware work. In the name *Visor Native Video Output*, the word *native* refers to the camera stream supplied by the goggles.

Editing a Python file affects the next run. Changing C++ requires rebuilding the DLL. For this release, `overlay.py` also checks that the binary matches the expected renderer layout. Read the rebuild notes in [chapter 13](#tcpv-13) before changing that pairing.

### How Python calls C++

A **pointer** holds a memory address. A **handle** is a value you can pass back to a library to identify something it manages. Here many handles are pointers. Python needs to know their size and how to pass them. The library understands the data behind them.

`gpu_native.py` imports Python's `ctypes` module as `C`. Read these declarations as a translation table.

| Python spelling | C or C++ meaning in this project | Example |
|---|---|---|
| `Ptr = C.c_void_p` | An opaque pointer, 8 bytes on the supported system | Decoder handle |
| `Int = C.c_int` | A signed 32-bit integer | Picture width, return code |
| `I64 = C.c_int64` | A signed 64-bit integer | Frame identifier or negative arrival timestamp |
| `C.POINTER(Ptr)` | A pointer to a variable that itself contains a pointer | Where to write a newly allocated decoder handle |
| `C.byref(x)` | Pass the address of an existing ctypes object | Let native code fill in `x` |

Look at the last three lines of `Decoder.__init__`.

```python
self.handle = Ptr()
self.is_hwaccel = True
api.call("new", C.byref(self.handle), int(avc))
```

The first line reserves a pointer-sized slot and initializes it to null. The final line gives `ft_new` the address of that slot and an integer codec selector. The caller in `Receiver._decode` supplies `avc=self.wifi`. Python converts `False` to zero for HEVC and `True` to one for H.264, also called AVC. Turning on USB OSD leaves the primary selector at zero. Its secondary image has its own decoder.

On success, the C++ statement `*decoder=ctx` stores the address of the new decoder context in the slot. Subsequent calls pass the stored handle directly. Mixing up these two levels of indirection can crash the process. A second hazard is omitting the codec argument. Every remaining argument, including the writable error buffer, would then be in the wrong position.

The local function `declare` in `API.__init__` sets each function's argument types and result type. For example, declaring `"send"` selects the exported name `ft_send`. The C++ macro `API` gives these functions C linkage and exports their names on Windows. Functions that return a status accept two extra arguments for a writable error buffer and its capacity. The cleanup calls return `void` and take no error buffer.

### How the correct libraries are selected

1. Importing `av` loads PyAV and its dependencies. `API.load()` checks for Windows and 8-byte pointers.
2. Python opens the viewer's DLL and looks for exactly one `avcodec-62-*.dll` and one `avutil-60-*.dll` in the bundled `_app/packages/av.libs` directory. `avcodec` provides decoding functions. `avutil` provides frame, buffer and hardware-device utilities. Your separate command-line FFmpeg installation plays no part in this lookup.
3. `API` retains both library objects and passes their module handles to `ft_bind`. It uses the imported libraries' public functions. The code does not have to guess where a private C pointer lives inside a Python object.
4. In `bridge.cpp`, `CODEC_FUNCTIONS` and `UTIL_FUNCTIONS` list the required names once. The preprocessor expands these lists to declare a table of function pointers and then to look up each address with `GetProcAddress`. A missing symbol stops setup.
5. `ft_bind` compares the loaded versions with the exact FFmpeg header versions used to compile the DLL. This build expects `avcodec 62.11.100` and `avutil 60.8.100` in the bundled PyAV 16.1.0 installation. The first successful bind installs the table and marks it ready.

The bridge accesses fields of C structures directly. The rules about how arguments, fields and return values are represented in memory form the **application binary interface**, or ABI. The version check guards the FFmpeg side of this agreement.

The hybrid renderer and image adjustment pass share an additional layout requirement. The first field of C++ `Display` points at the renderer. `overlay.Viewer` mirrors the beginning of the C++ `Viewer` structure. It depends on the order of 13 pointer slots followed by the window width and height. The Python names `tmp`, `w` and `h` correspond to `intermediate`, `winW` and `winH`. Changing that order could turn a texture pointer into a different interface pointer. The renderer checks the bundled DLL's SHA-256 digest against `overlay.BINARY` before using either shader set. This check also applies to precompiled image shaders. The two paths cache their own compiled programs. Verify the layouts on a rebuild before updating that value.

### What crosses the boundary for one picture

C++ defines `struct Picture`. Python mirrors it with `class Picture(C.Structure)`. The field order is part of their agreement.

| Byte offset on x64 | Field | Size | Meaning |
|---:|---|---:|---|
| 0 | `frame` | 8 | Pointer to an FFmpeg `AVFrame` retained for the caller |
| 8 | `idx` | 8 | The token recovered from `AVFrame.pts` |
| 16 | `width` | 4 | Visible width in pixels |
| 20 | `height` | 4 | Visible height in pixels |
| 24 | `corrupt` | 4 | Nonzero if the frame flag or decoder error flags indicate damage |
| 28 | `hardware` | 4 | Nonzero for the Direct3D 11 hardware format |

To inspect the Python layout without a window or video device, open PowerShell in the folder beside `TCP Video Streamer.exe`. This command sends a short script to the bundled interpreter through standard input.

```powershell
@'
import ctypes as C
from gpu_native import Picture

print(C.sizeof(Picture))
for name, field_type in Picture._fields_:
    print(name, getattr(Picture, name).offset, C.sizeof(field_type))
'@ | & ".\_app\runtime\python.exe" -I -B -u -
```

The expected total is 32 bytes with offsets 0, 8, 16, 20, 24 and 28. That number measures only the description. The referenced `AVFrame` and its GPU storage have separate lifetimes and sizes. The command checks the Python declarations. Compare those fields against `struct Picture` in `native/bridge.cpp` to check the other side of the interface.

### Opening the decoder

The main thread gives `Receiver` a callable, `api.decoder`. The decode worker calls it inside `Receiver._decode` when starting a session or rebuilding the USB decoder after a failure. `ft_new` uses `avc ? "h264" : "hevc"` to choose the FFmpeg decoder by name. It then allocates an `AVCodecContext` for the decoder state, creates a D3D11VA hardware device and opens the decoder. D3D11VA is the Direct3D 11 video acceleration interface.

There are two distinct prerequisites. The bridge must be able to open the requested decoder and provide D3D11 output surfaces. The receiver must also have the stream parameters that describe the picture. On initial submission it checks for H.264 parameter types 7 and 8 on Wi-Fi or HEVC types 32, 33 and 34 on either TCP profile. If any required type is absent and headers are available, it prefixes the headers to the first packet. An unavailable GPU decoder and a wait for parameter sets call for different troubleshooting steps.

The important settings serve different purposes.

| Setting | Why it is there |
|---|---|
| `get_format = choose_format` | Pick `AV_PIX_FMT_D3D11` when FFmpeg offers it. Otherwise return `AV_PIX_FMT_NONE`, indicating that the required output format is unavailable. |
| `extra_hw_frames = 4` | Reserve extra hardware surfaces so the application can retain pictures while the decoder still needs other pictures as references. This setting specifies additional capacity. It imposes no four-frame playback delay. |
| `thread_count = 1`, `thread_type = FF_THREAD_SLICE` | Request one codec thread with slice threading selected, avoiding a pipeline of FFmpeg frame workers. The application's receiver, viewer and optional file workers run separately. |
| `AV_CODEC_FLAG_LOW_DELAY` | Request low-delay decoding. Dependencies encoded into the stream still apply. |
| `AV_CODEC_FLAG_OUTPUT_CORRUPT` | Allow the decoder to return potentially damaged pictures so the application can decide how to treat them. |
| `AV_CODEC_FLAG2_SHOW_ALL` | Request output even before the first keyframe. How much can be recovered depends on the available data. |

The last two flags permit early or damaged decoder output. Whether the program publishes a particular image depends on `Receiver._decode` and `Receiver.raw_picture`. In Diagnostics, for instance, a corrupt Wi-Fi `Texture` is closed before the stamp is published. The receiver increments its error count and clears its reference-chain confidence. An unflagged picture may still precede the next clean keyframe. A decoder cannot reconstruct a missing reference merely because the application requests early output. See [chapter 7](#tcpv-7) for the source-specific Raw rules. The auxiliary decoder separately checks whether an image is usable for either extraction or full-picture fallback.

### Sending bytes and receiving pictures

Diagnostics creates an `av.Packet`. `Decoder.decode(packet)` reads its public buffer address, size and `pts`. Raw calls `Decoder.compressed(data, idx)` directly with the compressed bytes. Both reach the same `_decode` method and the same decoder across a normal Space transition. The method acquires `api.gate` before calling `_receive` for the whole send and receive cycle.

1. `ft_send` checks the decoder, byte count, and source pointer. It rejects a single input larger than 64 MiB. For a nonempty input it allocates an FFmpeg packet, allocates that packet's data buffer, copies the compressed bytes with `memcpy`, and writes the token into `pkt->pts`.
2. `avcodec_send_packet` submits the packet. The bridge frees its temporary packet afterward. The native decoder manages any data it still needs. A call to `decode(None)` sends a null packet, asking the decoder to drain pending output. The live disconnect path can do this. Switching modes preserves the reference history and skips the drain.
3. After submission, `_receive` repeatedly calls `ft_get`. Each attempt allocates an `AVFrame` and asks `avcodec_receive_frame` for output. A successful hardware picture must have the expected format, a hardware frame context and a texture.
4. `ft_get` fills in `Picture`. Python constructs a `Texture`, which owns the returned frame handle. The loop can return an empty list, one picture or several pictures.
5. If FFmpeg needs more input (`EAGAIN`) or has finished draining (`EOF`), `ft_get` frees its empty frame and returns zero. The Python loop returns the pictures collected so far. The send side treats an unexpected negative result as an error. There is no automatic send retry here.

The letters PTS normally mean presentation timestamp. TCP Video Streamer uses that field to carry an identifier. For example, a positive `417` lets Diagnostics look up `index[417]` even when the output arrives later. A negative token carries a Raw picture's arrival time in nanoseconds. The signs keep delayed output from the two modes distinguishable. These tokens never tell the monitor when to refresh.

Consider a mode change with one output still pending. If the next Raw submission releases an older diagnostic picture, its nonnegative token lets `Receiver._decode` remove any matching entry from `index` and release the frame. A delayed Raw picture returned during a Diagnostics call has a negative token and is closed before the diagnostic lookup. The decoder can retain its reference history without passing an output from the old mode to the wrong loop.

### Which GPU memory holds the picture?

An `AVFrame` with format `AV_PIX_FMT_D3D11` carries two pieces of information the renderer needs.

- `data[0]` points to an `ID3D11Texture2D`, a graphics resource that can hold an array of pictures.
- `data[1]` encodes which array entry contains this picture. Index zero is valid. The bridge converts this value to an integer before passing it to `ft_draw`.

The word **slice** appears in two places. An HEVC or H.264 slice contains compressed coding information for part of a picture. A Direct3D array slice identifies one image in a texture array. A picture encoded with ten HEVC slices can occupy one Direct3D array slice.

FFmpeg can reuse array entries after the last reference to a picture is released. Holding an address for the whole texture would leave the particular entry vulnerable to reuse. TCP Video Streamer retains the `AVFrame` through submission or discard. Wi-Fi Diagnostics keeps one successfully displayed frame until it can replace or explicitly release that picture, so a long stall needs just one retained surface. This is why even a picture that never reaches the screen needs cleanup.

### Attaching Direct3D to the existing window

Pygame-ce creates a window through SDL2, the library it uses to interact with the operating system. Windows identifies a window using an `HWND`. `hwnd_for` loads the copy of `SDL2.dll` alongside pygame, looks up the SDL window by `window.id`, and requests its native window information.

The wrapper reserves 72 bytes for the expected SDL2 layout. It initializes version information, checks the major version and the Windows subsystem value at offset 4, and reads the handle at offset 8. These details depend on the supported Windows x64 SDL2 layout. Recheck them when changing SDL versions. The viewer refreshes the handle after changing fullscreen state.

The Python `Display` starts with a null native handle. The first `prepare` call creates the necessary native state. `ft_prepare` follows the frame's hardware pool to the decoder device and retains a reference to it. A change of device causes the old display state to be released. The software waiting screen can also release that state and allow a future picture to create it again.

### Converting, scaling and drawing

Follow `ft_draw` in `renderer.cpp` in this order.

1. **Validate the target.** Read the client area, the portion of the window available to drawing. Skip a minimized window or an area smaller than 16 pixels in either dimension. Check visible dimensions, array bounds and the input texture format. The accepted formats are NV12 and P010, commonly used for 8-bit and 10-bit video respectively.
2. **Locate the device and output buffers.** `create` gets the decoder texture's Direct3D device, its command context, its video interfaces, and the matching Windows graphics adapter and factory. DXGI, the DirectX Graphics Infrastructure, manages a **swap chain**, a set of buffers used to present pictures to a window. This chain uses two BGRA buffers and `DXGI_SWAP_EFFECT_FLIP_DISCARD`. A separate call requests a maximum frame latency of one on the DXGI device. Neither quantity directly measures end-to-end delay.
3. **Adapt to size changes.** `resize` releases views of the old buffers before resizing, then acquires the back buffer and a render-target view. A **view** tells Direct3D how a resource will be used. A change of window handle or device requires recreating the renderer.
4. **Configure the video processor.** `configure` checks format support and sets up progressive video processing optimized for speed. The nominal input and output rates both read `60/1`, requesting a one-to-one rate relationship. Frame delivery remains driven by the source. The program reuses this setup while the relevant sizes and format remain unchanged.
5. **Select the picture area.** Decoder textures can include alignment padding. The source rectangle uses the visible dimensions. `fit` centers the picture while keeping its proportions. A 1440 x 1080 source in a 1920 x 1080 window leaves 240 black pixels on each side. The code assumes limited-range SDR BT.709 input and requests full-range output. Feeding it material with different color characteristics may produce incorrect colors.
6. **Issue the conversion.** The code creates a temporary input view for this array entry and calls `VideoProcessorBlt`. The GPU converts the video's brightness and color components to BGRA, scales the picture and writes the result. Where the driver cannot target the back buffer directly, the renderer uses an intermediate GPU texture and `CopyResource`. This costs a GPU copy while keeping the video on the device.

<a id="tcpv-framing"></a>

### Lens and edge correction, cropping, zoom and color

The **Image settings** page controls what you see in Diagnostics, including fullscreen Diagnostics. `run_gpu` takes the current `Framing` from the dialog during an edit and from `o.framing` otherwise. `Framing.active` is false when the master is off, or when all geometry settings are disabled or neutral and the LUT is off. In either case `Display.prepare` skips the adjustment texture copy and draw. The normal video pipeline and any requested hybrid overlay continue. `play_raw` always calls `Display.prepare` without the optional framing argument. Switching modes never overwrites the settings.

**Bypass one group.** The selected values stay in `Framing`. For display, a disabled Lens or Edge correction contributes zero to the radial mapping, a disabled Zoom acts as 100%, and disabling Crop edges acts as four zero crops. Switching off Color LUT removes the color lookup. These choices apply across all three profiles and the USB fallback.

**Try a square crop.** At 1440 x 1080, 12.5% of the width is 180 pixels. Removing 180 from each side leaves 1080 x 1080. Moving that 25% entirely to **Left** shifts the visible square to the right without changing its size. On a widescreen monitor the square still has side bars. To enlarge the picture at the expense of more of the scene, raise **Zoom**.

**Follow one output pixel.** The adjustments have the effect of correcting overall and peripheral distortion, cropping four edges, fitting the result proportionally and magnifying around the retained center. The GPU computes the geometry in reverse. When color grading is active, the same draw also looks up the sampled color in a 3D texture.

1. `framing.layout` converts the four crop percentages to source pixels, rounding each edge independently. It fits the remaining width and height to the window, multiplies the fit scale by `zoom / 100` and clips to the window center. Its first four integers describe the visible rectangle in corrected camera coordinates. The last four give the destination rectangle in window pixels.
2. `Framer.apply` locates the original fitted video area using the same rounding as `renderer.cpp`. It copies that area into one reusable GPU texture so the shader can read the camera image while writing the back buffer. Neither letterbox bars nor viewer captions enter the texture. Zoom enlarges the available samples and cannot recover detail lost when fitting the picture.
3. `native/framing.hlsl` draws a full-window triangle. The shared `transform` function paints unused areas black. For a point inside the destination, the shader maps the position into the cropped rectangle. Let `d` be that normalized position relative to the original optical center (0.5, 0.5). For width `W` and height `H`, the squared radius is `4 * ((W * dx)^2 + (H * dy)^2) / (W^2 + H^2)`. It is one at a corner of the full image. This accounts for the different scales of the two axes.
4. With both corrections active, the shader samples the camera image at `center + d * (1 + k1*r^2 + k2*r^4)`. Here `r^2` is the squared radius from step 3. The shader evaluates the scale as `1 + (k1 + k2*r^2)*r^2`. It reads one bilinear sample per in-bounds pixel. Coordinates outside the camera area produce black.

**How the two sliders differ.** `Framing.coefficients` converts the effective signed percentages to `k1 = -0.0032 * lens` and a requested `k2 = -0.0016 * edge`. At half the corner radius, the lens term contributes one quarter of its corner effect to the scale and the edge term only one sixteenth. Both terms vanish at the center. You can change peripheral curvature with little change near the center, even with Lens correction at zero. Setting Edge correction to zero preserves the earlier lens-only mapping. Positive values compensate for barrel distortion. Negative values reverse the adjustment and can expose dark corners. The percentages are tuning controls. Calibrating a particular camera requires separate measurements.

**Why the viewer can limit Edge correction.** The sampled radius is `r * (1 + k1*r^2 + k2*r^4)`. Its slope is `1 + 3*k1*r^2 + 5*k2*r^4`. A negative slope would reverse the picture near the corners. The viewer uses `k2 = max(-0.0016 * edge, -(0.99 + 3*k1)/5)` so the slope stays at least 0.01 across the image. For instance, with Lens at +50% and Edge at +100%, `k1` is -0.16 and the requested -0.16 for `k2` becomes -0.102. The saved values remain +50% and +100%. Decreasing Lens to zero makes the full requested Edge value effective again. `Framing.edge_limited` controls the amber hint on the image page when adjustments are enabled and no other status message takes priority.

<a id="tcpv-color-lut"></a>

### Color lookup and the cost of switching effects off

A 3D lookup table (LUT) maps an RGB input color to an RGB output color. Use tables meant for standard dynamic range video. The viewer works on the fitted camera image after conversion to RGB. It draws extracted hybrid instruments, shortcuts and warnings after the color adjustment. The LUT does affect any instruments already encoded in a shared video feed.

**Which work is skipped?** Lens correction, Edge correction and the LUT have eight possible on/off combinations. The GPU uses a cached shader variant with just the required radial terms and color lookup. Zoom and four crop values share the rectangle calculation. Disabling those switches removes their effect from the rectangle. Their removal does not eliminate work shared with any remaining active effect.

| Effective settings in Diagnostics | Work on the primary picture |
|---|---|
| Master off, or all effects off or neutral | Skip the adjustment copy and draw. |
| Zoom or crop alone | Map the visible rectangle and sample the video. Skip radial terms and the LUT. |
| Lens or Edge correction, or both | Evaluate only the active terms before sampling the video. No color lookup when Color LUT is off. |
| A ready color table, alone or with geometry | Look up the sampled RGB value in the 3D table in the same draw. |
| LUT loading, missing or invalid | Continue with any active geometry. With no other effect, skip the adjustment pass. |

Switching off the last active effect restores the ordinary video path. Switching one effect off while keeping others removes its specific work. An identity table still requires a lookup when enabled. Use the switch to bypass it. These differences in GPU work do not translate to a fixed number of milliseconds on the panel.

**Where files live.** `color_lut.py` reads from `LUTs` beside the EXE. The two supplied files, `Mild contrast.cube` and `Shadow lift.cube`, have 17 samples per axis, or 4,913 RGB triples each. To add a table, place a regular file directly in that folder and reopen **Image settings**. Settings contain the basename only. Absolute paths, subdirectories, symbolic links and a junction for the LUT directory are unsupported.

**Supported cube data.** Use UTF-8 text, optionally with a byte order mark. The maximum file size is 16 MiB. The reader accepts blank lines, `#` comments and an optional `TITLE` header. Specify one `LUT_3D_SIZE N` with `N` from 2 through 65. The input range must be 0 to 1 for each channel. Omit the domain lines or specify `DOMAIN_MIN 0 0 0` and `DOMAIN_MAX 1 1 1`. Provide exactly `N^3` rows of three finite numbers. Red changes fastest, then green, then blue. Keep output values between 0 and 1. The GPU loader clamps output components to this range. One-dimensional tables and combined shaper and 3D tables are unsupported.

**Loading and reuse.** `choices()` refreshes the names on entry to the image page. It invalidates failed entries and cached tables whose file size or modification time has changed. `resolve_lut(name)` submits uncached work to one background worker and returns `None` while the table is loading or unavailable. The cache holds up to three entries. `load_cube` checks for a complete table and confirms the file was unchanged while being read. The render loop does not poll the directory. Reopen the page after adding or replacing files.

**GPU sampling.** The loader packs four half-precision values per entry, with alpha set to one. A ready table occupies an immutable RGBA16F 3D texture. For an axis of length `N`, normalized channel value `c` maps to `(c * (N - 1) + 0.5) / N`. This puts the endpoints on the first and last texel centers. Trilinear interpolation blends neighboring entries in red, green and blue. The GPU samples the 3D texture only when the selected table is ready and enabled.

The display caches compiled shaders, reuses the texture at a fixed fitted size and updates the 48-byte constant buffer when the settings or geometry change. The pass runs under the decoder device lock. It adds GPU work without queuing another video frame or copying decoded pixels back to Python. A missed presentation can still affect delay. Measure on the target hardware with adjustments off and on at the same window size and source rate. The first use creates resources. The viewer loads the nine precompiled adjustment programs from `native/framing.cso` when both the source and bundle hashes match. It compiles the source on first use if the bundle is missing or either hash differs. See [the build instructions](#tcpv-13).

`Display.overlay_failed` closes the failed pipeline, records the error and sets `overlay_retry_at` 500 ms ahead. On a later `prepare` with a fresh auxiliary image and an elapsed deadline, the display clears the error and tries to initialize the overlay again. Repeated failures start another delay. The separate [fallback retry interval](#tcpv-fallback) still applies while the full shared picture is showing.

`framing_error` is independent of `overlay_error`. A failed adjustment pass leaves the original picture available. The viewer reports the error in Diagnostics and suppresses repeated initialization attempts. Switch adjustments off for a frame and back on to retry. The software fallback has its own [filter path](#tcpv-fallback).

### Where graphics enter the draw

With framing active, `Display.prepare` passes a null badge to `ft_prepare`, applies the adjustment and draws viewer text last. The table below describes the underlying paths with adjustments bypassed. On Wi-Fi, goggles graphics are part of the input and move with the camera image. On USB with hybrid OSD, the order of operations matters. A shortcut label copied into the image before comparison could look like another set of goggles graphics.

| Situation | Call path after the primary draw |
|---|---|
| USB without OSD or Custom TCP, Diagnostics | `ft_prepare` calls `ft_badge`. The function uploads the BGRA strip to a reusable texture, then copies a rectangle into the upper left of the back buffer. |
| USB without OSD or Custom TCP, Raw | The strip is null except during the USB recovery message. Custom TCP always passes a null strip in Raw. |
| Wi-Fi, Diagnostics | `ft_badge` copies the [temporary warning](#tcpv-warning) while active, then the ordinary strip on subsequent frames. The encoded OSD is already part of the picture. |
| Wi-Fi, Raw | `ft_badge` can still copy that warning. After it expires the wrapper supplies a null strip. |
| USB hybrid, Diagnostics | The wrapper gives `ft_prepare` a null badge. `Pipeline.apply` receives the auxiliary snapshot and strip. It handles the optional OSD first and writes the strip in a `finally` block, including when the auxiliary image has expired. |
| USB hybrid, Raw | `Pipeline.apply` still receives the clean auxiliary snapshot only. The strip carries any remaining USB recovery message and is otherwise null. |

A valid GPU strip has positive dimensions no larger than 640 x 52 with exactly four bytes per pixel. Both draw paths clip to the available window area. If the hybrid pipeline fails to initialize, the wrapper records `overlay_error` and continues with the native branch. If `apply` raises, the wrapper closes that pipeline and selects the native branch on subsequent frames. Changing the OSD setting or closing the display calls `reset_overlay`. [Chapter 8A](#tcpv-hybrid) examines the matching and drawing steps inside the pipeline.

**Where the software picture goes.** The USB fallback controller closes an existing native display handle before calling `udp_picture.draw_udp`. That function obtains the SDL window surface and wraps the BGRA video plane with `pg.image.frombuffer`. It passes `plane.line_size` as the pitch, the byte distance between successive rows. For example, an 853-pixel row needs 3,412 bytes of pixels. If the plane uses a pitch of 3,424 bytes, ignoring the 12 bytes of padding would start each successive line farther from the correct pixel.

The software path applies any enabled image adjustments, fits the picture into the client area, fills any unused bands black, then draws either the width-adjusted USB warning or the fallback strip. The two-line USB banner is a Pygame surface, so the native texture's 640 x 52 limit does not apply. A successful `win.flip()` here bypasses `ft_present` and the GPU frame counter. See [chapter 8B](#tcpv-fallback) for the return to native output.

### What a successful presentation means

The window thread calls `Display.present()`, which reaches `ft_show` and then `ft_present`. The central instruction is `Present(0, DXGI_PRESENT_DO_NOT_WAIT)`. The zero requests a sync interval of zero. The flag asks DXGI to return if it would otherwise have to wait for an available presentation slot.

| Outcome | Interpretation |
|---|---|
| `prepare` returns zero | There is no prepared image to submit on this iteration. A minimized window is one possible cause. |
| `present` returns zero | The renderer has no prepared image, or DXGI reported that it was still drawing or the window was occluded. |
| `present` returns one | The submission was accepted. Processing, desktop composition, scanout and pixel response can still take time. |
| A native error is raised | Inspect the operation name and the accompanying FFmpeg message or hexadecimal Windows status code. |

`ft_present` clears its `drawn` flag before trying to submit. After a skipped presentation the normal loop moves on to a fresh picture. `Display.blank()` uses `ft_clear` to fill the render target with black and then tries the same presentation path. A request to clear can also fail or be skipped. The last successful return time in Python cannot establish when a particular pixel changed. Both the Wi-Fi warning and USB recovery message use the local clock after `present()` returns. A zero result cannot start either interval.

### Locks, error handling and cleanup

Decoding and presentation share a graphics device. Three locks protect different things.

- `Receiver.lock` protects ownership of the latest decoded picture as the decoder and viewer exchange it.
- `API.gate` is a Python reentrant lock. `Decoder._decode` holds it across packet submission and retrieval. Decoder shutdown also uses it. During hybrid drawing, `Display.prepare` keeps it across the native preparation and the extra calls in `Pipeline.apply`. This prevents a concurrent decoder submission while the extra drawing commands use the device.
- In C++, `Guard` takes FFmpeg's recursive device lock for operations such as preparing, showing and clearing. Its destructor releases the lock when the function leaves scope, including on early returns. The native preparation guard has already left scope when the Python hybrid calls begin. This explains the wider scope of `API.gate` on that path.

Keep unrelated work such as disk writes outside those critical sections. A slow operation while the decoder is excluded can add delay even if the video queue stays short.

`API.call` supplies a 512-byte error buffer. FFmpeg invalid-data status from `send` or `get` becomes a Python `ValueError` so the receiver can handle a bad packet. Other negative status results become `GPUError`. The renderer uses `CHECK` to turn failed Windows operations into readable errors with the underlying `HRESULT` code. USB can retry some decoder and presentation failures. An error reaching the outer handler can still stop the viewer. The application tries to preserve a diagnostic message in `logs/last-error.txt`.

On the decode worker, `retry_usb` clears the pending picture and decoder state. It leaves TCP and the independent shared feed running. It waits for the one-second retry interval to pass and for input with headers before trying another decoder. On the window thread, a `GPUError` during USB preparation or presentation instead closes the display handle and sets `fallback.retry_at` three seconds ahead. These separate intervals let the program keep processing input during recovery. Software fallback itself requires the viewer to have started successfully, including the initial call to `API.load()`.

When editing the code, check the release path for every object you acquire.

| Owner | Release path |
|---|---|
| Python `Texture` | `close()` calls `ft_release`, which frees the retained `AVFrame` reference. |
| Python `Decoder` | The decode worker registers `close()` with an `ExitStack`. Closing the stack on replacement, retry or worker exit releases the decoder context through `ft_close`. |
| Python `Display` | `close()` resets the hybrid pipeline and then calls `ft_drop` for an active handle, releasing the renderer under the device lock and then the retained device reference. |
| Hybrid `Pipeline` | `close()` releases owned graphics interfaces in reverse order. `apply` unbinds its render targets and shader resources after drawing so the swap chain can resize. |
| Temporary Direct3D interfaces | C++ `Temp<T>` releases its interface on leaving scope. |
| Persistent renderer resources | `reset_processor`, `reset_surface` and `dispose` release successively larger groups of dependent objects. |

Python's `Texture` and `Decoder` also provide `__del__` as a fallback. Prefer explicit cleanup. As a practical exercise, find the `finally` block around `surface.close()` in each viewing loop. Trace what happens when `prepare` returns zero and Python executes `continue`. The `finally` block still runs. Compare that path with `WifiHold.remember` and `WifiHold.release` for an accepted Wi-Fi picture. Removing it could leave the decoder short of reusable surfaces precisely when the display is struggling to keep up.

[Contents](#tcpv-contents)  ·  [Next — 8A. Hybrid OSD over USB](#tcpv-hybrid)

<a id="tcpv-hybrid"></a>

## 8A. Hybrid OSD over USB

**The scene and the symbols can have different ages.** The operator wants the moving camera image immediately. A voltage reading or timer comes from a second image that may have been captured and encoded earlier. The viewer compares the shared picture with the available native pictures to identify the graphics. The best match can be an older picture. In hybrid mode the background on screen remains the current native picture. The [separate fallback mode](#tcpv-fallback) replaces the entire picture and warns the viewer when preferred output is unavailable.

### How to tell which image owns the digits

In 3.0.3 the same goggles sharing option serves two purposes. With `source == "wifi"` the primary frame already includes any instruments sent by the goggles. There is no extraction step. With `source == "usb"` and `opts.osd` true the receiver creates an `Auxiliary` object. The compositor uses those pictures for extraction. In [USB fallback](#tcpv-fallback), Diagnostics can instead display the entire shared picture. This distinction survives entering Raw. The USB hybrid recording contains the primary HEVC stream, so the extracted instruments disappear on playback. A Wi-Fi recording retains graphics drawn in the goggles.

The goggles choose the graphics in the shared stream. Their own display can use different icons or include readings that never reach Liveview. The viewer extracts pixels. It has no DJI glyph library, instrument font or telemetry parser from which to reconstruct a missing icon. The bundled font draws the viewer's own messages.

### Two connections on one cable

In the earlier USB bench setup the PC had a DJI USB network adapter at `192.168.60.1/24` and the goggles were at `192.168.60.2`. The computer initiates both conversations.

| | Native picture | OSD source |
|---|---|---|
| Input | Visor Native Video Output | DJI Liveview with graphics already in the pixels |
| Transport | TCP to port 9100 by default | UDP from PC port 12346 to goggles port 9003 |
| Codec | HEVC, also called H.265 | AVC, also called H.264 |
| Example from the earlier paired USB capture | 1440 × 1080, approximately 100 fps in a sustained run | 1920 × 1080, approximately 50 fps |
| Reader | `Receiver.source` | `Auxiliary._source` → `liveview.stream` |
| Decode | Native hardware decoder | PyAV on an auxiliary thread. Late joins can temporarily use two additional software decoders. |
| Destination | Display, optional native recording and reference history | Transient image for graphics extraction |

The resolutions and frame rates describe the observed inputs. The algorithm reads the dimensions it receives. Enabling **Share Liveview to Mobile Device via Wi-Fi** on the goggles made this secondary service available in the tested USB setup. Leave **Camera View Recording** enabled. Actual recording is optional. The PC can stay on its usual network. The viewer neither associates the PC with a Wi-Fi network nor sends flight commands.

### Follow the switch

1. `Properties` returns validated preferences on Save. `gpu_view.reconfigure` compares the old and new profile, endpoint and buffer. When only OSD changes, it calls `Receiver.toggle_overlay` and `Display.reset_overlay` on the existing objects.
2. On enable, `Auxiliary` takes a shallow copy of the options and starts two daemon threads. If native video was manually disconnected, the new link is held as well. The native queue, decoder, recorder and log remain in place.
3. The main thread can ask `aux.fetch()` for the latest clean shared image. A separate `aux.fetch_preview()` offers only unverified graphics to Diagnostics. The native picture can proceed immediately with or without symbols.
4. On disable, `Receiver` detaches the auxiliary object. `Auxiliary.close` signals both workers and invalidates pending work. Closing the overlay pipeline releases its graphics resources. A change of profile, address, port or buffer follows the separate receiver replacement path in [chapter 7](#tcpv-7).

This is the central behavior to protect during refactoring. Switching OSD while recording should produce one uninterrupted native recording, provided that the native connection itself stays healthy.

### From a datagram to a usable overlay

`liveview.run_link` creates the wired UDP socket and the USB variant of `Session`. Both Liveview clients use `Window`, `Reorder` and `AVC`. The [worked example in chapter 4A](#tcpv-wifi) shows how a retransmission across a sequence wrap can release two units at once. On USB a change in `link.units.lost` causes `parser.reset()` before feeding the next complete unit. This drops partial H.264 data spanning a gap and keeps the SPS and PPS. The parser hands its compressed pictures to `Auxiliary.push`. The primary video queue never waits out a 22 ms gap on this socket. When serving the entire fallback display, the same reordering policy can affect the picture the user sees.

The receiver protects three different boundaries.

| Boundary | Mechanism | Why it matters |
|---|---|---|
| UDP session | `Auxiliary.begin` increments `session` and discards the previous work. | A reconnect must start with fresh pictures and matching history. |
| Decode generation | `_discard` increments `_generation`, clears the deque and invalidates both `latest` and the preview. | When six pictures are pending and another arrives, discarding the backlog also invalidates an older conversion in progress. This can occur within one connection. |
| Display sample | `fetch` and `fetch_preview` offer separate snapshots without consuming them. | A 50 fps overlay image can serve more than one native preparation. The caller can proceed immediately if the snapshot is unusable. |

Suppose the decoder has finished reconstructing a shared image and is converting it to BGRA. During that conversion the network worker sees a backlog and calls `_discard`. Without a second generation check the old result could silently repopulate `latest`. That is why `_publish` checks the generation on both sides of conversion.

### What makes a shared image usable?

`Auxiliary._decode` creates an H.264 codec context with three slice threads, enables low delay and requests potentially damaged outputs so it can inspect them. It prepends the two parameter sets when starting without both in the picture. It copies `picture.first_vcl_ns` into the packet’s `pts` field. In this path that value traces back to local input timing. It is independent of the positive diagnostic ID used by the primary decoder.

- A frame flagged corrupt increments the rejection count and clears the normal decoder's latest image. If a conversion would already be obsolete or another picture is waiting, the worker can skip the costly BGRA conversion.
- `_publish` checks the current generation and connection around the conversion. A successful publication stores `(session, first, bgra)`. `fetch` reads this snapshot without consuming it.
- `fetch` also checks the session, connection, stop, cut and reset state. The age must be between zero and `120_000_000` nanoseconds, inclusive. Age is measured from a local first-arrival estimate. An instrument reading might have been sampled well before those bytes reached the PC.
- A valid but slightly older shared image can supply the same mask to several native preparations. A missing or expired image prevents reuse. The viewer can compare the next eligible image with the first available native reference.

<a id="tcpv-usb-preview"></a>

### Recovering USB symbols during a late join

A receiver that joins an active H.264 stream can miss the reference pictures needed to reconstruct later frames. Some encoders refresh different regions over time. USB hybrid Diagnostics can test whether two different starting images eventually produce the same picture. This can recover symbols after a switch from Wi-Fi without restarting the drone. It requires enough fresh, uninterrupted input. Some streams never converge.

The native HEVC picture continues normally. The regular auxiliary decoder continues to run first on every shared picture. When the USB OSD option is enabled and the decoder has processed eight inputs without a clean publication or an IDR, `Auxiliary._decode` can also start `usb_recovery.PairRecovery` on that worker. This adds temporary CPU and memory load on the auxiliary path. The socket and main display threads do not perform those decodes.

1. **Create distinct references.** `_prime` calls `wifi_bootstrap.make_reference` with two contrasting sets of 8-bit Y, U and V values, `(16, 32, 224)` and `(235, 224, 32)`. The helper builds a flat H.264 I_PCM picture with the current headers for each of two independent software decoders. It verifies that they actually decode to different pictures. These local inputs never become camera frames, recorded data or network traffic. The ordinary Wi-Fi path still uses its own gray reference.
2. **Check continuity.** For each real picture, `_check_sequence` reads the first slice and checks the H.264 `frame_num` of reference pictures, including wrap at the SPS-defined width. A missing reference, unsupported slice or invalid decoder output ends the attempt. A transport gap, changed headers, dropped queue input or new USB session also invalidates the comparison. A lost reference can matter even if every subsequent fragment arrives.
3. **Compare every visible sample.** `_one` requires one unflagged 8-bit 4:2:0 frame with the expected timestamp from each decoder. `_agree` checks format and dimensions, then compares all visible Y, U and V bytes. `_pixels` excludes any padding at the end of a row. The test covers the complete shared picture, including the scene behind the instruments.
4. **Wait for agreement.** At least 48 real pictures must have passed through the pair, at least 750 ms must have elapsed between the first and current `ready_ns` timestamps, and the latest eight pictures including the current one must agree exactly. These requirements all apply together. A mismatch resets the agreement count. The decoders continue comparing every subsequent picture.
5. **Publish separately.** `_publish_preview` checks generation, backlog, connection, losses and age around BGRA conversion. `fetch_preview` returns an eligible picture only up to 120 ms from its local input time, inclusive. The negative session number in the GPU snapshot keeps its mask history separate from ordinary shared output. `fetch()` never returns the preview.

**Why the warning remains.** Agreement tests dependence on two starting images. Both decoders can make the same error after a loss. They cannot verify the instrument reading or when it was sampled. Diagnostics shows a two-line warning with every provisional overlay, even with **I** switched off. The standard warning accompanies a synchronized, unflagged native picture.

```text
USB OSD / Unverified
Do not use for FPV flying.
```

Native HEVC and shared H.264 have independent reference histories. A native picture marked `tag.corrupt` or lacking `tag.clean` can still carry an eligible provisional overlay. In this case `usb_preview_badge(True)` combines both warnings.

```text
Check image / USB OSD unverified
Do not use for FPV flying.
```

**Two separate 120 ms checks apply to a provisional overlay.** The shared picture must still pass `fetch_preview()`. The native picture must also be from the current connected USB session with no pending cancellation. The loop checks that its age from `tag.first` is between zero and `STALE` inclusive, and checks again just before preparation. This limits admission of a preview. It does not change the decoder flags or constrain the age of every native Diagnostics picture. A native picture aged 121 ms cannot carry a provisional overlay even if the shared picture arrived only 10 ms ago.

`Display.prepare` checks `aux.fetch()` first. If it is empty and Diagnostics supplied a preview warning, the renderer checks again for a fresh preview outside Raw. Only when it selects the preview does it replace the ordinary strip with the selected USB warning. If the window is too small for the full warning, `overlay.Pipeline.apply` omits the provisional symbols. A failure during this draw cancels presentation of the partial result.

A mismatch withdraws the preview. An arriving shared H.264 IDR or an ordinary clean publication ends the comparison. The IDR still needs to decode successfully before it can supply ordinary symbols. Until then the native picture can continue alone. Raw and the full-picture USB fallback accept only the normal shared snapshot. USB recordings retain the original native HEVC video and omit all extracted symbols. The `provisional` column of `frames.csv` describes the primary Wi-Fi picture only. Use [hybrid events](#tcpv-usb-event) to identify an unverified USB overlay.

### How a stalled USB overlay recovers

`Native only / Waiting for clean OSD` means no clean shared snapshot was available and a provisional overlay could not be shown on this picture. The same message can appear at startup, after a damaged picture or when a resize lasts longer than the last eligible image. A healthy native camera picture continues to play. A missing auxiliary image alone does not trigger full-picture fallback.

Returning from DJI Standard Wi-Fi to Visor Native USB restores the saved USB OSD checkbox. The viewer closes the wireless receiver and, if OSD is enabled, creates a new `Auxiliary` alongside native TCP. The shared H.264 decoder can join between keyframes. Predicted pictures can depend on references it missed. Resetting at a fixed four-second interval can repeatedly throw away the decoder just before a useful refresh. USB now distinguishes continuing picture input from a stalled stream. No pictures or decoder references are transferred from Wi-Fi.

The [Diagnostics event pump](#tcpv-7) lets the socket and decoder workers run during a window drag. Recovery also covers a feed that sends packets but produces no usable pictures. After receiving the first USB video packet, `liveview.run_link` checks `Auxiliary.check_video` at roughly 50 ms intervals on the network worker. The working-session clock starts when `_publish` stores a clean image and updates `_last_clean`. Receiving another packet or decoding a damaged frame cannot renew it.

| State of this USB auxiliary session | Action |
|---|---|
| No video packets yet | Keep the existing reply and initial video timeouts. |
| First video packets but no clean picture | Allow four seconds from the first packet (`START_GAP_NS`). Without a recent H.264 picture, retry the shared feed at that deadline. |
| Ongoing H.264 input, no clean publication and no IDR yet | Keep the decoder while the latest parsed input is less than one second old. At 30 seconds from the first packet (`REFRESH_LIMIT_NS`), retry unless an unverified overlay was published within the last second. A continuously updated preview can keep this session open beyond 30 seconds. Each displayed candidate still has a 120 ms age limit. |
| First IDR has reached the decoder queue, still no clean publication | Allow until the later of the four-second startup deadline and 250 ms after this first IDR (`IDR_DECODE_NS`). This prevents discarding a keyframe just as the decoder begins work. |
| Clean pictures were published, then stopped | `LIVE_GAP_NS` allows one second from the last successful publication. |
| Manual disconnect | Remain disconnected until a reconnect request. |

When a check finds an expired deadline, `check_video` increments `restarts`, sets the status to `Reconnecting USB OSD. No clean picture.` and signals the auxiliary reset. It discards the queue and invalidates the old generation. The UDP worker leaves the current link and starts a new attempt without the usual wait after a socket failure. The native TCP session, HEVC decoder, recording and log stay in place. A new auxiliary session must supply its own clean picture. The restart intervals never extend the 120 ms eligibility limit. For example, a picture first received at 0 ms and published at 30 ms expires just after 120 ms. If there is no later publication, the restart is due at 1,030 ms and runs at the next check.

Only `Auxiliary.push` updates the last input time from `picture.ready_ns`. Acknowledgments, repeated fragments and incomplete H.264 input cannot prolong acquisition on their own. `begin` clears the per-session counters and clocks. A current preview only defers the initial 30-second retry. It never updates `_last_clean`. The one-second loss timer after a clean publication remains independent. Full-picture fallback reads only the clean snapshot.

Missing replies, missing video and missing H.264 headers have separate status messages. Compare the window title with `events.csv`. The receiver queues up to 16 auxiliary transitions. `Log.update` drains this queue and saves events during logging. An auxiliary source created temporarily for full-picture fallback has no primary hybrid log consumer.

### Match the two pictures before selecting instrument pixels

`Display.prepare` first asks the existing video processor to draw the native picture into the back buffer. It holds the graphics gate during the additional passes. `overlay.Pipeline` runs on the display thread. Waiting for UDP has been avoided, but shader compilation, drawing, memory bandwidth and contention can still have a timing cost.

`Pipeline.resize_history` chooses a number of full-color reference slots from the active picture width `w` and height `h`.

```python
slots = max(2, min(8, (96 * 1024 * 1024) // (w * h * 4)))
```

Here the dimensions are those of the **scaled active area** of the back buffer. At 1440 × 1080 this gives eight slots and 49,766,400 bytes for the ring alone. At 3840 × 2160 it gives three. The lower limit of two makes the 96 MiB value a sizing target. Other textures are extra.

`apply` copies the active native rectangle into the next ring slice when a fresh auxiliary image is available. Comparison can begin on the first populated slice. Only populated slices participate as the ring fills. At 100 preparations per second, eight samples span roughly 70 ms from the oldest to the newest. Extraction can start well before that span is available. A 100 fps input can yield fewer preparations. The ring is indexed by actual preparations, so this interval is only an example.

| Shader entry | Input and result |
|---|---|
| `vertex` | Generates a screen-covering triangle from the vertex ID. All four pixel passes can reuse it. |
| `compareFrames` | For each populated slot and six possible centered layouts, compare a 16 × 10 grid of brightness samples. Clamp each absolute difference at 0.25 to limit the effect of bright letters. Add a small penalty of `0.0006 × k` for layout index `k`. |
| `selectFrame` | Reduce the score texture to one pixel containing the winning horizontal and vertical scale, slot and error. |
| `extract` | Reject a match whose score exceeds 0.105. Compare local color and brightness with the chosen native scene and retain likely instrument pixels with their color and opacity. |
| `composite` | Blend the extracted colors into the current native back buffer. The older matching picture stays in the reference ring. |

**Why empty slots cannot win.** While `filled < slots`, `Pipeline.apply` clears the score texture to `(0, 0, 0, 1)` before scoring a new shared picture. The `compareFrames` viewport covers `filled` columns and six rows. The untouched columns keep a score of 1. The `selectFrame` shader scans the whole texture but accepts only scores strictly below its initial best value of 1. This allows a comparison with a single native reference even during repeated size changes. A poor match can still produce a transparent mask.

**Worked geometry.** If a 4∶3 native image is centered in a 16∶9 shared image of the same height, the width fraction is 0.75. In a 1920-pixel image that leaves 240 pixels on each side. The shader’s first layout tests that centered fit. A second tests the full frame. The others test 95%, 90%, 85% and 80% of the fitted size. This limited family of transforms cannot correct arbitrary camera movement, lens distortion or an off-center crop.

**Which pixels survive?** A colored battery icon can differ sharply from the underlying scene even at similar brightness. A black digit on a light panel has the opposite brightness change from a white digit on a dark panel. The shader looks for both kinds of change and checks nearby native samples to avoid treating a slightly displaced camera edge as a symbol. It also checks the bars outside the active camera area, where the shared picture can contain additional instruments.

1. **Measure a difference.** Inside the mapped camera area `difference` takes the larger of the absolute luma difference and 80% of the largest absolute red, green or blue difference. A close match at the center can skip the neighborhood search. For other pixels, `extract` samples native colors to the left, right, above and below at several distances. A close match nearby reduces opacity. The shader favors saturated, bright or dark ink. In a side bar with no corresponding camera pixel it uses the strongest shared color channel to separate marks from the dark bar.
2. **Preserve the supplied color.** The mask stores the shared RGB value alongside opacity. The shader checks for a horizontal run of selection color and for a dark mark between bright samples. For a narrow gap, `composite` and `enclosed` compare opposite sides at several distances. Similar bright surroundings and support on one side can retain an enclosed stroke. The pixel keeps its own shared color. When the match score exceeds 0.03, more restrictive color and panel tests reduce the chance of transferring a displaced scene edge. This can preserve dark text inside a bright selection. The shader multiplies this color by coverage before blending it onto the current native frame.

The renderer adds no artificial outline. Compression, interpolation and partial opacity can change the result. A real instrument that resembles the scene may disappear. An unmatched moving edge can leak through. The comparison never proves that a reading is correct.

### Why the numbers can move when the window changes shape

The shader compares the native scene with a candidate area of the shared image. The final composite has a second geometry decision. `Pipeline.apply` centers a rectangle with width and height

```python
ow = min(v.w, max(w, round(h * sw / sh)))
oh = min(v.h, max(h, round(w * sh / sw)))
```

Here `v.w` and `v.h` describe the window, `w` and `h` the active camera area and `sw` and `sh` the shared image. In a 1920 × 1080 window a 1440 × 1080 camera area leaves 240 pixels on either side. A 1920 × 1080 shared image can use that side space for instruments. Narrow the window to 1440 × 1080 and the same composite width is capped at 1440. The overlay is compressed to fit while the scene keeps its own aspect ratio. If a number shifts during a resize, compare these two rectangles before adjusting the extraction thresholds.

### Why an update, a draw and a displayed symbol differ

Each new eligible auxiliary timestamp triggers an upload and the comparison, selection and extraction passes against the available history. The same mask can be blended into subsequent native frames. `updates` counts extractions and `frames` counts composite draws. A rejected match can yield a transparent mask and still count as a draw. A later presentation can also be skipped. A live feed, a GPU draw and a legible, current voltage reading are three separate observations.

**Why the hybrid OSD stays fixed.** During a [framing adjustment](#tcpv-framing), `Pipeline.apply` copies the original native image into its comparison ring before invoking the adjustment callback. Registration still uses the original geometry. Only the live camera picture is reframed. The extracted overlay is composited in its usual screen position and `write_badge` draws the viewer text last. Camera adjustments still run when no auxiliary image is eligible. This arrangement keeps peripheral digits visible even when the corresponding camera pixels are cropped.

**Two resource lifetimes.** `Pipeline.setup` creates the shared image texture and mask at the shared resolution. Its key includes the device and context, both source dimensions and both session numbers. A change to any of these discards the old mask. `resize_history` separately rebuilds only the reference ring and scores when the fitted camera size changes. While the shared picture remains eligible and its timestamp matches `serial`, the compositor can draw its mask at the new window size without repeating extraction. A new shared picture requires a fresh comparison. Resize never extends the 120 ms eligibility limit. When the compositor receives no eligible picture, `apply` clears `serial` and resets the history counters. The code unbinds render targets and shader resources before a later resize. The diagnostic strip is applied after the hybrid pass so it never becomes part of the stored camera history. USB Raw normally supplies no strip. The [one-second recovery confirmation](#tcpv-fallback) can finish there after a switch from Diagnostics. The temporary Wi-Fi strip belongs to a separate display path.

### Failure policy

| Fault | Expected behavior |
|---|---|
| No UDP reply, bad H.264 frame or stale auxiliary image | Keep native video. Hide expired symbols and resume extraction on the next eligible shared picture. The USB reader retries persistent stalls. |
| Native picture unavailable | Blank stale native frames. After two seconds, Diagnostics can switch to the warned full shared image when available. See [chapter 8B](#tcpv-fallback). |
| Transient overlay initialization or draw error | Keep any usable native picture. Retry the renderer after 500 ms when a fresh auxiliary picture is available. A working renderer can resume without restarting TCP. |
| Shader source missing, compiler fails or the pinned DLL differs | Record the overlay error in the display object. A persistent overlay error with fresh shared input permits full-picture fallback. Otherwise keep usable native video. Correct the resource issue and reset OSD or restart. |
| Strong scene edges, faint text, fast motion or unusual framing | Compare with the goggles. A valid transport and decoder can still yield false strokes or missing digits. |

For a practical check, use the same scene and monitor, and leave sharing on while comparing OSD off and on. Measure scene delay with a flashing LED. Measure instrument delay separately with an independently observable change of the displayed value. The two events answer different questions.

[Contents](#tcpv-contents)  ·  [Next — 8B. Automatic USB fallback](#tcpv-fallback)

<a id="tcpv-fallback"></a>

## 8B. Automatic USB fallback

When native video is unavailable, the user may still be able to see the camera through the shared Liveview service on the same USB cable. The viewer can use that service as a temporary **display** path. A fallback can put flight information on the screen with the OSD switch off because the goggles can draw it into the shared image. The viewer leaves the selected source, saved OSD choice and Windows network alone.

The first successfully displayed fallback picture carries this exact warning.

> **Fell back to high-latency UDP stream because the native stream was unavailable.**  
> **Do not use this high-latency stream for fpv flying.**

The requested wording is the same for both triggers. For diagnosis, `events.csv` distinguishes a missing native picture from an unavailable hybrid overlay. The banner lasts five seconds while fallback continues. The title and Diagnostics strip identify the high-latency USB feed after the warning has cleared. A return to the preferred picture immediately replaces the fallback indication with **Native/Hybrid mode recovered.** for one second.

### Decide which path can still work

| Condition | What the viewer does |
|---|---|
| Native USB works with OSD off | Show native HEVC. There is no extra UDP receiver in steady state. |
| Native USB works and OSD is on | Use the overlay from [chapter 8A](#tcpv-hybrid). A missing auxiliary frame alone leaves native video visible. |
| No successful native presentation for two seconds | Try the full shared USB picture. Reuse `r.aux` when present. Otherwise start a temporary `Auxiliary`. |
| Hybrid rendering reports a persistent error while clean shared pictures arrive | Show the complete shared image after the same grace period. Continue trying the preferred display. |
| No usable shared image | Do not display a stale picture. Use any working native image, or show the waiting screen if neither path is available. |
| User presses **K** | Release the connection. Manual disconnect must never start an alternate feed. **R** starts a new attempt. |
| Wi-Fi or Custom TCP selected | This controller is absent. Wi-Fi has its own [five-second warning](#tcpv-warning). |

Two seconds is an **eligibility threshold**. An OSD-off launch still needs the UDP handshake, video, codec settings and a clean decode after that interval. With OSD on, a suitable picture may already be available. Unplugging the cable removes both routes. Enable **Share Liveview to Mobile Device via Wi-Fi** and **Camera View Recording** on the goggles so the wired sharing service can respond.

### Follow a failed and recovered connection

```mermaid
flowchart TD
    P["Prefer native or hybrid USB"] --> G{"Two seconds without usable preferred output?"}
    G -->|"No"| P
    G -->|"Yes"| U["Borrow or start USB Liveview"]
    U --> F{"Fresh shared image?"}
    F -->|"No"| N["Keep native if usable or wait"]
    F -->|"Yes"| B["Show full UDP picture and warning"]
    B --> T{"Preferred output restored?"}
    N --> T
    T -->|"No"| F
    T -->|"Yes"| R["End fallback and confirm a visible switch"]
    R --> P
```

The state belongs to one `UsbFallback` object in `gpu_view.run_gpu`. The GUI normally calls `poll` when its deadline is due. After a long resize, an eligible fresh primary picture can receive [one submission attempt](#tcpv-7) first. A failed attempt leaves the deadline expired. A temporary reader belongs to that controller. The reader at `r.aux` belongs to the primary receiver. The distinction matters because both use local UDP port `12346`. Starting an extra reader while hybrid is already running would make them compete for the same port.

1. A successful native presentation calls `native_ok` and sets a new deadline two seconds ahead. An open TCP socket or a packet counter alone cannot postpone fallback.
2. A failed overlay initialization or draw is reported in `display.overlay_error`. While this is present the GUI calls `hybrid_failed` instead of renewing the healthy deadline. An empty mask, a missed digit or a short reference history alone does not establish a renderer failure. There is no OCR or ground truth against which the viewer could verify every symbol.
3. When the deadline has expired and the controller polls, it obtains a snapshot using `Auxiliary.fetch`. The same 120 ms **local** age bound and session checks apply. Each distinct picture has a session and first-arrival time. Repeated polls of the same snapshot do not redraw it. The age check continues, so a frozen feed cannot keep an old image eligible.
4. The viewer releases the native swap chain before asking `udp_picture.draw_udp` to use the window's software surface. The native receiver keeps reading the TCP stream. An active recording remains attached to that stream. The separate input and display lifetimes allow recovery without changing the saved source.
5. A successful native display submission ends fallback. A temporary reader is stopped. A borrowed hybrid reader remains with its receiver so graphics can return. An actual connection change or a change to the USB OSD switch resets the controller, releasing any temporary reader before another one can bind.

### Five seconds from a picture, with no extra dialog

`draw_udp` receives a BGRA frame. Its row stride can exceed `4 × width`. Passing `plane.line_size` as the pitch to `pygame.image.frombuffer` prevents the padding bytes from moving the next row sideways. The image is fitted to the window, preserving its aspect ratio. Unused areas are black. The banner is drawn after scaling so the text follows the window size. It has room for the full first sentence and is independent of the smaller GPU shortcut strip.

**Image settings during fallback.** `UsbFallback.poll` passes the current Diagnostics settings to `draw_udp`. The software path uses the same [radial mapping and limit](#tcpv-framing) and [color table selection](#tcpv-color-lut) as the GPU. In `udp_picture._lens_graph`, nonzero effective coefficients select FFmpeg `lenscorrection` on planar RGB. A ready, enabled table adds `lut3d` with trilinear interpolation. The color filter can also run by itself on BGRA. With both effects disabled, the viewer skips the filter graph.

`_correct` caches the graph by input dimensions, effective coefficients and resolved table. FFmpeg opens the selected file when building the graph, including after a change to either effective coefficient. The graph pushes and pulls each picture immediately. If FFmpeg cannot use a selected table with a warp, the viewer tries the warp alone and caches that result. Look for `USB fallback LUT unavailable.` or `USB fallback lens correction unavailable.` in the debug console. A missing, invalid or pending table leaves the other adjustments available. The viewer releases the graph when it is no longer needed.

`framing.layout` supplies the crop and zoom rectangles for software scaling. The goggles' encoded graphics move and change color with the picture. The viewer draws the warning and status strip afterward at normal size and color. Software processing time can differ from GPU processing time.

The controller keys the warning to the pair **reader object and shared session number**. A hidden or minimized window, an invalid surface or an unsuccessful draw cannot start the clock. After the first successful `win.flip()`, the deadline is the local return time plus 5,000 ms. A subsequent picture whose decision time is at or beyond that deadline gets the ordinary fallback strip. The transition is sampled on newly drawn pictures. It is not a measurement of exact pixel timing on the panel.

| Event in an example run | What the user sees |
|---|---|
| 0.000 s, last native presentation | Native video was working. The old frame can be blanked well before fallback starts. |
| 2.000 s, no usable native output | The viewer can now request or borrow shared video. |
| 2.350 s, first successful shared display | Both warning lines appear. |
| 7.349 s, new shared picture | The two-line warning is still active. |
| 7.350 s, new shared picture | The normal high-latency fallback strip replaces the two sentences. |
| 8.100 s, a new UDP session presents a picture | A new warning interval starts. A brief stale pause on the same connection alone would have kept the previous deadline. |
| 8.400 s, preferred display succeeds | The first restored USB picture carries **Native/Hybrid mode recovered.** |
| 9.399 s, another preferred picture | The one-second confirmation is still visible. |
| 9.400 s, next draw | The regular Diagnostics strip returns. In Raw the notice clears. |

### Confirm the return to native or hybrid USB

`UsbFallback.connection` is set only after the viewer has actually shown a shared picture. It survives a gap in shared frames even when `active` becomes false. A startup delay, opening the UDP reader or a failed fallback draw alone produces no recovery message.

`recovering(draw)` selects the cached `recovery_badge()` for the first candidate return frame. If preparation, hybrid rendering or presentation fails, that attempt cannot start the timer. After a successful `Display.present()`, `native_ok` clears the fallback connection and sets `recovered_until` to the return time plus 1,000 ms. Further native frames leave the deadline unchanged. The first draw at or after the deadline restores the usual display. A new fallback can trigger its own confirmation.

Switching to Raw and back preserves the original deadline. A manual disconnect, reconnect or change of USB mode clears it. The notice confirms that the preferred USB video path resumed. A fresh shared picture and a good reference match are still needed for the symbols. The recording contains no viewer text.

### Decoder, fallback and renderer retry intervals

`Receiver._decode` can retire a failed USB decoder while preserving the TCP receiver and recorder. A hardware failure or three consecutive rejected input packets of the handled `ValueError` kind can trigger it. It waits at least one second before another attempt with suitable headers. This operation need not change `r.session`.

An overlay initialization or draw error can clear on a new rendering attempt. The display allows 500 ms between failed overlay attempts and needs a fresh shared picture to retry. A missing picture alone never counts as a rendering error. The presentation controller uses its own two-second grace period. On a persistent compositor error, it spaces display retries by three seconds while fallback is active. That prevents the GUI from destroying and recreating a swap chain on every camera frame. If the shared image disappears, an overlay retry delay must not keep an otherwise working native picture hidden. Failure to load the application runtime or its required bridge at startup occurs before these paths exist.

Fallback always takes the normal picture from `Auxiliary.fetch()`. It cannot borrow an unverified mask or its source picture. A reader borrowed from hybrid OSD can keep waiting for clean output while its preview updates. A temporary OSD-off reader uses the [ordinary startup deadlines](#tcpv-hybrid). An auxiliary restart alone cannot switch the displayed source or start the recovery notice. If fallback is already visible and the USB shared stream reconnects, the first successful fallback display on the new connection starts its own five-second warning.

### Recording, logs and a bench check

**Raw does not show USB fallback.** A stream interruption or a detected hybrid rendering failure can return Raw to Diagnostics. The fallback controller runs there. Pressing Space during active fallback leaves the viewer in Diagnostics. Native recovery does not force a switch back to fullscreen.

**V still selects primary video.** A recording request can remain pending with no native bytes available. If native HEVC is being received during a display fault, the viewer can continue recording it. Entering or leaving the alternate display alone never inserts shared H.264 packets into an HEVC file. A genuine input reconnection can still split a clip.

Start a log before a bench interruption. Look for `USB fallback` entries in `events.csv` and the final twelve such events in `Summary.txt`. An active fallback at log start gets an explicit event. The shared software presentation does not create primary frame timing rows. See [chapter 10](#tcpv-10) for how to read a log with moving fallback video and zero primary submissions.

To exercise the path without losing both feeds, leave the USB cable connected and keep sharing enabled. On the disarmed bench, temporarily disable just the native video service if your setup supports doing so. Observe the first shared picture, the warning and its replacement strip. Restore native output. Check for the one-second confirmation on the returning picture and the matching `USB fallback ended. Native presentation restored` event. Repeat with OSD on and off. If sharing is also turned off, the expected result is no substitute picture. Check the saved recording independently of what appeared on screen.

In the development checks, a silent loopback TCP server and a local Liveview peer produced one shared connection in each USB configuration. Later HEVC input restored the preferred path. A mock clock exercised failed draws, loss, recovery and hybrid rendering failures. Checks at 999 and 1,000 ms after recovery covered the confirmation deadline, including transitions into and out of Raw. These checks used software decoding or in-memory display surfaces. A physical GPU-to-window transition and actual goggles still require a bench check.

[Contents](#tcpv-contents)  ·  [Next — 9. Recording without re-encoding](#tcpv-9)

<a id="tcpv-9"></a>

## 9. Recording without re-encoding

### What V records

Imagine recording ten seconds of a 100 fps stream on a 60 Hz display. The monitor has only about 600 refresh periods. The recorder can still receive about 1,000 compressed pictures. It branches off before the display has chosen which pictures to show. A recording can therefore contain a picture you never saw on screen. The reverse is also possible when recording starts late or stops early.

**V records the primary compressed video.** In Diagnostics, `Receiver.push` offers each assembled access unit to the recorder before it enters the decoder queue. To predict whether a flight timer will appear in the file, ask where the timer became part of the picture.

| Selected source | Video in the file | What happens to the graphics |
|---|---|---|
| Visor Native USB, OSD off | HEVC from TCP | Any markings already encoded by the source remain. |
| Visor Native USB, OSD on | The same native HEVC | The H.264 auxiliary feed and the hybrid digits reconstructed on the GPU are absent. See [chapter 8A](#tcpv-hybrid). |
| Visor Native USB during [automatic fallback](#tcpv-fallback) | Only eligible native HEVC, if available | The entire shared USB picture, including any OSD it carries, is display-only. No shared H.264 recording starts. |
| DJI Standard Wi-Fi | H.264 from the reassembled UDP stream | The complete shared image includes any symbols the goggles encoded in it. A recovery preview can move while the recorded video still needs a keyframe. The local neutral reference stays out of the file. |
| Custom TCP | HEVC supplied by the selected sender | The sender determines the picture, including any graphics already encoded in it. |

Lens correction, edge correction, zoom, the four crops and the color LUT affect the display alone. The viewer adds no audio, mouse pointer, diagnostic strip, latency warning or recovery confirmation to any of these files. A clip stores a single video track. The original UDP fragments and protocol acknowledgments are absent. Entering Raw stops the recorder.

**Example from an earlier 3.0 beta test.** The simulated DJI Standard Wi-Fi session `20261220-182846-997923` saved 126 pictures and reported 125 accepted display submissions with zero logged skips. The writer counted compressed access units. The display counters covered matched decoder output handled by the logger. Those totals can differ even with zero transport gaps. The totals alone cannot identify which picture accounts for the difference.

`Receiver.enable_recording` creates a `Recorder` for `local_path("recordings")`, the folder beside the EXE. A typical relative filename is `recordings\TCP Video Streamer 20261220-183012-345678.mkv`. The keys below are the defaults. Check the shortcut strip if you have remapped them.

The default file type is Matroska, with an `.mkv` extension. A **codec** describes how to compress and reconstruct a picture. A **container** stores one or more streams with information such as track type and timing. Here Python uses PyAV and FFmpeg to **remux** the existing HEVC or H.264 stream, meaning it packages compressed data without decoding and re-encoding each picture. The container may represent headers and packet boundaries differently. Comparing the complete MKV byte for byte with the incoming transport bytes would therefore be a poor test.

### From a keypress to a file

Read `recorder.py` in the order below. The file defines `_Clip` first, but the viewer enters through `Recorder`.

1. **Request.** `Recorder.toggle()` creates a daemon thread on the first request and assigns a new number from `_sequence` to `_current`. A daemon thread can end when the main program exits. The program still takes care to ask it to finish. `active` means there is a request. No completed file is implied.
2. **Wait for headers.** In Diagnostics, `Receiver.push` calls `feed(au, session)` before checking for overflow in the decode queue. The method returns immediately if there is no request or if `au.headers` is empty. No recording directory or clip needs to exist yet. A picture can have usable headers and still depend on an earlier picture.
3. **Pass a reference.** `feed` places the request number and the immutable access unit on `_items`, a double-ended queue. Appending on one side and removing from the other preserves order. The display and writer both have access to the compressed picture. This step avoids copying the whole byte string for the queue.
4. **Wake the writer.** `_cv` is a `Condition`, a lock with a wait-and-notify mechanism. The writer checks for work in a `while` loop. Waiting releases the lock so a producer can append an item. After waking, the writer reacquires the lock and checks again. It takes out one item and updates the counters before releasing the lock. File operations happen outside that lock.
5. **Create a clip.** `_run` opens a `_Clip` for the first eligible picture. The clip uses a local date and time down to microseconds in its filename. Mode `"xb"` means exclusive creation of a binary file. A name collision raises an error and protects the existing clip.
6. **Finish.** Pressing V again calls `_stop`. A queued pair containing `None` marks the end of an active clip. Items already ahead of it are still written. If no eligible picture ever arrived, there is no file to finalize. The worker can sleep and be reused for the next recording.

### When does the clip split?

Distinguish a recording request (`Recorder._current`), a receiver generation (`Receiver.session`, remembered in `Recorder._session`) and a file (`_Clip`). Each has its own lifetime. Assume moving video and an active recording in Diagnostics.

| Action or event | Effect on recording |
|---|---|
| Press **L** or **I** | Logging or visible detail changes independently. |
| Save only a USB OSD change with **P** | `gpu_view.reconfigure` keeps the receiver, decoder, recording and active log. The shared feed can disappear and recover while the same native file continues. |
| Enter or leave automatic USB fallback | The display changes. The recording request, codec and file boundaries continue to follow native HEVC. A native reconnect can still split a file. |
| Change the active source profile, host, port or receive buffer size | The old receiver closes. Its replacement requests recording again if it was active. The new clip needs eligible video. An open timing log continues. Even selecting Custom TCP with the same address and port as USB replaces the receiver. |
| New primary connection | If a request already received data, the next eligible picture with a different receiver generation causes `feed` to queue the old end marker and issue a new request number. A Wi-Fi **R** that keeps the current stream leaves this generation unchanged. |
| Parameter-set bytes change | The worker closes the file and opens another under the same request. |
| Deliberate **K** disconnect or successful entry into Raw | Recording stops. After reconnecting or returning to Diagnostics, press **V** to start again. |

**Why is a moving picture missing from my recording?** In build 3.0.3, USB Diagnostics can display the complete shared H.264 picture while waiting for native video. The title `Native REC requested` means that V is on. Until eligible HEVC arrives, no file opens. If native HEVC keeps arriving during a hybrid rendering fault, the recorder can continue writing it while the screen shows the shared picture. A native interruption never fills the file with substitute frames. Compare the `USB fallback` and recording events in `events.csv`. See [chapter 8B](#tcpv-fallback) for the display decision.

Choosing a different profile changes the recording source. Switching from USB with hybrid OSD to DJI Standard Wi-Fi during recording can produce two MKVs. The first holds native HEVC without the hybrid digits. The second holds shared H.264 with the goggles' own graphics. If the Wi-Fi connection never produces usable headers, only the first file exists. Check the `Video source` events to place the split in a continuing log.

A recovery from overload can also advance the generation. `push` feeds the recorder **before** handling a full decode queue. The picture that triggers recovery can reach the old clip before `begin` increments the generation. TCP waits for headers and a random-access picture. Wi-Fi can restart immediately with H.264 headers, then suppress damaged decoder output. Either path can open a new clip between keyframes. When you see `Video reconnected. Starting a new recording.` in the events, check nearby socket messages to decide whether the transport connection actually changed.

### How the writer chooses the format

`_template(au)` makes an in-memory file with `BytesIO`. It needs a description of the stream, including dimensions. `au.codec` selects the probe and the parameter sets it expects.

| Codec | `av.open` format | NAL types needed | Fallback extension |
|---|---|---|---|
| HEVC | `"hevc"` | 32, 33, 34 for VPS, SPS, PPS | `.hevc` |
| H.264 / AVC | `"h264"` | 7, 8 for SPS, PPS | `.h264` |

If all required types are present in the current picture, the probe reads that data directly. Otherwise it prepends `au.headers`. The call requests frame skipping and one thread.

When the probe supplies a video stream with dimensions, the writer opens Matroska. `add_stream_from_template(video, opaque=True)` copies the stream description for packet passthrough. The code supplies `au.headers` as `extradata` and uses a millisecond time base. The name `start_encoding()` is easy to misread here. This call starts the output container and writes its header. The subsequent calls supply compressed packets directly to `mux`. No loop calls a video encoder. The Matroska options request a cluster time limit of 500 ms and packet flushing. They govern file output and impose no 500 ms wait on the display.

If probing raises one of the caught format errors or cannot yield usable dimensions, the fallback writes the corresponding elementary stream from the table. It writes the available headers once followed by each access unit's data, so parameter sets may repeat. This elementary stream has no added timestamps. The fallback covers that specific probe failure. A full disk or a failure starting the Matroska output takes the write-error path.

To import startup settings for a TCP source, choose a matching HEVC recording. A Wi-Fi clip can have exactly the same `.mkv` extension, but its H.264 headers cannot initialize HEVC.

The recorder begins as soon as it has headers. Starting between random-access pictures can produce a blank or damaged opening. The recorder queues a message for the first later keyframe. You can find this message and normal clip-save messages in `events.csv` if logging is active when the main loop collects them. Routine writer messages go to the log. If the recording ends before any such picture, the file may never show a usable image. Test a longer clip that spans a known keyframe before diagnosing a broken player.

### Where the playback times come from

`_Clip.write` has to assign times because the incoming byte stream supplies no camera clock for this purpose. On TCP, `first_vcl_ns` marks the read containing the first coded slice's start. On Wi-Fi, `liveview.AVC.feed` assigns this field the first fragment arrival time of the first transport unit contributing bytes to the picture. Multiple pictures can share that timestamp. Transport units can also arrive out of order. The first picture establishes time zero. The calculation in the source is equivalent to the following example.

```python
previous_pts = -1
first = 1_000_000_000
for offset in (0, 9_600_000, 9_600_000, 31_200_000):
    arrival = first + offset
    rounded_ms = (arrival - first + 500_000) // 1_000_000
    pts = max(previous_pts + 1, rounded_ms)
    print(pts)
    previous_pts = pts
```

Adding half a millisecond before integer division rounds a nonnegative interval to the nearest millisecond. TCP reads and reassembled UDP chunks can each supply multiple pictures. `max` forces each successive timestamp forward by at least one tick, even if the next arrival value moves backward.

| Picture | Local offset in ms | Rounded | Written timestamp in ticks | Duration in ticks |
|---|---:|---:|---:|---:|
| A | 0 | 0 | 0 | 10 |
| B | 9.6 | 10 | 10 | 1 |
| C | 9.6 | 10 | 11 | 20 |
| D | 31.2 | 31 | 31 | 20 |

Each packet waits in `pending` until the next one reveals how long the previous one should last. `close` gives the final packet the most recent duration. A one-picture clip uses the initial guess of 10 ms. This one-packet delay exists inside the file writer. Display proceeds independently.

**Watch the units.** In `receiver.py` the constant `MS` is 1,000,000 nanoseconds per millisecond. In `recorder.py` it is `Fraction(1, 1000)` seconds per timestamp tick. A presentation timestamp (PTS) tells a player when to show a picture. A decoding timestamp (DTS) tells it when to decode it. The writer sets both equal, assuming this low-delay stream is decoded in presentation order. A source with reordered B pictures would require a different timestamp policy. Bursts, reassembly, scheduling delays and rounding can alter playback cadence. A saved clip cannot recover exact exposure times.

### When the disk is too slow

There are two limits on queued pictures, 256 items and 32 MiB of compressed payload. Whichever would be exceeded first stops admission. At 100 pictures per second a completely stalled writer could accumulate about 2.56 seconds of pictures before the count limit bites. Large pictures can reach the byte limit sooner. Those counters exclude an item already being written, the pending packet, Python bookkeeping and the operating system's file cache. Treat these as limits on recorder backlog alone.

The recorder stops accepting pictures on overflow and asks the worker to finish the ones already admitted. A recognized write error marks the request as failed. The worker skips remaining items for that request and attempts to close the clip. A newer request has a different number. `_messages` carries text back to `Log.update` through `drain()`, so the disk thread never needs to draw a window. Error notices can appear even when CSV logging is off.

On exit, `Recorder.close` sets `_closed`, wakes the worker and waits up to five seconds. A timeout means the file may be incomplete. A clip finishing just after Space can still use some disk or CPU time in the background. Raw sends it no new video. Separating the writer from the display reduces the risk that one slow write will stall playback. Memory bandwidth, scheduling and lock contention still have a cost.

[Contents](#tcpv-contents)  ·  [Next — 10. Reading the logs and measuring delay](#tcpv-10)

<a id="tcpv-10"></a>

## 10. Reading the logs and measuring delay

A blue LED flashes in the camera's field of view. The goggles show the flash, the PC monitor follows and a timer drawn over the image changes. Those are three different observations. **`first_to_flip_ms` answers one narrow question.** How much time elapsed between the PC's first recorded arrival for this primary picture and the return of a successful display submission?

| Source | Start of the local timer | What the picture represents |
|---|---|---|
| Visor Native USB, OSD off or on | The TCP read containing the start of the first HEVC slice | Native video. In hybrid mode the draw can include older symbols from an independent USB feed. |
| Visor Native USB during fallback | No frame timer for the shared display | Only primary HEVC can produce frame rows. Use the fallback events and optical measurements for the displayed picture. |
| DJI Standard Wi-Fi | Earliest observed fragment of all contributing H.264 transport units | The shared image, including any graphics already rendered by the goggles. Some reassembly time is inside the measured interval. |
| Custom TCP | The TCP read containing the start of the first HEVC slice | The HEVC picture from the chosen sender. |

The air unit, radio, goggles, transfer and any socket wait before that first observation are outside the interval. GPU work can remain in flight when the call returns. Monitor refresh, scanout and pixel response also take time. For the digits there is another unknown, the age of the information when the goggles rendered it. A small value in `Summary.txt` can accompany a much larger optical delay. Comparing USB and Wi-Fi local totals alone cannot tell you which reaches the screen sooner.

### Try one capture

1. Start the viewer. Wait for stable moving video, confirm the source in the Diagnostics title and check the input rate. On Wi-Fi, allow the five-second warning to clear after the first successful presentation on that link.
2. Press **L** once. Check that the shortcut strip says **Logging on**. For a simple baseline, leave video recording off and keep the source rate and window mode unchanged.
3. Allow at least 10 seconds of steady video. Press **L** again. The program closes the log files and prepares an archive. Closing the viewer during a capture also finishes it.
4. Open the `logs` folder beside the launcher. Read `Summary.txt` in the new timestamped folder, then compare it with `events.csv`, `seconds.csv` and `frames.csv`. The matching `TCP Video Streamer <timestamp>.zip` contains those same four files under the timestamped folder name.
5. Press **L** again for a separate capture. Each capture gets its own clock origin and files, even if the connection stays open.

**I** controls visible details. **L** controls saving measurements. **V** controls saving video. These switches are independent in Diagnostics. A diagnostic ZIP contains no video payload, but events can include a network address, a recording filename or an error message. Review the text before sharing it.

### What changes in the code when you press L

In `gpu_view.run_gpu()`, the main thread creates a `telemetry.Log` instance when the viewer opens. While logging is off, `Log.frame()` still counts accepted and skipped pictures and maintains a short history for the live display. `Log.update()` drains worker messages, updates recording error status and calculates the input rate and median. The constructor opens no files. Supplying a folder with `--logs` only chooses the destination.

With logging off, **L** calls `Log.toggle(r)`, where `r` is the receiver. The method processes outstanding updates, creates the timestamped folder, opens three UTF-8 files in exclusive creation mode and writes the column names from `HEADERS`. CSV means *comma-separated values*. Python's CSV writer takes care of quoting messages that contain commas.

Three values explain how the capture stays separate from earlier activity.

- `start` marks creation of the `Log` instance. This clock continues across captures.
- `origin` marks the current capture's start. Events stamped earlier are ignored. Wi-Fi can separately export recent aggregate timing summaries as new, labeled history entries when logging begins. A picture whose first recorded arrival preceded this point is excluded even if the decoder finishes it afterward.
- `base` holds the starting submission, skip, input and error counters. Subtracting these from the running counters gives capture totals. Picture IDs continue increasing.

`Log.resume(r)` resets the rolling history and the counters used to compute rates. It runs at capture start and on return from Raw, with the existing receiver. When `gpu_view.reconfigure` replaces a receiver, it also calls `resume` with the replacement. The capture keeps its original clock and the replacement inherits the running input and decoder counters.

On the second **L**, `finish()` writes the final counts, closes the files and queues `archive(folder)` on a single background worker. The worker calls `report.report()`, writes a temporary `.part` archive and renames the completed archive to `.zip`. The main thread checks finished jobs with `collect()`. On exit, `close()` waits for outstanding jobs. The original folder remains available.

The diagnostics worker generates summaries, packages logs and samples optional Wi-Fi link quality. CSV formatting, writing and periodic flushing still happen on the Diagnostics thread. Disk or permission errors can disable logging. Check the on-screen notice and the console. If archive creation fails, inspect the original CSVs. A forced process termination can leave incomplete files.

### How the clocks work

`receiver.now` is an alias for Python's `time.perf_counter_ns`. It reads a clock suited to measuring elapsed time. Its absolute value has no useful calendar meaning. The date and time in the folder name come from a separate wall clock.

Inside the app, timestamps are integers in nanoseconds. `MS` equals 1,000,000 nanoseconds per millisecond. For a timestamp `t`, `Log.rel(t)` computes `round((t - origin) / MS, 3)`. A value of `17422.426` therefore means 17.422426 seconds after capture began. Exporting three decimal places in milliseconds gives microsecond *formatting*. Timing accuracy still depends on where the code reads the clock, scheduling and how the operating system groups incoming data.

### Start with events.csv

| Column | Meaning |
|---|---|
| `t_ms` | Milliseconds since capture start. |
| `event` | A message about the stream, decoder, mode, recording, display or logging state. |

At the start of a 3.0.3 capture, look for `Video source |` followed by the current source label and the reminder `GPU timing ends at submission, before panel light`. A log begun after startup shows a snapshot of the current state. To inspect the connection sequence, begin logging before reconnecting. Subsequent `Video source` events locate changes within one capture. For example, the default Wi-Fi selection gives `Video source | DJI Standard Wi-Fi | 192.168.2.1:9003`. A hybrid USB label includes both TCP and UDP ports.

`Receiver.say()` timestamps a message on the worker before queuing it. The main loop timestamps some other events directly. Recorder messages receive their log time when the main loop collects them. That explains why nearby events can appear in a slightly different order from their timestamps.

For a manual disconnect, `Receiver.hold()` sets `cut_ns` as the source thread handles the cut. `Cut tail` counts logged successes with `last_ms` at or before the cut and the submission returning afterward. On Wi-Fi that field reflects transport-unit delivery to the parser. The timestamp can lag the physical keypress. Its duration is the last such return time minus the cut time. A zero result leaves open the possibility that the GPU or monitor still has a picture in progress.

**USB fallback can show motion between primary submissions.** Read messages beginning `USB fallback` alongside the selected source and native connection events. The profile stays on Visor Native USB. A full shared picture in Diagnostics can appear with either USB OSD setting. The viewer keeps trying the preferred native path. After the five-second warning, look for `USB UDP fallback` and `HIGH LATENCY` in the title. The warning expiring does not establish native recovery.

| Event beginning | What it establishes |
|---|---|
| `USB fallback requested` | With USB OSD off, the viewer started a temporary Liveview receiver. It can still be waiting for a usable picture. When OSD is on, the existing auxiliary feed is available without this request. |
| `USB fallback started` | A shared picture reached the software display. Read the stated reason and shared session number. The event distinguishes an unavailable native picture from an unavailable hybrid overlay. |
| `USB fallback paused` or `USB fallback resumed` | The feed lost a usable fresh picture or recovered on the same connection. |
| `USB fallback display unavailable` | The software display reported a drawing error. Read the rest of the message. |
| `USB fallback ended` or `USB fallback stopped` | Native presentation succeeded, or a connection or settings change stopped fallback. Use the full message to distinguish the outcomes. |

These events help most when logging was already active at the transition. If a capture begins during fallback, an event records that it was already active. The summary includes up to twelve recent USB fallback events with their times. Use the complete event table for a longer history. Fallback contributes no pictures to `frames.csv`. `shown_fps` and the local timing percentiles describe primary submissions only. A log containing just fallback pictures can have no successful primary rows even while video was visible. In a capture with a hybrid rendering fault, HEVC pictures skipped while waiting for a display retry can still produce rows with blank `flip_end_ms`. Use the event times to locate display transitions, then compare the physical LED and its screen image if you need the fallback delay. See [chapter 8B](#tcpv-fallback).

**Raw creates an intentional gap.** With logging enabled, the viewer records the switch into Raw and normally the return or a reason for automatic recovery. The Raw loop skips per-picture logging and per-second updates. An active video recording ends. Once Diagnostics resumes, the capture time still includes the gap, but rates restart from fresh counter baselines. Use the two mode events to estimate the interval. Report optical measurements separately for Raw. USB fallback is available only in Diagnostics. After an interrupted Raw session returns to Diagnostics, check whether the viewer then entered fallback.

### Follow one picture in frames.csv

The receiver carries a `Stamp` object with each primary picture sent to the decoder in Diagnostics. On Wi-Fi that picture is H.264. In hybrid USB mode the primary picture is HEVC and the auxiliary H.264 decoder contributes no rows here. Several parts of the program fill it in. The decoder uses the picture ID to find the right stamp when output becomes available. The main loop calls `Log.frame()` when it submits or skips an image. The logger also collects old stamps displaced from the one-picture mailbox.

| Column | What to read |
|---|---|
| `session` | Receiver generation number. A new attempt or recovery after overload can advance it. An increase alone does not establish that the socket changed. |
| `id` | Diagnostic input sequence number, assigned to a compressed access unit. Use it with `session` to identify the primary picture. |
| `bytes` | Length in bytes of the assembled compressed access unit. Any cached headers added separately for decoder startup are excluded. |
| `slices` | Number of coded video slices counted by the parser. This can vary by source mode. |
| `irap` | The common name for the key flag. TCP uses HEVC random-access types. Wi-Fi sets it when an H.264 IDR slice (NAL type 5) is present. |
| `synced` | 1 when the decoder worker considers the reference chain clean. An unflagged keyframe can establish this state. Damage or a decoding error can clear it. |
| `corrupt` | 1 for a returned picture flagged as damaged. Wi-Fi discards flagged diagnostic output before this row can be written. A zero cannot guarantee visually perfect pixels. |
| `hardware` | 1 when the decoder reports hardware acceleration. |
| `unread_B` | TCP bytes still available after the read that made the picture available to the parser. The value −1 means unavailable and is expected on Wi-Fi. |

Each of the following timestamps uses milliseconds relative to `origin`. Only the last column is a duration.

| Column | Where the measurement comes from |
|---|---|
| `first_ms` | From `a.first_vcl_ns`. TCP uses the first coded slice read. Wi-Fi uses the earliest read across the contributing chunks, which can include headers. |
| `last_ms` | TCP uses the read containing the last attributed byte. Wi-Fi uses the latest delivery tick of the chunks consumed for the parsed picture. |
| `boundary_ms` | TCP uses the read that let the parser declare a boundary. Wi-Fi uses the tick of the call to `AVC.feed` that emitted the picture. |
| `submit_ms` | Immediately before the decoder call. Packet preparation and bookkeeping have already occurred. |
| `decoded_ms` | When the call that returned the decoded surface finished. The GPU can still have work in flight. |
| `draw_start_ms` | When the viewer begins preparing the display update, including any strip redraw. |
| `flip_start_ms` | Just before calling `display.present()`. |
| `flip_end_ms` | Return time of a successful presentation request. |
| `first_to_flip_ms` | Elapsed time from the applicable first arrival to successful return, calculated from the original nanosecond values. |

The last field in the CSV, `provisional`, is a flag. A 1 marks a Wi-Fi recovery preview. USB rows describe native HEVC, so look in the [hybrid events](#tcpv-usb-event) for evidence of a provisional overlay. Check this field even when `corrupt` is 0. Count preview submissions separately from synchronized frames when evaluating successful reconnects.

**Reading a Wi-Fi row.** `wifi_liveview.run_link` passes the current receive or timeout tick to `Reorder.drain`. `AVC.feed` pairs each returned chunk with that tick and the time of its first received fragment. A chunk can wait for a missing earlier unit. A single chunk can also span multiple pictures. The report's generic “first slice read” description is exact for the TCP paths. On Wi-Fi, the reported read span can include reordering and recovery delay. The boundary wait can include another call to the H.264 parser. Neither interval alone measures the radio link.

A blank `flip_end_ms` indicates a skipped picture. The four timing fields from `draw_start_ms` through `first_to_flip_ms` are blank in that case. The `provisional` flag remains populated. Possible causes include mailbox replacement, a mode or connection change, a rejected preparation or an unsuccessful presentation. The blank fields alone cannot identify which one occurred. Missing rows are a separate issue. Inputs discarded before producing a matched output, including those lost during decoder recovery, need never reach `Log.frame()`. An ID gap alone says little about packet loss.

### Worked example from a simulated 2.9 beta capture

Take session 1, native picture 71 in the earlier loopback capture `20261220-182620-149550`. This example uses the same frame columns as 3.0.3. The peer ran on the PC. These are real software timings with a simulated source, useful for understanding the arithmetic. The row describes 3,919 compressed bytes, three slices, a synchronized decoder and no corruption flag.

| Stage | End minus start in ms | Duration |
|---|---|---:|
| Read span | 698.893 − 698.893 | 0.000 ms |
| Boundary wait | 712.784 − 698.893 | 13.891 ms |
| Decode queue | 713.019 − 712.784 | 0.235 ms |
| Decoder residence | 713.615 − 713.019 | 0.596 ms |
| Ready for display | 713.696 − 713.615 | 0.081 ms |
| Draw and present | 714.213 − 713.696 | 0.517 ms |
| **Local total** | **714.213 − 698.893** | **15.320 ms** |

The six durations add up because each interval ends where the next begins. `flip_start_ms` was 713.791. The final stage includes 0.095 ms of preparation and 0.422 ms inside the presentation call. Adding that 0.422 ms to the local total again would double-count it.

Why did a picture with a zero read span spend 15.320 ms in the program? The first and last bytes inherited the same read timestamp. The parser still needed evidence of a boundary from the next read. Almost 91% of the local interval elapsed during that wait. Faster drawing would have saved at most 0.517 ms on this picture. Now consider picture 72. It reached `decoded_ms = 728.889`, but the last four fields are empty. Assigning it a zero delay would artificially improve the median.

### Worked example from an earlier 3.0 beta Wi-Fi simulation

The DJI Standard Wi-Fi capture `20261220-182846-997923` used a peer at `127.0.0.1:62885`. Traffic stayed on the PC. The recording and presentation counts in [chapter 9](#tcpv-9) came from this run. Session 1, ID 85 contained 1,957 H.264 bytes and 17 slices. Its `unread_B` was −1.

| Stage | End minus start in ms | Duration |
|---|---|---:|
| First fragment to last contributing chunk delivery | 1148.726 − 1148.495 | 0.231 ms |
| H.264 boundary wait | 1164.007 − 1148.726 | 15.281 ms |
| Decode queue | 1164.308 − 1164.007 | 0.301 ms |
| Decoder residence | 1165.036 − 1164.308 | 0.728 ms |
| Ready for display | 1166.258 − 1165.036 | 1.222 ms |
| Draw and present | 1166.623 − 1166.258 | 0.365 ms |
| **Local total** | **1166.623 − 1148.495** | **18.128 ms** |

Most of this interval was spent waiting for a boundary. The two worked examples use different codecs, rates and pictures. The difference between 18.128 and 15.320 ms cannot be attributed to wireless transmission. Neither loopback run used an actual radio link.

### Read seconds.csv as a trend

`Log.update()` emits a row once the elapsed interval reaches at least one second. It divides changes in counters by the actual interval. A busy viewer can produce unevenly spaced rows. A short capture can have a header and no full interval.

| Column | Unit and interpretation |
|---|---|
| `t_s` | Seconds since the capture began. Multiply by 1,000 to compare with event times. |
| `session` | Current receiver generation at sampling time. A sample can straddle a restart. |
| `Mbps` | Primary input megabits per second. Multiply counted bytes by 8 and divide by 1,000,000 and elapsed seconds. Byte accounting depends on the source. |
| `decode_fps` | Matched primary pictures counted per second after decoder filtering. Wi-Fi omits flagged output. |
| `shown_fps` | Accepted display submissions per second. Some may never reach the panel. |
| `stream_aus` | Cumulative diagnostic input access units since this capture began. A unit can be counted before being discarded. |
| `decoder_errors` | Cumulative counted decoder exceptions and missing ID matches since capture start, plus matched damaged Wi-Fi output discarded by the decoder worker. A TCP damage flag alone leaves this count unchanged. |
| `fifo_frames` | Approximate compressed queue depth at sample time, in entries. A brief buildup can fall between samples. |
| `rcvbuf_B` | Receive capacity reported by the primary socket. USB Liveview has a separate socket for overlay or fallback. Capacity gives no direct measure of occupancy. |
| `unread_B` | Latest available unread TCP byte sample. It excludes bytes still in transit and data already read by the app. Wi-Fi uses −1. |
| `skipped_total` | Cumulative skipped diagnostic pictures reported to the logger during the capture. |
| `p50_ms`, `p95_ms` | Rolling median and 95th percentile of local total time, in milliseconds. |
| `receive_median_ms`, `lookahead_median_ms` | Rolling medians for read span and boundary wait. |
| `wait_median_ms`, `decode_median_ms` | Rolling medians for decode queue and decoder residence. |
| `mailbox_median_ms`, `draw_median_ms` | Rolling medians for ready-to-draw delay and drawing through the end of presentation. |

The live strip's fps comes from the change in `r.idx`, the diagnostic input count. A viewer can receive 100 pictures per second while successfully submitting about 60. On Wi-Fi a damaged decoded picture can raise `decoder_errors` without adding a row to `frames.csv` or incrementing `skipped_total`. The recorder may already hold the compressed data for that picture.

**Which bytes enter the rate?** On TCP, `r.total` grows by the length of each primary read in Diagnostics. The secondary USB H.264 traffic is excluded. On Wi-Fi, `run_link` counts accepted video datagrams as `len(data) - 20` payload bytes. This excludes the Liveview header and control messages. Retransmissions and duplicates can contribute bytes even when reassembly produces no additional complete picture. The rate can therefore differ from both the bitrate of a saved MKV and total adapter traffic.

### Follow the UDP transport

The last eleven fields of `seconds.csv` distinguish two monitored Liveview receivers. See [chapter 4A](#tcpv-wifi) for the wire format. `Log.update` reads `r.radio` for a primary DJI Standard Wi-Fi connection and `r.aux.link` for USB Liveview. Each is a separate instance of the transport logic. The `osd_` fields describe the configured hybrid receiver. USB fallback with OSD on borrows that feed. With OSD off, `UsbFallback.temporary` owns a separate receiver outside `r.aux`. Its traffic can produce a visible fallback picture while the `osd_` and `wifi_` fields remain zero. Custom TCP leaves both groups at zero. An absent link and a new link that has yet to receive video can also yield zeros.

| Wi-Fi primary | USB auxiliary | Meaning in `liveview.py` |
|---|---|---|
| `wifi_packets` | `osd_packets` | Valid video packets counted before reassembly discards duplicates. |
| `wifi_gap_events` | `osd_gap_events` | Reassembly skipped an incomplete run or reset pending work after a backlog. One event can cover multiple missing fragments. |
| `wifi_recovered` | `osd_recovered` | Fragments accepted into reassembly with retransmit bits set. Completing a picture is a separate milestone. |
| `wifi_duplicates` | `osd_duplicates` | Repeated, already passed or conflicting fragments discarded by `Reorder.add`. |
| `wifi_rejected` | `osd_rejected` | Packets counted as invalid by `Session.receive`. Decoder errors have a separate counter. |
| See `session` below | `osd_session` | The auxiliary receiver's current session number, or zero when there is no auxiliary receiver. |

**Wi-Fi timing before and during logging.** The Wi-Fi Diagnostics title, `Viewer build` event and summary identify the running build. `wifi_liveview.Session.sample_timing` reports one interval about every second and a final partial interval on socket shutdown. The UDP receiver calls `SocketTiming.observe` after each receive or timeout. It sends a `Wi-Fi timing` entry to the regular event queue without another network transaction. A reporting interval can straddle the logging toggle. Read the interval duration and the event time together.

With logging off, `Log.update` retains up to 60 interval summaries in `Receiver.wifi_recent` for that Wi-Fi receiver. **L** consumes the summaries ending within the preceding 60 seconds. The `Wi-Fi history` entries carry the export time in `t_ms` and state how many milliseconds before logging each interval ended. They can include earlier connections on this receiver. A receiver change discards its history. No payload, credentials, addresses or frame rows are held in these summaries. Active logs still identify the connection. No diagnostic files are created by the history feature until logging starts.

| Timing field in `events.csv` | How to read it |
|---|---|
| UDP reads and timeouts | Includes control traffic. The 8 ms timeout is a requested wait. Thread scheduling can lengthen a call. |
| Max recv and max outside | Longest receive call and longest interval from one return to the next call. A long outside interval can indicate delayed reader scheduling or processing. |
| Peak unread, empty, queued, unavailable | Windows `receiver.unread` queries FIONREAD after each successful read. The peak is sampled queued bytes across datagrams. The counts describe post-read observations. The TCP columns `unread_B` remain at -1 for Wi-Fi. |
| Max socket wait bound | For each covered nonempty datagram, subtract a conservative time for the last observed empty socket from the receive return time. Use the time before the zero-byte query or the start of a call that timed out. The largest difference rounds up to 0.1 ms. An unavailable query resets the reference. The fraction gives coverage. A long bound alone cannot prove a queue formed. |
| Max fresh fragment gap | Longest interval between new fragments or continuing silence since the last one, including time crossing a sample boundary. Duplicates and control packets do not end it. Unknown before the first new fragment. |
| Link totals | Cumulative counters for this connection. Compare successive samples on that connection. Requests can repeat IDs. |

A short socket bound covering every relevant read narrows the search for delay. It excludes time before delivery to the socket, including any wait in the goggles or the network driver. Reproduce a lag on a disarmed bench with a stopwatch in the camera view and the same live stopwatch beside the viewer. Capture both together. Compare this difference with the local frame timings and the matching socket interval. Continue to use the goggles for flight.

With Wi-Fi already selected, **L** writes a `Wi-Fi baseline` when the session is available. The following events use cumulative counts for the connection. Subtract the baseline for activity inside this capture. `tail requests` counts messages, `requested tail IDs` counts all entries including repeats and `requested tail arrivals` counts subsequent accepted matching IDs while tracked. An arrival need not be caused by the request. A fresh frame still requires successful decoding and presentation.

Check `Wi-Fi handshake accepted` for the number of hellos and elapsed time until the first accepted reply. `received first IDR` identifies an original type-5 picture reaching the parser. Verify its decode and presentation separately. The following additional counts in the Wi-Fi link and ending events are cumulative per connection.

| Count | Meaning |
|---|---|
| `hellos` | Initialization packets sent. The first accepted reply ends hello transmission. |
| `neutral starts` | Accepted local attempts to prime a candidate decoder. |
| `warm-up pictures` | Unflagged real pictures withheld during settling. |
| `provisional pictures` | Fresh preview outputs admitted by the worker. Check `flip_end_ms` for actual submissions. |
| `retained retries` | Requests to retry while the existing Wi-Fi connection met the progress checks. |

**Wi-Fi display pauses** appear in `events.csv`. `Wi-Fi paused. Holding picture` gives the picture ID and session. Match both to the original row in `frames.csv` when that submission occurred during logging. If you begin a capture during a marked hold, `Wi-Fi already paused.` gives its original session, ID and local age. `Wi-Fi pause ended.` gives the reason and the picture age in milliseconds when released. Subtract the two events' `t_ms` values to estimate the interval with the label visible. A resize redraw produces no duplicate pause event. A redraw adds no frame row and contributes nothing to `shown_fps`. A GPU exception during the redraw produces `Wi-Fi pause display failed.` A display exception on the first replacement frame from a new session can produce `Wi-Fi display handover retry.` once per hold.

Only during logging, `Log.sample_quality` sends the pinned adapter index to the background worker. `wifi_adapter.link_quality` asks Windows for real-time connection quality, with a fallback to the active wireless adapter's reported receive and transmit rates. A `Wi-Fi radio` event can include signal percentage, RX and TX link rates, frequency and signal strength. These are adapter readings. Use `Mbps` in `seconds.csv` for application throughput. A driver can omit fields or return no reading. The viewer skips unavailable details and never requests a network name, password or network scan. [Microsoft's connection quality fields](https://learn.microsoft.com/en-us/windows/win32/api/wlanapi/ns-wlanapi-wlan_realtime_connection_quality) describe these values.

For a wireless connection, look for the once-per-second `Wi-Fi link` events in `events.csv`. Verify the selected interface index and local IPv4 address. These values identify the path without logging the network name or password. The same events and the final `Wi-Fi session` entry report control replies, requests for missing sequences, late retransmissions, H.264 pictures with type-5 slices (IDR), decoder-flagged pictures and usable pictures. A single missing sequence can be requested repeatedly. The count of pending holes is a snapshot. The retired count covers holes removed by local recovery. Tail expirations count stalled partial groups cleared together. An in-session resumption means the receiver subsequently assembled at least one complete unit on the same socket. Check usable and presented counts separately. Receiver end is the local video window boundary. Sender end is the most recent aligned value at offset 10 in an accepted type-1 or type-2 packet. Only the recent type-1 status value can supply a hint for a wholly absent burst. These sequence numbers wrap and are local to the current connection. A received type-5 picture can itself be damaged. Check `frames.csv` for actual successful display submissions.

**These are cumulative link counters.** A log can start partway through the connection. Use differences between samples from the same link for a rate. The earlier simulated Wi-Fi run produced the following samples.

| Elapsed time | `wifi_packets` | `wifi_gap_events` | `wifi_recovered` | `wifi_rejected` |
|---|---:|---:|---:|---:|
| 1.001 s | 291 | 0 | 1 | 1 |
| 2.002 s | 507 | 0 | 1 | 1 |
| Connection end, about 2.110 s | 521 | 0 | 1 | 1 |

The first two rows came from `seconds.csv`. Their difference gives (507 − 291) / (2.002 − 1.001) ≈ **216 packets/s**. The closing row comes from the `Wi-Fi session 1 ended` event, outside the periodic samples. The summary can therefore show 507 packets on one line and 521 on the next. Fourteen additional packets arrived after the last sample. A connection still open when logging stops will have no end event for that connection in the log.

**Which counter resets?**

- **Wi-Fi.** The frame `session` belongs to the primary receiver. An overload can advance this number without replacing `r.radio`. A fresh connection creates a new radio object with new counts. `report.py` prints the last nonzero packet sample for each receiver generation plus any Wi-Fi end events. Adding the reported session totals risks counting a shared link twice.
- **USB Liveview.** The frame `session` belongs to the native receiver. `osd_session` and `Hybrid USB session` describe the auxiliary attempt. An automatic retry after a stall advances the auxiliary session while the native session can stay unchanged. Resizing the window alone does not create a new session. Saving OSD off and on can create a fresh auxiliary object whose numbering starts over. The summary retains the last nonzero sample for each pair of primary and OSD session numbers. Consult the source changes in `events.csv` when a pair repeats.

<a id="tcpv-usb-event"></a>

### Read a hybrid USB event

Read the latest hybrid event as a snapshot. Here is an illustrative entry with the current format.

```text
Hybrid USB session 1: 48 decoded, 2 rejected, 23.4 ms since USB arrival. USB OSD live. GPU updates 35, draws 70, automatic OSD rejoins 0, session inputs 49, IDRs 1, OSD comparisons 0, best match streak 0, unverified OSD publications 0, preview draws 0, on flagged native 0
```

- **Decoded and rejected** come from `Auxiliary`. The decoder can return a picture and then reject it for damage. A decoder exception can increment the rejection count without returning a picture. Subtracting these two counts does not give the number of overlays displayed. Both counters persist across link retries within the same auxiliary object.
- **Since USB arrival** measures local time since the first contributing transport fragment of the current candidate. It includes reassembly and processing on the PC. The 120 ms rule limits the local age of a candidate. The age of the flight-controller reading when DJI painted it is unknown. `unverified OSD age` uses the same local clock for a provisional image. `no usable overlay` means neither snapshot was available at the instant of sampling.
- **GPU updates** counts extraction passes on newly selected shared pictures. **Draws** counts composite passes. One extraction can supply several native draws, even across a resize, while that same shared picture is still fresh. These counts belong to the graphics pipeline and can restart when it is replaced. To verify actual text, compare the monitor with the goggles. A composite can contain zero visible letters, and presentation can still fail.
- **Automatic OSD rejoins** counts resets requested by `Auxiliary.check_video` after clean pictures stop or fail to start. This total belongs to the current auxiliary receiver. It survives a UDP rejoin and starts over on replacement of the receiver. A normal socket retry can change `osd_session` without incrementing this counter. The value appears in `events.csv`, with no extra column in `seconds.csv`.
- **Session inputs and IDRs** count H.264 pictures submitted to the auxiliary queue and those containing a type-5 slice. Both reset on a new UDP attempt. The first IDR need not produce a usable overlay. Look for `First clean publication` and then increasing GPU draw counts.
- **USB OSD session** events distinguish a mid-stream wait, the first IDR, the first clean publication and the reason for an automatic retry. Start logging before switching sources. A sampled count can include activity before logging started.
- **OSD comparisons** counts real pictures compared by the pair in this session. **Best match streak** is the longest run of identical outputs seen so far. These counters survive a restart of the pair within the same UDP session. A best streak of eight alone cannot tell you whether the current picture passed the [whole test](#tcpv-usb-preview).
- **Unverified OSD publications** counts the provisional USB images made available in this UDP session. A publication does not guarantee a draw. Look for `Comparing two USB OSD reference histories.`, `Unverified USB OSD available at input` and `Withdrew unverified OSD.` in `events.csv`. The withdrawal reason distinguishes loss of agreement, a decoder reset and a return to the ordinary path. `First IDR` and `First clean publication` mark separate steps.
- **Preview draws** counts composite passes that used a provisional USB snapshot. **On flagged native** counts the subset prepared over a damaged or unsynchronized native picture. Both follow the graphics pipeline and can reset when it is replaced. They count preparation, so a transparent result or a later failed presentation can still increase them.

For a resize test, compare the last hybrid event before the drag with the next event after it. The GUI can pause sampling while Windows handles the drag. If `osd_session` and the rejoin count increase together while the native `session` stays fixed, the shared feed restarted independently. Confirm recovery by looking for `USB OSD live` and further GPU draws. A change to the fitted picture size alone requires neither a UDP rejoin nor a new native session.

First check the display status. During fallback the viewer displays the full shared image. Its flight symbols depend on what the goggles encoded. If native video keeps moving but the hybrid OSD disappears, check the chain in order. Do packets increase? Does the decoded count rise? Are pictures being rejected or aging out? Are updates and draws advancing? If all stages advance, inspect image alignment and symbol contrast. A live feed can still yield an empty mask. `CHECK IMAGE` concerns the native decoder. See [chapter 8A](#tcpv-hybrid) for the overlay decisions.

**Where did the preview stop?** Compare successive samples from one session and the same graphics pipeline.

| Log evidence | What to check next |
|---|---|
| Comparisons increase, publications stay at zero | Check the comparison count, best streak, elapsed time, losses and age. The log reports the best streak so far. It cannot confirm that the last eight pictures matched. |
| Publications increase, preview draws stay flat | Check the age of both pictures and the native connection. Use Diagnostics outside fallback and its recovery notice. Enlarge the window so the full warning fits. A clean shared picture also takes priority. |
| Preview draws increase, including `on flagged native` | Check `synced` and `corrupt` on the primary USB rows. The combined badge identifies uncertainty in both sources. A native warning does not invalidate the independent comparison. |
| Draws increase but there is no confirmed display submission | In `frames.csv`, `submit_ms` times input to the decoder. A populated `flip_end_ms` means the primary presentation request succeeded. A skipped request leaves the four display timings blank. The sampled hybrid counters do not link an individual mask to a particular presentation. |
| Presentation continues but an icon is missing | Compare the [full shared picture and the extracted overlay](#tcpv-12-osd). A GPU draw can succeed with no accepted pixels. |

### Why the summary can differ from the strip

`Log.history` holds up to **300 accepted pictures**, including provisional ones. At 60 accepted pictures per second that covers roughly five seconds. Each per-second timing sample can overlap heavily with the previous one. Starting logging, switching receiver session or returning from Raw clears the history. Empty histories can produce zeros.

`report.py` reads the saved rows after the files close. It retains up to **five sessions** and the **last 1,200 accepted pictures per retained session**. Within each window it selects rows with `synced == 1` and `corrupt == 0`. If none qualify it uses the entire window and labels the result provisional. Its rate summary takes separate medians of the samples with positive `decode_fps`. A session with both 30 fps and 100 fps periods can therefore have a 30 fps median. Inspect the individual samples before drawing a conclusion. This summary label can also occur for unsynchronized USB or TCP input. Use the separate `provisional` flag in `frames.csv` to identify the Wi-Fi recovery preview specifically.

Python's `statistics.median` averages the middle pair for an even sample count. The helper `pct` sorts the values and takes rank `ceil(0.95 x N)` for p95, counting ranks from one. A different picture can occupy that rank for each stage. **Compute each picture's total first, then take the percentile.** Adding the six separately reported p95 values or medians generally gives the wrong result. Small rounding differences are also possible because the CSV timestamps are rounded individually.

Changing USB OSD alone also leaves the rolling history and native generation intact. The summary's title lists distinct source labels in first-seen order. Switching from off to on and back to off can therefore produce only two labels. For comparisons, keep one setting per capture, let the stream settle before pressing **L** and retain `events.csv` for the exact sequence.

### Exercise — check a summary with Python

Open PowerShell beside the EXE, after finishing a log. Paste the entire block. It uses the bundled interpreter and the Python standard library, reads the most recent capture and leaves the release folder unchanged. For a custom log location, adjust `Path("logs")`.

```powershell
@'
import csv
from collections import deque
from math import ceil
from pathlib import Path
from statistics import median

files = sorted(Path("logs").glob("*/frames.csv"))
if not files:
    raise SystemExit("No capture found. Press L to start and L again to save.")

latest = files[-1]
sessions = {}
with latest.open(encoding="utf-8", newline="") as handle:
    for row in csv.DictReader(handle):
        if row["flip_end_ms"]:
            key = row["session"]
            sessions.setdefault(key, deque(maxlen=1200)).append(row)

print(latest)
if not sessions:
    raise SystemExit("No accepted primary submissions. Read events.csv.")
for key in list(sessions)[-5:]:
    rows = sessions[key]
    clean = [r for r in rows if r["synced"] == "1" and r["corrupt"] == "0"]
    times = sorted(float(r["first_to_flip_ms"]) for r in (clean or rows))
    p95 = times[ceil(0.95 * len(times)) - 1]
    print("Session", key, "clean" if clean else "provisional", len(times),
          f"pictures, median {median(times):.2f} ms, p95 {p95:.2f} ms")
'@ | & ".\_app\runtime\python.exe" -I -B -
```

Compare the numbers with each session's **Local total** row. Applied to the earlier simulated 3.0 beta DJI Standard Wi-Fi capture, the script reports the following.

```text
Session 1 clean 125 pictures, median 17.98 ms, p95 33.44 ms
```

Here the 2.002 s sample in `seconds.csv` showed a rolling median of 18.038 ms. The completed report includes pictures submitted after that sample. The earlier simulated 2.9 beta capture used for picture 71 produced these results.

```text
Session 1 clean 113 pictures, median 15.10 ms, p95 18.30 ms
Session 2 clean 6 pictures, median 15.05 ms, p95 69.97 ms
```

The second session has only six accepted pictures. Its p95 is the slowest of the six because the chosen rank is ⌈0.95 × 6⌉ = 6. A single slow startup picture can dominate this statistic.

Investigate the largest individual values and the gaps between successful submissions as well. For example, a stopped stream can create a half-second gap with no slow picture in the percentile calculation. Check whether a Raw transition, USB fallback, reconnect or writer failure coincides with the gap. The elapsed time between native submissions alone cannot distinguish a frozen display from an interval showing fallback video.

### Measuring the blue LED

For end-to-end video delay, film the physical LED and its monitor image together. Count **intervals** between the same transition in the two images. At 240 frames/s, each interval is 4.167 ms. If a light first appears in frame 40 and its monitor image first changes in frame 54, the estimate is (54 − 40) / 240 = 58.3 ms. Align the two targets vertically in the high-speed camera image where practical to reduce rolling-shutter bias. Repeat for both rising and falling edges. A single transition can land at a favorable or unfavorable point in a display refresh.

**Historical USB bench results.** In these operator reports, “sharing on” means that the goggles' sharing option was enabled. The PC was using the USB setup. These observations predate the current DJI Standard Wi-Fi profile. The stated uncertainty for this series was **±7 ms per measurement**.

| Optical interval | Configuration | Reported delay |
|---|---|---:|
| Camera to PC monitor | Earlier standalone shared OSD, sharing on | 85 ms |
| Camera to PC monitor | Native picture, sharing on | 60 ms |
| Camera to PC monitor | Native picture, sharing off | 55 ms |
| Camera to goggles | Sharing off, USB disconnected | 40 ms |
| Camera to goggles | Sharing off, USB connected and streaming | 40 ms |
| Goggles screen to PC monitor | Sharing off, USB connected and streaming | 20 ms |

The corrected final interval is **20 ms**. It compares when the two screens changed. Adding the two consecutive intervals gives roughly 60 ms from camera to monitor, consistent with the direct 55 ms observation at this resolution. USB transport, decoding and display scanout can overlap, so assigning all 20 ms to the cable would be misleading. The two 40 ms readings show no resolved change in the goggles. The 5 ms difference between the native measurements is smaller than the quoted single-measurement uncertainty.

The earlier 85 ms measurement used the complete shared picture. Its nominal 25 ms difference from native with sharing on compares two different video paths. In 3.0.3, either USB OSD setting prefers the native picture. The earlier test predates automatic USB fallback and provides no build 3.0.3 fallback measurement. The separate DJI Standard Wi-Fi profile carries the complete shared picture over a different connection. The 85 ms observation supplies no measured delay for that network. In a later, separate test with the aircraft armed, the operator reported **40–50 ms for the hybrid camera picture**. The exact build, matched native baseline and uncertainty for that run were unspecified. The earlier ±7 ms does not automatically apply. Neither series isolates the added cost of the hybrid overlay.

For a matched **USB overlay** comparison, hold sharing **on** in the goggles, alternate only the viewer's OSD switch and use the same monitor, refresh rate, window mode, camera settings and aircraft state. Use a disarmed bench setup. Keep logging and recording consistent, measure several transitions per condition and note any freezes. Confirm the displayed path using both the status and the `USB fallback` events. Analyze fallback intervals separately so that an OSD comparison uses native video on both sides. Measure Raw and Diagnostics separately. To study **overlay delay**, film the same clearly identifiable OSD change in the goggles and on the monitor. That measures the extra screen-to-screen delay for the graphic. Measuring its absolute age also requires a time reference for the underlying telemetry event.

For a **USB versus Wi-Fi** test, use a disarmed bench and log each source separately. Wait for the Wi-Fi warning to clear, keep the same physical LED and display setup, and measure each source optically. Record the actual input rates, any link retries, gaps and visible freezes alongside the distribution of LED delays. Changing profiles changes the stream the goggles supply, the codec, the transport and the local timing origin. This experiment compares complete viewing paths. Isolating just the wireless network would require a controlled source supplying the same encoded material over both transports. The Wi-Fi picture is intended for observation only. Do not use it for FPV flying.

### Earlier beta 2 adjustment timing on the development PC

This offscreen test predates the USB overlay resize changes. The RTX 4060 test used a decoded 1440 x 1080 sample with Lens correction at 50%, Edge correction at 22% and Zoom at 100%. It timed the GPU copy and draw with Direct3D timestamps. Each cell is the median of 320 warmed, interleaved runs. The two off conditions used the same settings, and their output pixels matched exactly. The on condition used the bundled 17 x 17 x 17 Shadow lift table.

| Output and crop | LUT off | LUT on | LUT bypassed again |
|---|---:|---:|---:|
| 1440 x 1080, no crop | 33.8 microseconds | 41.5 microseconds | 33.9 microseconds |
| 1080 x 1080, 12.5% from each side | 23.1 microseconds | 29.3 microseconds | 23.2 microseconds |

On this hardware bypassing the LUT removed its measurable cost. Geometry remained active throughout this test. Turning off all effects skips the copy and draw entirely. Separately, loading the nine verified shader programs took about 0.8 ms in one process, compared with about 31 ms to compile them. These measurements exclude live decoding, initial texture upload, presentation, monitor scanout and USB fallback. Use a camera and light source to measure glass-to-glass delay.

[Contents](#tcpv-contents)  ·  [Next — 11. Experiments you can run without a drone](#tcpv-11)

<a id="tcpv-11"></a>

## 11. Experiments you can run without a drone

Open PowerShell in the extracted release folder. These exercises import the same modules the viewer uses. They do not start the viewer, contact the goggles, change settings or create a recording. Paste each block in full, including its first and last lines. The first line starts a PowerShell here-string. The closing line sends the whole script to the bundled Python interpreter. Each example runs in a fresh process. Some imports print the pygame-ce version before the expected output.

| To check | Exercise | What it can establish |
|---|---|---|
| A source selection changed after upgrading | [Chapter 3](#tcpv-profiles), then 11.1 | Saved USB preference and active source flags |
| The first or last picture seems late | 11.2 and 11.4 | Parser lookahead in HEVC and H.264 |
| A gap was reported but the video recovered | 11.3 | Distinguish a repaired gap, a skipped unit and a late retransmission |
| A digit disappears while video continues | 11.5 and 11.6 | Freshness and shader availability |
| The first Wi-Fi picture arrived late | [The test in chapter 7](#tcpv-warning) | The warning interval begins at a successful presentation |
| The summary and display disagree | 11.7 and [chapter 10](#tcpv-10) | Endpoints, units and sample selection |

### 11.1 Switch profiles while keeping the USB preference

Use the actual preferences class. Its `apply_to` method populates the options used by a receiver. Construct the three endpoints from the bundled defaults. Call no save method.

```powershell
@'
from types import SimpleNamespace
from preferences import DEFAULTS, Preferences, source_name

opts = SimpleNamespace()
for mode in ("usb", "wifi", "tcp", "usb"):
    p = Preferences(*DEFAULTS[mode], source=mode, osd=True)
    p.validate()
    p.apply_to(opts)
    print(mode, opts.usb_osd, opts.osd, source_name(opts))
    assert opts.usb_osd and opts.osd == (mode == "usb")
'@ | & ".\_app\runtime\python.exe" -I -B -u -
```

The first Boolean stays true throughout. The second reads true, false, false, true. In Wi-Fi mode the image can contain flight information even though `opts.osd` is false. That flag controls local extraction. To see the migration of an older settings file without writing it, run the [chapter 3 exercise](#tcpv-profiles).



### 11.2 Separate the last byte from the time a frame becomes available

Suppose the last byte of picture A arrives at 1 ms. When can the parser deliver A? Feed three short, synthetic NAL units to the real parser. They have plausible headers and first-slice flags but no decodable camera content. Only the parser sees them.

```powershell
@'
from hevc import AnnexB
def nal(kind):
    return bytes([0, 0, 1, kind << 1, 1, 0x80, 0x55])

ms = 1_000_000
parser = AnnexB()
for kind, t in [(19, 1), (1, 11), (1, 24)]:
    for au in parser.feed(nal(kind), t * ms):
        print(au.nal_types, au.key, au.last_ns // ms, au.ready_ns // ms)
'@ | & ".\_app\runtime\python.exe" -I -B -u -
```

Expect `(19,) True 1 11` and `(1,) False 11 24`. The first picture is a random access picture. The parser needed the next header to know the preceding picture was complete. That is a 10 ms difference for the first picture and 13 ms for the next. Neither difference measures decoder speed.

Try moving the last time from 24 to 40. Only the second ready time changes. Try splitting the second NAL just before its first-slice byte and passing the two pieces to `feed` with different timestamps. Can the parser decide that it has a new picture before seeing the second piece? There is a third picture still inside the parser at the end of the example. For a known end of file, `parser.flush()` can return it. On a live link a pause alone does not establish a complete final picture.

### 11.3 Repair a gap, then let the same gap expire

This reproduces the ABC and D example in [chapter 4A](#tcpv-wifi). The first half checks the request for a missing packet. The second checks which bytes actually reach the parser. All times are synthetic.

```powershell
@'
from liveview import MS, Window
from wifi_liveview import Session
from struct import unpack

window = Window(0)
window.note(65528, 0)
window.note(8, 2)
print("frontiers, missing count, list", unpack("<4H", window.encode()))
window.note(0, 1)
print("after recovery", unpack("<3H", window.encode()))

def run(repair):
    q = Session().units
    q.add(65528, 7, 3, 0, b"A", 1*MS, False)
    q.add(8,     7, 3, 2, b"C", 2*MS, False)
    q.add(16,    8, 1, 0, b"D", 4*MS, False)
    assert list(q.drain(4*MS)) == []
    if repair:
        q.add(0, 7, 3, 1, b"B", 7*MS, True)
        ready = list(q.drain(7*MS))
    else:
        deadline = 4*MS + q.gap_wait
        assert list(q.drain(deadline - 1)) == []
        ready = list(q.drain(deadline))
        q.add(0, 7, 3, 1, b"B", deadline+MS, True)
    print([(b, first//MS) for b, first in ready],
          q.recovered, q.lost, q.duplicates)

run(True)
run(False)
'@ | & ".\_app\runtime\python.exe" -I -B -u -
```

The first tuple is `(65528, 8, 1, 0)`. The last two fields describe one missing sequence, zero. The second tuple is `(8, 8, 0)`. The contiguous frontier has caught up. In the printed delivery lists, the numbers next to the payloads are the local arrival times retained for each unit, in milliseconds.

| Run | Delivered bytes and first times | Recovered | Lost | Duplicates |
|---|---|---:|---:|---:|
| Repair at 7 ms | `ABC` at 1 and `D` at 4 | 1 | 0 | 0 |
| Skip at 104 ms, late repair at 105 ms | `D` at 4 | 0 | 1 | 1 |

D starts waiting at 4 ms. A fresh Wi-Fi session allows 100 ms, so D leaves at 104 ms. The assertion verifies the complete successor is still waiting one nanosecond before expiry. The late B can no longer change delivered data. To try the USB policy, import `Session` from `liveview`. Its 22 ms allowance makes the deadline 26 ms. The example reads the allowance from `q.gap_wait`.

### 11.4 Watch a real H.264 parser wait for another picture

Generate four small pictures with different gray levels in memory. This example uses the bundled software encoder to make test input. The live viewer receives compressed data from the goggles. No encoder runs in its display or recording path.

```powershell
@'
from fractions import Fraction
import av
from liveview import AVC, MS

encoder = av.CodecContext.create("libx264", "w")
encoder.width, encoder.height = 160, 96
encoder.pix_fmt = "yuv420p"
encoder.time_base = Fraction(1, 50)
encoder.framerate = Fraction(50)
encoder.options = {"tune": "zerolatency",
                   "x264-params": "bframes=0:repeat-headers=1"}
packets = []
for i in range(4):
    image = av.VideoFrame(160, 96, "yuv420p")
    for plane, level in zip(image.planes, (40 + 20*i, 128, 128)):
        plane.update(bytes([level]) * plane.buffer_size)
    image.pts, image.time_base = i, encoder.time_base
    packets.extend(bytes(p) for p in encoder.encode(image))
packets.extend(bytes(p) for p in encoder.encode(None))
assert len(packets) == 4

parser = AVC()
pictures = []
for i, data in enumerate(packets):
    t = (20*i + 1)*MS
    for au in parser.feed(data, t, t + 2*MS):
        pictures.append(au)
        print(au.codec, au.key, au.first_vcl_ns//MS,
              au.last_ns//MS, au.ready_ns//MS)
assert [p.data for p in pictures] == packets[:3]
assert pictures[0].headers and pictures[0].key
assert not AVC().headers
'@ | & ".\_app\runtime\python.exe" -I -B -u -
```

For the packaged encoder and parser, the output columns are the codec, key flag, local start estimate, last contributing tick and boundary recognition tick. Times are in milliseconds.

```text
h264 True 1 3 23
h264 False 21 23 43
h264 False 41 43 63
```

The first input starts at 1 ms and enters the parser at 3 ms. The next input enters at 23 ms and lets FFmpeg deliver the first complete packet. Its **boundary wait** is 20 ms. The script supplied four pictures and received three. It stopped before a fifth picture or an end-of-stream flush. The fourth picture is still pending in the parser. These controlled timestamps illustrate lookahead and do not measure radio latency.

Try changing only `20*i` in the simulated arrival calculation to `10*i`. The boundary wait should halve, even though every encoded byte is identical. Now compare with the HEVC example in 11.2. This is one reason that a timing comparison between different camera frame rates needs care.

### 11.5 Locate the OSD freshness boundary exactly

A repeatable clock lets us test a boundary without relying on how precisely Windows wakes a sleeping thread. This experiment substitutes an ordinary object for a decoded image. No worker threads are started. The unit under test is the decision to offer an existing image to the compositor.

```powershell
@'
import auxiliary as a
aux = a.Auxiliary(None)
aux.connected.set()
t0 = 1_000_000_000
aux.latest = (aux.session, t0, object())
limit = a.MAX_AGE_NS
for age in (-1, 0, limit, limit + 1):
    a.now = lambda: t0 + age
    print(age, aux.fetch() is not None)
a.now = lambda: t0
aux.session += 1
print("old session", aux.fetch() is not None)

# A current provisional image can never satisfy the clean accessor.
from types import SimpleNamespace
probe = a.Auxiliary(SimpleNamespace(osd=True))
probe.begin()
probe.connected.set()
image = (-probe.session, t0, object())
probe._preview = (probe._generation, probe._losses(), image)
a.now = lambda: t0 + limit
assert probe.fetch_preview() is image and probe.fetch() is None
a.now = lambda: t0 + limit + 1
assert probe.fetch_preview() is None
a.now = lambda: t0

# At 30 s a recent publication defers a retry. New input alone cannot.
deadline = t0 + a.REFRESH_LIMIT_NS
probe._last_input = probe._last_preview = deadline
probe.check_video(deadline, t0)
assert probe.restarts == 0
probe._last_input = deadline + a.LIVE_GAP_NS
probe.check_video(probe._last_input, t0)
assert probe.restarts == 1

# Two independent synthetic sessions. Neither starts a socket or decoder.
for last_clean, gap in [(None, a.START_GAP_NS), (t0, a.LIVE_GAP_NS)]:
    probe = a.Auxiliary(None)
    probe.connected.set()
    probe._last_clean = last_clean
    probe.check_video(t0 + gap - 1, t0)
    assert probe.restarts == 0 and not probe.reset.is_set()
    probe.check_video(t0 + gap, t0)
    assert probe.restarts == 1 and probe.reset.is_set()
'@ | & ".\_app\runtime\python.exe" -I -B -u -
```

Expect false, true, true, false, then false for the old session. An image at exactly 120 ms is eligible. One nanosecond later it is too old. Moving the clock back to the image time cannot revive an image from another session. The age starts with local reception. A number already delayed in the goggles could still pass this test. The separate preview has the same 120 ms limit and remains invisible to `fetch()`. The next assertions hold the input fresh at the 30-second deadline, then let the preview publication age by one second. Only the second check requests a retry. The final loop checks the separate deadlines at four seconds from the first packet and one second from the last clean publication. They call the check directly, so the interval between network checks does not affect these assertions. The substitute clock disappears when the interpreter exits.

### 11.6 Check the graphics files before starting a viewer

Check the native bridge fingerprint, load all nine image adjustment programs, verify both color tables and load all five hybrid shaders. This exercise needs the unmodified 64-bit bridge. It uses the Windows shader compiler only when a bundle or its source fails verification. It creates no display surface.

```powershell
@'
from overlay import programs
from framing import shaders, PIXELS
from color_lut import load_cube, LUT_DIR

assert set(shaders()) == {"vertex", *PIXELS} and all(shaders().values())
for name in ("Mild contrast.cube", "Shadow lift.cube"):
    table = load_cube(LUT_DIR / name)
    assert table.size == 17 and len(table.pixels) == 8 * 17**3

for name, code in programs().items():
    print(name, len(code))
    assert len(code) > 0
'@ | & ".\_app\runtime\python.exe" -I -B -u -
```

The image shader and cube checks are silent on success. The shader checks exercise the same cache or compilation paths as the viewer. Success alone cannot tell you which path ran. Expect five hybrid shader names, `vertex`, `compareFrames`, `selectFrame`, `extract` and `composite`. The lengths are in bytes and may depend on the compiler. A mismatch before compilation points to the interpreter architecture or the bridge file. A compiler error names a shader problem. Success here still leaves device creation, color conversion, mask alignment and presentation to check on a real display.

### 11.7 Read an existing log as an experiment

Use a completed Diagnostics log from chapter 10 if you have one. If you have both TCP and Wi-Fi logs, work through them separately. A UDP row's `unread_B` value of `-1` means the TCP queue measurement is unavailable. Pick a row for a displayed picture. Identify the earliest available receive time, the time the parser recognized the boundary, the time decode started and the time presentation returned. Calculate the non-overlapping differences, then check their sum against the difference between the endpoints. Repeat for the largest delay in the run. Did the same interval dominate?

Now compare that local timeline with a filmed LED transition. The independent camera clock includes exposure, transmission and display scanout. The application clock starts inside Windows, and a returned present call can precede visible pixels. These clocks answer different questions. Keep both results with their endpoints and their uncertainty. A missing measurement, especially the age of the overlay itself, should stay marked as unknown.

[Contents](#tcpv-contents)  ·  [Next — 12. Troubleshooting by finding the last successful step](#tcpv-12)

<a id="tcpv-12"></a>

## 12. Troubleshooting by finding the last successful step

Ask **"What is the last thing we know worked?"** A valid reply from the goggles, an assembled picture, a decoded GPU surface, a successful display request and a visible pixel are five different observations. Start with the source shown in the Diagnostics title.

| What you see | Where to start |
|---|---|
| DJI Standard Wi-Fi with no moving picture | [Follow the first Wi-Fi picture](#tcpv-12-wifi) |
| Wi-Fi briefly freezes or shows an old picture | [Check the pause and recovery times](#tcpv-wifi-pause) |
| Visor Native USB with no camera image | [Check the USB network](#tcpv-12-usb), then [follow the HEVC stream](#tcpv-12-hevc) |
| USB shows a high-latency warning or a full shared picture with OSD off | [Identify USB fallback](#tcpv-12-fallback) |
| Visor Native USB with moving native video but no digits | [Check the second USB connection](#tcpv-12-osd) |
| Custom TCP with a blank image | [Check the sender and the HEVC format](#tcpv-12-hevc) |
| Unexpected source or port after an upgrade | [Check the active profile](#tcpv-12-settings) |
| Image adjustments seem to vanish or carry over to a different source | [Check the saved image settings](#tcpv-12-settings) |
| Diagnostics works but Raw stops or the warning seems wrong | [Check Raw and the warning timer](#tcpv-12-raw) |

Work on a disarmed bench with one viewer. Change one setting at a time. These checks use the default shortcuts in **3.0.3**. If you changed them, use the actions listed in Properties. Run the PowerShell examples from the extracted release folder.

### Windows startup and graphics

| Symptom | First check | Why |
|---|---|---|
| Double-click appears to do nothing | Look for an existing viewer. If it has closed, check the date and contents of `logs\last-error.txt`, then try the console check below. | A second launch can exit silently. The launcher and `main.record_error` try to write the latest fatal error to this file when the directory is writable. An older message can survive a successful run. |
| Missing files or Python import errors | Confirm that `TCP Video Streamer.exe`, `TCP_VS_debug.cmd`, `LUTs` and the entire `_app` folder are together in a writable extraction. Run the import check below. | The graphical launcher loads the bundled `python312.dll`. The console launcher uses the matching interpreter. Both rely on the shipped packages. |
| `Expected the bundled PyAV 16.1.0 x64 libraries` or `Expected FFmpeg 8.0` | Restore the complete release in a fresh folder. | The native bridge checks the library versions it works with, including avcodec 62.11.100 and avutil 60.8.100. Changing the system command-line FFmpeg leaves this pair untouched. |
| `Cannot initialize D3D11VA`, `No GPU texture from decoder` or a video processor error | Record the native message, numeric result, GPU, driver and source format. Check Windows x64, hardware decoding and Direct3D 11 video processing for that format and resolution. | The primary decoder needs H.264 for Wi-Fi and HEVC for both TCP inputs. The USB auxiliary feed for hybrid OSD and fallback has its own software H.264 decoder. A working overlay decoder gives no assurance of hardware H.264 support. |

Close the viewer before these checks. The EXE file version identifies the build. The command file reports the release name. The last line checks the bundled imports and prints the loaded library versions. None of these commands opens a video stream.

```powershell
(Get-Item -LiteralPath ".\TCP Video Streamer.exe").VersionInfo.FileVersion
& ".\TCP_VS_debug.cmd" --version
& ".\_app\runtime\python.exe" -I -B -c "import sys, av, pygame; print(sys.executable, sys.version, av.__version__, pygame.version.ver, av.library_versions)"
```

<a id="tcpv-12-settings"></a>

### The wrong profile opens or a setting will not stick

Press **P**. Check the source, IPv4 address, port and receive buffer together. Each source remembers its own values. Use **Save**, then reopen Properties to confirm them. **Esc** cancels the edit. If a save fails, read the inline message and check folder access, free space and shortcut conflicts. A buffer of `0` selects the source default. The valid range is 0 to 65,536 KiB and the port range is 1 to 65,535.

| Symptom | What to check |
|---|---|
| Settings changed after moving folders | The viewer reads `settings\preferences.json` beside the application. With the viewer closed, preserve a copy of the old file before editing or replacing it. A missing file starts with USB and OSD off. For invalid data the console can print `Cannot load settings/preferences.json. Using defaults.` Run `TCP_VS_debug.cmd` from this folder to see the reason. |
| An old OSD choice now selects Visor Native USB | The 2.9 `osd` and `hybrid` flags and earlier 3.0 `osd` or `hybrid` source selections request the USB overlay. The old OSD-only UDP endpoint is discarded. Check the resulting **TCP** address, port and buffer. A saved USB or hybrid TCP profile can supply those values. The stock endpoint is `192.168.60.2:9100`. A previously active hybrid profile keeps its primary TCP values. |
| USB OSD appears after returning from Wi-Fi or Custom TCP | The USB checkbox is remembered. Only the USB profile displays it. `--source usb` honors it, `--native` turns it off and `--osd` or `--hybrid` turns it on. The old `--source osd` and `--source hybrid` aliases also turn it on. A launch override alone leaves the file unchanged. |
| The viewer rejects a command line | Use one source selector. For example, use `--source wifi` alone for the shared picture. There is no `--demo` switch. A positional settings clip must be inside the release folder and applies only to a TCP input. |

Changing the source, address, port or buffer starts a new receiver and splits an active recording. This includes switching from USB to Custom TCP at the same address. A running diagnostic log continues. Find the `Video source` event and match later rows to the new session. See [the recording checks](#tcpv-12-clips) for file boundaries.

**Test the image controls separately.** With a 4:3 source in Diagnostics, open **P**, then **Image settings**. Start with **Reset image**. Set **Left** and **Right** to **12.5** each. The preview should be square. Switch **Adjustments** off to compare with the full picture, then on again. **Save**, close the viewer and relaunch from the same folder. Both switches and both numbers should be restored. Turn **Crop edges** off. Enable **Color LUT** with `Mild contrast.cube` selected. The picture should stay uncropped. Switch **Crop edges** on again. The square view should return with the same color adjustment.

| Symptom | What to check |
|---|---|
| The crop disappeared in fullscreen | **Space** selects Raw, which always bypasses all effects, including the color lookup. Use **F** in Diagnostics for fullscreen with adjustments. |
| The settings are on but the image looks unchanged | Check **Adjustments** and the switch beside the effect. At 100% zoom with the other percentages at zero and Color LUT off, the display skips the adjustment pass. Try Edge correction alone on a full, uncropped grid. Watch the corners. The center moves very little. |
| `Edge correction limited to prevent folding at the corners.` | The combined correction has reached its limit. Lower Lens correction to allow a stronger Edge correction or reduce Edge correction until the hint clears. The viewer saves both requested numbers. |
| The corners are dark after correction | Bring negative corrections closer to zero or increase zoom slightly. Zoom hides some of the scene, including any graphics encoded in the shared picture. |
| `Loading color LUT...` | The viewer reads the table in the background. The existing geometry remains visible while the colors are pending. |
| `Add a .cube file to LUTs and reopen Image settings.` | No table is available to select. Restore a supplied table or add one of your own. |
| `LUT missing or unreadable. Check the LUTs folder.` | Put the file directly in `LUTs` beside the EXE and reopen **Image settings**. Saved settings contain the filename only. Select another file or disable **Color LUT** to bypass it. |
| `Invalid LUT. Choose a 3D .cube with size 2 to 65.` or unexpected colors | Check the [3D cube format](#tcpv-color-lut). Compare with the supplied `Mild contrast.cube`. Reopen **Image settings** after replacing a file to refresh the list and retry failed loads. Use a table intended for standard dynamic range video. |
| Switching off Color LUT did not visibly change delay | The GPU skips the color lookup. Zoom, crops or distortion correction can still require the shared adjustment draw. Turn **Adjustments** off to bypass it completely. Use a filmed LED to check camera-to-screen delay. |
| The next source looks cropped or loses digits | All profiles share one set of values. Switch **Adjustments** off to restore the original framing without losing the numbers. Cropping can hide graphics already encoded into the shared picture. |
| The numbers did not survive a restart | Check the `framing` object in `settings\preferences.json` for this release. **Cancel** and **Esc** discard the preview. Use **Save** to check for inline errors. A console message beginning `Using default image adjustments.` identifies invalid image data. See [chapter 3](#tcpv-profiles) for the permitted values. |

<a id="tcpv-12-wifi"></a>

### DJI Standard Wi-Fi, from joining the network to the first displayed picture

> **Wifi streaming has high latency.**  
> **Do not use for FPV flying.**

This is the full shared picture, including any OSD supplied by the goggles. Verify reception and delay on a disarmed bench. See [chapter 4A](#tcpv-wifi) for adapter selection, packet format and reassembly.

**1. Check the Wi-Fi adapter.** Confirm live video in the goggles, enable **Share Liveview to Mobile Device via Wi-Fi** and disconnect any phone or other viewer using the shared feed. Join the goggles' network in Windows and stay connected if it reports no internet. Ethernet can stay connected. If the viewer is in a synced folder, make the extraction available offline first. Select **DJI Standard Wi-Fi**, start with `192.168.2.1`, UDP `9003` and buffer `0`, then save. Visor Native Video Output is unnecessary for this source.

```powershell
Get-NetIPConfiguration |
    Format-List InterfaceAlias, InterfaceIndex, IPv4Address, IPv4DefaultGateway
```

Compare the Wi-Fi interface index and IPv4 address with the log below. The viewer selects an active Wi-Fi adapter on the configured peer's subnet each time it connects. The Wi-Fi selection takes precedence over the default Ethernet route. Windows assigns a temporary local UDP port. The fixed port `12346` belongs to USB Liveview. A TCP port test against `9003` cannot verify the UDP service.

**2. Capture both kinds of retry.** In Diagnostics, press **L**. With video running, press **R** once. Then press **K**, wait for **Disconnected** and press **R** to make a new connection. Keep the window visible for 30 seconds. Repeat the **K** and **R** test without restarting the aircraft and finish with **L**. Compare `events.csv`, `seconds.csv` and `frames.csv` over the same interval. A retained connection and a new one should have different event histories.

| Last evidence | What it establishes and what to try |
|---|---|
| `No active Wi-Fi link` or `Multiple Wi-Fi addresses match` | Check Windows has joined the goggles' network and obtained an IPv4 address on the same subnet as the goggles. If several wireless interfaces match, the viewer prefers a unique one whose gateway is the configured peer. If still ambiguous, disconnect the other wireless connection. The viewer retries automatically. |
| `Cannot bind Wi-Fi interface` | Windows refused the selected interface or local address. Recheck the adapter's current address. Each retry repeats the selection. |
| `Waiting for` the peer, then `No reply` or `No response` | Connecting a UDP socket selects a peer locally. Only a valid reply proves the peer responded. Check the Wi-Fi network, address, port, sharing and competing clients. Until a valid reply arrives, the viewer sends a hello roughly every 250 ms. A socket refusal or reset can end an attempt early. |
| `DJI Liveview connected` or `Goggles replied. Waiting for video.` | A valid packet arrived. Control traffic alone can keep replies alive. If `wifi_packets` stays at zero, check the air unit and camera picture, restart sharing and press **R**. |
| `Wi-Fi connected. Rebuilding the picture from a neutral reference.` | Local priming succeeded. Check warm-up and provisional counts. A preview can remain blank when the affected pictures are very late or flagged by the decoder. |
| `Unsupported Wi-Fi preview format` or `Wi-Fi preview unavailable` | This input format or local decoder could not use the helper. The existing decoder continues looking for a real stream refresh. |
| `Wi-Fi synchronized on a new stream keyframe.` | The preview decoder accepted an unflagged IDR from the stream. Check the next submitted frame and its normal warning. |
| `Receiving Wi-Fi packets` but `Wi-Fi data received without H.264 settings` | The viewer accepted video fragments. It needs complete H.264 SPS and PPS parameter sets and picture data. The settings warning can appear three seconds after the first video packet. Restart sharing and reconnect. HEVC clips and `settings\headers` cannot supply Wi-Fi settings. |
| `wifi_packets` rises but `stream_aus` stays flat | Check `wifi_gap_events`, `wifi_duplicates`, `wifi_recovered` and `wifi_rejected` within one attempt. A retransmitted fragment may still leave a picture incomplete. Repeated gaps warrant a check of signal quality and competing traffic. Rejected packets failed validation. A gap event does not count individual lost packets. |
| `stream_aus` advances but `decode_fps` stays at zero | Inspect decoder errors, IDR counts and recovery events. The viewer discards flagged output and withholds preview pictures during warm-up. See [rejoining between keyframes](#tcpv-wifi-preview). |
| The recovery preview appears | Check `provisional` and `synced` in `frames.csv`. The link is supplying video. A moving preview does not confirm that the image or OSD is correct. Raw is unavailable until a real IDR decodes successfully. |
| `Wi-Fi paused` appears during playback | Check the matched pause and resume events. The last picture remains marked through automatic retries. Press **K** to clear it or wait for a fresh picture. If this happens frequently, compare `wifi_gap_events`, `wifi_recovered` and radio samples with `decode_fps` and `shown_fps`. See [Wi-Fi gap handling](#tcpv-wifi-pause). |
| `First picture decoded using Direct GPU` or positive `decode_fps`, but no image | Restore and uncover the window. Compare `shown_fps`, `skipped_total` and the frame rows below. Minimized windows, an occluded swap chain or a busy GPU can prevent an accepted submission. Check the graphics errors above if the viewer exits. |

**3. Confirm presentation.** In `frames.csv` find a row for this attempt with `flip_end_ms` filled in. That row reached a successful `Display.present()` in Diagnostics. A skipped row has blank draw and flip columns. A damaged Wi-Fi surface can be discarded before it ever gets a frame row. Look at the actual window for the warning and moving video. No software timestamp measures when the panel lit up.

This example reads the latest default log. Match the first logged successful submission in each frame session to the `Waiting for` and `Wi-Fi session` events. Use `t_ms` and `flip_end_ms` on the same clock. The second table omits sessions with no successful submission. Inspect the original CSV for skipped rows.

```powershell
$capture = Get-ChildItem -LiteralPath ".\logs" -Directory |
    Sort-Object Name -Descending | Select-Object -First 1
if (-not $capture) { throw "No log folder found" }
Import-Csv -LiteralPath (Join-Path $capture.FullName "events.csv") |
    Format-Table t_ms, event -Wrap
Import-Csv -LiteralPath (Join-Path $capture.FullName "frames.csv") |
    Where-Object { $_.flip_end_ms } |
    Group-Object session |
    ForEach-Object { $_.Group[0] } |
    Format-Table session, id, provisional, synced, first_ms, decoded_ms, flip_end_ms, first_to_flip_ms
```

For a bounded check, close the viewer and run the command below. Keep the window visible in Diagnostics and stay on Wi-Fi for the entire run. The timer includes startup. A duplicate launch can exit quietly before any test runs.

```powershell
& ".\TCP_VS_debug.cmd" --source wifi --seconds 20
```

At the time limit, look for `DJI Wi-Fi frames presented`. A positive count shows accepted Diagnostics submissions in that run. Zero produces `No Wi-Fi pictures presented` with the current status. A zero count alone cannot distinguish a bad route from a decoder or display failure.

**4. Interpret retries.** Before the first video packet, the receiver allows about 5.5 seconds without a valid reply. If replies continue, it posts a reminder after 2.2 seconds and retries after 12 seconds from the first reply. Once video begins, three seconds without any reply produces `No reply`. If control replies continue but video stops, look for `Wi-Fi video stopped for 3 seconds`. Repeated duplicates alone produce `No new Wi-Fi fragments for 3 seconds`. All three conditions trigger a fresh attempt.

If requests for missing sequences rise and video stops, check tail expirations and in-session resumptions. Compare the first and last `flip_end_ms` values with the Wi-Fi link events. The log records source changes. It cannot pinpoint a physical USB disconnection or arming.

If `wifi_packets` keeps climbing, compare duplicate counts, reassembly gaps, IDRs and preview output. Check for late retransmissions before attributing a decoder flag to radio loss. The [retry timers](#tcpv-wifi) distinguish a stalled connection from a receiver waiting for references.

After an ordinary failure the viewer waits about 1.3 seconds and tries again. Use `Wi-Fi session … ended` to find the final counts before the next link starts. Compare counters within a link. A queue reset can change the frame session while the radio link stays up. **K** deliberately releases the connection and waits for **R**. Return from Raw first. **R** alone can preserve a progressing Wi-Fi session. See [the warning checks](#tcpv-12-raw) if the image returns but the warning behaves unexpectedly.

<a id="tcpv-12-usb"></a>

### USB is connected but the viewer cannot reach the goggles

Inspect the Windows interfaces and sockets. These queries leave the video connection alone. Substitute your native address and TCP port if you changed them.

```powershell
Get-NetIPConfiguration

Get-NetTCPConnection -RemoteAddress 192.168.60.2 -RemotePort 9100 -ErrorAction SilentlyContinue |
    Select-Object LocalAddress, LocalPort, RemoteAddress, RemotePort, State, OwningProcess

Get-NetUDPEndpoint -LocalPort 12346 -ErrorAction SilentlyContinue |
    Select-Object LocalAddress, LocalPort, OwningProcess
```

| Observation | Interpretation and next check |
|---|---|
| Remote NDIS adapter with local address `192.168.60.1` | This matches the tested USB network. The Windows interface name can vary. A charging or storage connection alone tells you little about this interface. |
| TCP uses a home-network address | Check the USB data cable, adapter address and route to the goggles before investigating the decoder. |
| `SynSent` | Windows is waiting for a response to the connection request. |
| `Established` | Identify the client. It may be receiving bytes or sitting idle. |
| `FinWait2` or `TimeWait` | A connection is closing or has closed. The entry alone gives little evidence of an active viewer. |
| A UDP endpoint on `12346` | A process has bound the local port. Find its owner. UDP has no TCP-style handshake state. |
| No rows | No matching socket was visible at the instant of the query, or the query suppressed an error. Repeat without `-ErrorAction SilentlyContinue` if unexpected. A healthy native USB viewer with OSD off can have no auxiliary socket. A later fallback attempt can open one. |

Substitute a **current** owning process number. Windows can reuse a number from an old screenshot.

```powershell
Get-CimInstance Win32_Process -Filter "ProcessId=23948" |
    Select-Object ProcessId, Name, ExecutablePath, CommandLine |
    Format-List
```

The graphical process can appear as `TCP Video Streamer.exe`. A console run can appear as `python.exe`. Check the path and command line before closing an identified client normally. **K** releases the viewer's connections and keeps Diagnostics open. **R** requests reconnection. **Q** exits from Diagnostics. After unplugging USB, let the current viewer report the interruption. Reconnect the cable and wait for the adapter to return before retrying. A deliberate K disconnect waits for R.

With all viewers closed, an optional **single active test** briefly makes its own connection. Let it finish before starting the viewer.

```powershell
Test-NetConnection -ComputerName 192.168.60.2 -Port 9100
```

Read `InterfaceAlias`, `SourceAddress` and `TcpTestSucceeded` together. A ping answer with a failed TCP test leaves port 9100 in doubt. Check Visor **Native Video Output**, the configured port and any competing clients. A refusal usually means an active rejection. A timeout means the handshake missed its deadline. This test says nothing about the separate UDP service. Keep the existing USB network driver. Both USB paths depend on the same adapter. Neither requires a Windows Wi-Fi network change.

<a id="tcpv-12-hevc"></a>

### TCP connects but the HEVC picture is missing or looks wrong

For **Custom TCP**, check what the sender does immediately after accepting a client. The viewer opens a TCP connection and reads a continuous, single-layer Annex B HEVC byte stream. A server waiting for an HTTP or RTSP request can accept TCP and then sit silent. A sender delivering H.264, a container or length-prefixed NAL units can keep the receive clock moving without yielding usable HEVC pictures. Check the sender's output format and try a stream with regular headers and random-access pictures. The USB OSD checkbox and automatic USB fallback are both absent in Custom TCP.

For USB, check the persistent status before interpreting a moving picture as proof that HEVC has recovered. A full shared picture can appear while the viewer keeps trying TCP. See [the USB fallback checks](#tcpv-12-fallback).

The two TCP inputs share the connection and HEVC startup code. Some status messages mention the goggles even with a custom sender. In that case apply the checks to your server. Substitute its host and port in the TCP queries above.

| Last observation | What to investigate next |
|---|---|
| `Connected`, then `No video arriving` | The handshake succeeded. For USB, check live video inside the goggles and enable Native Video Output in Visor. For Custom TCP, confirm the server is sending bytes to this client. The idle warning at about six seconds leaves the socket open. About 30 seconds without data ends the attempt. TCP normally waits about three seconds before retrying. The connect attempt itself has a separate three-second deadline. |
| `Mbps` rises but no `Video data received` event appears | The socket is delivering bytes. Verify Annex B start codes and a continuing sequence of pictures. The parser looks ahead for the next boundary. Sending one picture and leaving the socket open can leave that picture buffered. |
| `Video data received` | The Annex B parser emitted an access unit. It may still lack the VPS, SPS and PPS needed to decode it. Watch the next settings message. |
| `Reading video settings` or `Trying saved video settings` | Complete live headers take priority. If they are missing, `Startup.choose` can try compatible saved headers at a random-access picture or after a 750 ms grace period as new units arrive. Check the endpoint and source format. |
| `No saved settings` or `Saved settings did not work` | Keep the viewer running. On a disarmed USB bench, restart the air unit so the viewer sees the initial live headers. With Custom TCP, ask the sender to repeat VPS, SPS and PPS before a fresh random-access picture. Use Reconnect if the screen remains blank. |
| `CHECK IMAGE` or `VERIFY PICTURE` | The native picture has a damage flag or lacks confirmed synchronization. Check `corrupt`, `synced` and later random-access pictures in `frames.csv`. A decoder warning alone cannot establish USB packet loss. |
| `Fell 40 pictures behind` | The compressed queue filled. For HEVC the receiver clears it and waits for a random-access picture with headers. Wi-Fi can restart with the current H.264 headers. Look for `Fresh picture received` and inspect `fifo_frames` and timing samples leading up to the event. |

**Check which settings are missing.** The JSON file controls the chosen connection. The separate `settings\headers` cache stores HEVC parameters keyed by host and port. USB and Custom TCP can therefore find the same cached set when pointed at the same endpoint. If that endpoint now sends a different format, prefer a fresh set of live headers. A compatible project-local `.mkv` or `.hevc` recording can supply candidate settings for a live check. The viewer continues to receive live pictures. See [chapter 5](#tcpv-5) for cache validation.

<a id="tcpv-12-fallback"></a>

### USB shows the shared picture or a high-latency warning

> **Fell back to high-latency UDP stream because the native stream was unavailable.**  
> **Do not use this high-latency stream for fpv flying.**

This warning identifies **automatic USB fallback**. The first successful shared presentation starts a five-second warning. A new shared connection or a new fallback after native recovery starts a new interval. A brief pause followed by `USB fallback resumed on the same connection` keeps the original deadline. After the warning clears, look for `USB UDP fallback` and `HIGH LATENCY` in the title or the strip marked `Native recording only`. The viewer can still be showing the shared stream. Visor Native USB stays selected, and Windows keeps its existing network settings.

| Observation | What to check |
|---|---|
| The USB image changed even though OSD is off | After about two seconds without the preferred native picture, Diagnostics can show a fresh, clean shared picture. With OSD off, `USB fallback requested` means the temporary receiver has started looking for this picture. The goggles may have encoded digits into it. The OSD checkbox controls extraction over native video. It cannot erase pixels in the shared picture. |
| The warning appeared even with TCP connected | An open socket alone cannot deliver a usable native picture. Check the HEVC steps above. With OSD on, persistent hybrid rendering failure can also trigger fallback if clean shared video exists. Inspect the overlay error and native frame activity together. A `USB display retry` message identifies a primary display error. Retries after these rendering failures can be spaced about three seconds apart. |
| No fallback appeared after two seconds | The message `Waiting for native USB or shared UDP` means the viewer is still looking for a usable source. Check for live video in the goggles, **Share Liveview to Mobile Device via Wi-Fi** and **Camera View Recording**. Leave USB connected. No actual recording or PC Wi-Fi change is required. The stock USB path uses PC `192.168.60.1:12346` and goggles `192.168.60.2:9003` over UDP. Restore the window if minimized. Check for `USB fallback display unavailable` and read any accompanying error. If OSD is on, follow the [auxiliary checks](#tcpv-12-osd). |
| Sharing stopped but native video still moves | Healthy native video continues. A missing, damaged or stale auxiliary picture alone never replaces it. If USB itself was unplugged, both paths lost the same adapter. |
| The native picture returned on its own | After a visible USB fallback, **Native/Hybrid mode recovered.** appears for one second. If you missed it, check `events.csv` for `USB fallback ended. Native presentation restored` with logging on. With OSD on, allow the overlay time to return. |
| No recovery message appeared | Check whether a full fallback picture ever appeared. Normal startup, unsuccessful attempts and manual reconnects do not trigger the confirmation. |
| Space will not open Raw | Look for `Raw unavailable during USB fallback` in the status or a `Raw skipped` event. Allow native video to return before trying Raw. An interruption in Raw returns to Diagnostics, where fallback can then become available. |

To capture a transition, press **L** in Diagnostics before the test, leave the viewer visible, and press **L** again after recovery. This example extracts the relevant messages from the latest default capture.

```powershell
$capture = Get-ChildItem -LiteralPath ".\logs" -Directory |
    Sort-Object Name -Descending | Select-Object -First 1
if (-not $capture) { throw "No log folder found" }
Import-Csv -LiteralPath (Join-Path $capture.FullName "events.csv") |
    Where-Object { $_.event -match '^(USB fallback|Video source|Hybrid USB session|Raw )' } |
    Format-Table t_ms, event -Wrap
```

A `USB fallback requested` message alone establishes only an attempt. Look for `USB fallback started` to verify presentation. With OSD off, the temporary receiver can supply the picture while all `osd_` counters stay zero. With OSD on, the viewer uses the existing hybrid connection. Native recording and primary frame logging follow the HEVC path. See [chapter 8B](#tcpv-fallback) for the switching logic and [the clip checks](#tcpv-12-clips) for the consequences.

<a id="tcpv-12-osd"></a>

### Native USB video moves but the OSD is missing

Press **P**, choose **Visor Native USB**, turn **OSD** on and click **Save**. The **I** shortcut changes diagnostic detail. The flight graphics have their own setting. With the default host the PC uses `192.168.60.1:12346` to contact `192.168.60.2:9003` over UDP. Both streams use the USB network. The goggles' **Share Liveview to Mobile Device via Wi-Fi** setting makes the shared stream available on the tested setup. Enable **Camera View Recording** too. You can leave PC Wi-Fi alone and no actual recording is required. If the source is **DJI Standard Wi-Fi**, the goggles control the graphics in the shared picture.

**If the digits vanish after a resize**, release the mouse button and watch the native picture. Drawing can pause while dragging. When you release the mouse button, the viewer can try a fresh pending native picture before showing the waiting screen or USB fallback. A change of size by itself keeps a valid mask for the same fresh shared picture. The viewer can extract the next set of symbols with a single new native reference. A missing or old shared picture leaves the camera visible without symbols.

**If the icon looks different from the goggles**, use a disarmed bench test. Compare the goggles with a full shared picture in DJI Standard Wi-Fi, then compare that picture with hybrid USB. Keep the same instrument page and scene. A symbol that the goggles omit from Liveview cannot be recovered by changing extraction thresholds. The two shared feeds can also differ. If USB fallback is already visible, it shows the full wired shared image and is a useful comparison.

With hybrid OSD on, check a colored icon, dark strokes on a light panel and a highlighted item. Test a still view first, then moving detail. Widen and narrow the window to check the side bars. Save a viewer screenshot alongside the diagnostic log. A native USB recording contains the original camera stream and cannot show which graphics were drawn.

Read the Diagnostics title and strip. Press **L**, capture several seconds of steady video, then press **L** again. Follow the `Hybrid USB session` events in `events.csv` alongside `seconds.csv`. The logger samples the auxiliary status about once a second, so a brief message can disappear between samples. Compare `osd_packets` and the other `osd_` counters within one `osd_session`. Its number can change while the native TCP session stays the same. The `wifi_` fields belong to DJI Standard Wi-Fi.

| Last evidence | Next check |
|---|---|
| `UDP 12346 unavailable` or a warning about `192.168.60.1` | Use the socket queries above. Check the local address and whether another process owns the port. A local bind failure can occur before the first request leaves the PC. |
| `No reply` | Check USB and Share Liveview. The worker retries after about 5.5 seconds without a reply. A working TCP picture proves only the primary service is responding. |
| `Goggles replied`, then `No video` | Check live camera output and both sharing settings. If replies continue but no video packet has arrived, the initial video timeout is about 12 seconds. |
| `osd_packets` increases but no decoded pictures appear | Look for a message about missing H.264 settings. Inspect `osd_gap_events` and `osd_recovered`. A retransmitted fragment can arrive without completing a picture. `osd_rejected` counts invalid packets. The rejected count in the hybrid event concerns decoding. |
| `Native only / Waiting for clean OSD` | Check that OSD is enabled in Visor Native USB. The viewer needs an eligible shared picture aged at most 120 ms. It labels any provisional graphics separately. A working feed retries after one second without another publication. See [startup and recovery](#tcpv-hybrid) for the initial acquisition deadlines. |
| `USB OSD waiting for a keyframe.` | Parsed H.264 pictures are arriving without an initial clean picture or keyframe. Leave the viewer connected. It can wait 30 seconds for a refresh while input continues. A recently published preview can extend that wait. Native playback continues. Check `session inputs`, `IDRs` and the USB OSD events. |
| `USB OSD / Unverified` | The two auxiliary decoders agree, but the readings can be wrong. Compare with the goggles. A warning can stay on indefinitely while the stream supplies no clean refresh. Check `unverified OSD publications` and the [comparison events](#tcpv-usb-event). |
| `Check image / USB OSD unverified` | Both sources need checking. Use `synced` and `corrupt` in `frames.csv` for the native picture and `preview draws` and `on flagged native` in [hybrid events](#tcpv-usb-event) for the overlay. Use the goggles for flight. |
| Unverified publications increase without visible symbols | Compare [publication, display preparation and submission](#tcpv-usb-event). Both images need to be fresh. Leave Raw and enlarge the window to fit the entire warning. |
| `Restarting OSD comparison after gap or header change.` | A discontinuity has invalidated the two reference histories. Check `osd_gap_events` and `osd_rejected` within this USB session. Repeated gaps can prevent a [fresh comparison](#tcpv-usb-preview) from finishing. Native video remains independent. |
| `Reconnecting USB OSD. No clean picture.` | The auxiliary worker has requested a new UDP session. A short message may disappear before the next log sample. Check `automatic OSD rejoins` in the next `Hybrid USB session` event. Repeated increases point to a feed that cannot sustain fresh output. |
| `OSD unavailable / Native only` | Read the error in the title. The display can retry a transient renderer error after 500 ms with a fresh shared picture. For `Hybrid requires the matching bundled GPU component`, restore the original `_app\native\videogpu.dll`. For a shader error, check `overlay.hlsl` and record the compiler message. Persistent hybrid rendering failure can lead to the full shared picture if the auxiliary feed remains usable. See [chapter 13](#tcpv-13) before rebuilding. |
| `OSD feed live` but missing digits, outlines or stray marks | Compare the same symbol in the goggles. Check that GPU updates and draws advance. A composite pass can still have an empty mask. Look at static and moving scenes for differences in alignment, motion and contrast. See [chapter 8A](#tcpv-hybrid). |

For a controlled retry, save OSD off and then on again **without changing the source, endpoint or receive buffer**. With healthy native video, this resets the overlay while preserving the primary connection and an active recording. **R** requests a reconnect on both paths. If the display changes to the entire shared image, check [USB fallback](#tcpv-12-fallback) before investigating extraction. Check important digits against the goggles. Extracted symbols can lag, disappear or be wrong.

<a id="tcpv-12-raw"></a>

### Raw mode and the two five-second warnings

| Symptom | Next check |
|---|---|
| The warning mentions a high-latency UDP stream | Check the [USB fallback status](#tcpv-12-fallback). The five-second USB warning is specific to Diagnostics. The following three rows concern the separate Wi-Fi warning. |
| No Wi-Fi warning while connecting or waiting for H.264 | Check the title for **DJI Standard Wi-Fi**. The first successful non-provisional presentation on a new Wi-Fi link starts the five-second interval. Failed attempts leave the timer unstarted. The first normal picture carries the warning even if setup took much longer than five seconds. Custom TCP shows neither warning. |
| The shortcut strip vanishes or the warning carries into Raw | During the interval the warning replaces the regular strip. **I** cannot hide it. Diagnostics and Raw share the remaining time. Switching to Raw two seconds after the first successful presentation leaves about three seconds. The next successful non-provisional picture after expiry carries the normal strip in Diagnostics or no strip in Raw. |
| The unverified Wi-Fi preview warning stays on screen | It remains visible while the preview is provisional. An unflagged IDR from the goggles releases the restriction. |
| The warning repeats, or a new frame session produces no warning | A new Wi-Fi link starts a fresh interval on its first successful non-provisional presentation, including after **K** followed by **R**, automatic reconnect or a receiver rebuild. A Wi-Fi retry that preserves the link keeps its current timer. A decoder reset on the same link can advance `session` without restarting the warning. Compare the Wi-Fi end events and the `Video source` events. See [chapter 7](#tcpv-warning). |
| Space gives a reason in Diagnostics | Check the `Raw skipped` event. `raw_blocker` requires a connected current session, no pending cut, reset or overload wait and an accepted picture no more than 120 ms old by its local arrival stamp. A fresh flagged **native** USB picture can enter Raw. A fallback picture cannot. Custom TCP and Wi-Fi require an unflagged picture. Wi-Fi also blocks a provisional preview and discards flagged surfaces in Diagnostics. |
| `Raw paused  /  Reconnect first` | Press **R** to reconnect and wait for a fresh picture before pressing **Space**. |
| Raw goes blank or returns to Diagnostics | Check `Raw paused` and the reason. Raw attempts to blank a picture after its 120 ms freshness limit or on a reported decoding issue. A session change, lost connection or overload can end Raw immediately. Otherwise the recovery deadline starts about 800 ms after entry and moves to 800 ms after each accepted picture's local arrival stamp. See whether new Diagnostics submissions resume before pressing **R**. |
| K, R or the recording key seems unresponsive | **Space** returns from Raw to Diagnostics. **P** returns and opens Properties. Use disconnect, reconnect, recording and logging in Diagnostics. Wait for the disconnected status after **K** before pressing **R**. |
| A long interval is missing from `frames.csv` | Check `Raw entered` and `Raw ended` or `Raw paused` in `events.csv`. Raw omits per-picture diagnostic timing. Also check for `USB fallback` events. Fallback shows no shared frame rows. The distance between the Raw events measures time in Raw. You cannot infer how long the image was frozen from that gap. |

<a id="tcpv-12-clips"></a>

### Clips and logs

| Symptom | Next check |
|---|---|
| No recording or a blank start | **V** requests recording in Diagnostics. Wait for headers and record across a key picture. Check `recordings` and the save event. An ordinary clip is `.mkv`. If the writer cannot identify the video format, it can save `.hevc` or `.h264` elementary video without timing. See [chapter 9](#tcpv-9). |
| The saved picture differs from the USB fallback display, or no file appeared | `Native REC requested` refers to a request for HEVC. The shared USB picture never enters the recorder. With eligible native HEVC, recording can continue even if hybrid rendering fails. Without eligible HEVC, a request can remain pending while the display moves. Check the native session and any `USB fallback` events first. |
| Missing graphics or a different crop in a clip | Both TCP modes record primary HEVC. Wi-Fi records the shared H.264 picture with any graphics already in it. The USB overlay, viewer text, lens and edge correction, zoom, crops and the color LUT apply only at display time. |
| Multiple files or recording stops | Look for a receiver change or a new frame session. The next recordable session starts another file if recording is still active. **K** and entry to Raw stop the recording request. After returning to Diagnostics with a live connection, use **V** to start again. Check disk space, access and writer backlog if a failure appears. |
| No log appears | Logging starts off. Start and stop with L in Diagnostics. Check the writable `logs` folder beside the executable, or the project-local `--logs` destination. A fatal startup error still goes to the default `logs\last-error.txt` when possible. |

### Where is the buffer?

| Place a picture can wait | Evidence in a Diagnostics capture | What remains unknown |
|---|---|---|
| Camera, transmitter, goggles or sender | An external LED measurement and controlled comparisons | The viewer has no synchronized upstream timestamp. |
| Windows receive buffer | `rcvbuf_B` for capacity and, on TCP, `unread_B` for sampled bytes waiting. On Wi-Fi check `Wi-Fi timing` in `events.csv` for post-read bytes and the socket wait bound | Age of the oldest queued picture |
| Reassembly and parsing | `last_ms - first_ms` and `boundary_ms - last_ms`. Check Wi-Fi gaps and recovered fragments alongside these times. | Time spent upstream before the reads |
| Compressed queue and packet preparation | `fifo_frames` and `submit_ms - boundary_ms` | Queue depth between samples |
| Decoder | `decoded_ms - submit_ms` | Exact GPU execution time separate from input or thread waits |
| Ready texture and main window | `draw_start_ms - decoded_ms` and skipped rows | Reason for every skip |
| Drawing and submission | `flip_start_ms - draw_start_ms` and `flip_end_ms - flip_start_ms` | When the GPU finished and a monitor pixel changed |
| Auxiliary feed | Hybrid event age, rejections, updates and draws | Age of the original telemetry value |
| Recording and archive jobs | Recording notices and file completion | Effect on scheduling without a controlled comparison |

Use **observed unread TCP bytes** for an estimate. At 56 Mb/s, 700,000 waiting bytes represent about 100 ms at the average rate, from `8 × 700000 / 56000000` seconds. At 17 Mb/s the same count represents about 329 ms. Wi-Fi reports `unread_B` as `-1`, in the frame and seconds tables. The Wi-Fi timing events separately report the sampled peak and the upper bound for covered reads. Its arrival interval can include time spent waiting for fragments. The configured capacity alone cannot give this estimate. Bursts, keyframes and changing bitrates limit its accuracy.

### Find rare pauses

A picture can pass through the viewer in 3 ms after 35 ms with no new image. A histogram of processing times would miss the pause. This example checks the time **between successful submissions** in the latest default log. Stop logging, then paste the entire block into PowerShell.

```powershell
@'
import csv
from pathlib import Path

files = sorted(Path("logs").glob("*/frames.csv"))
if not files:
    raise SystemExit("No frames.csv found")
path = files[-1]
print(path)
with path.open(encoding="utf-8", newline="") as source:
    rows = [r for r in csv.DictReader(source) if r["flip_end_ms"]]

rows.sort(key=lambda r: float(r["flip_end_ms"]))
for a, b in zip(rows, rows[1:]):
    if a["session"] != b["session"]:
        continue
    gap = float(b["flip_end_ms"]) - float(a["flip_end_ms"])
    if gap >= 25:
        reads = float(b["first_ms"]) - float(a["first_ms"])
        print("session", b["session"], "ids", a["id"], b["id"],
              "at ms", b["flip_end_ms"], "gap ms", round(gap, 3),
              "reads ms", round(reads, 3), "local ms",
              a["first_to_flip_ms"], b["first_to_flip_ms"])
'@ | & ".\_app\runtime\python.exe" -I -B -
```

**Check the source cadence first.** At 30 fps, even perfectly regular input produces intervals of 33.3 ms. The 25 ms threshold is useful for a faster source. To focus on a particular band, change the condition to `if 25 <= gap <= 40:`. Keep the wider test when looking for larger stalls.

**Historical example from a simulated 2.9 beta TCP session.** This pair from the earlier [chapter 10](#tcpv-10) capture illustrates the calculation. It supplies no 3.0.3 Wi-Fi latency measurement.

```text
session 1 ids 35 36 at ms 403.694 gap ms 48.932 reads ms 14.811 local ms 16.967 51.087
```

The first-slice reads were 14.811 ms apart. Picture 36 spent 51.087 ms in the viewer, compared with 16.967 ms for picture 35. Their difference adds 34.120 ms to the read spacing. The sum agrees with the submission gap to within 0.001 ms of CSV rounding.

Look inside row 36. Drawing started at 354.789 ms and presentation began at 403.615 ms. That puts **48.826 ms** between those two calls. The presentation call itself returned at 403.694 ms, just **0.079 ms** later. Start investigating the drawing interval, including any time the thread was descheduled. These timestamps cannot identify a particular shader or measure light from the panel.

This pair occurred during startup. For steady-state tests, inspect nearby skipped rows and events, exclude reconnects, Raw transitions, USB fallback, resizing and other deliberate changes, and repeat under matched conditions. See [chapter 10](#tcpv-10) for an external measurement.

[Contents](#tcpv-contents)  ·  [Next — 13. Changing the code and rebuilding the native component](#tcpv-13)

<a id="tcpv-13"></a>

## 13. Changing the code and rebuilding the native component

### Choose the smallest change

Make a second copy of build `3.0.3` in a new, writable directory. Keep the original for comparison and rollback. The **release root** is the `TCP Video Streamer 3.0.3` folder containing `TCP Video Streamer.exe`, `TCP_VS_debug.cmd`, `_app`, `LUTs`, `quickstart.md` and `programmers_guide.md`. Start PowerShell there. Keep the viewer closed when replacing files.

| What you edit | What to do next |
|---|---|
| A Python module in `_app` | Check its syntax. A fresh process imports the edited source. |
| `LUTs\*.cube` | Reopen Image settings to rescan files and invalidate failed or changed tables. Choose the intended file, check the preview, then switch Color LUT off to compare. |
| `_app\native\overlay.hlsl` or `_app\native\framing.hlsl` | Restart to clear the in-memory programs. Test hybrid OSD for the first file. For the second, enable a nonzero adjustment in Diagnostics. Refresh the corresponding precompiled bundle before packaging. |
| `_app\theme.py` | Restart the viewer. Check both Properties pages, the waiting screen and the shortcut strip. Verify that errors and warnings remain legible. |
| `_app\native\dragon.png` or `viewer.png` | Restart to reload the PNGs. Check the waiting screen at different sizes and the icons on both windows. |
| `_app\native\Launcher.cs` or its embedded `viewer.ico` | Rebuild the Windows EXE with the .NET Framework C# compiler. |
| `_app\native\bridge.cpp` or `renderer.cpp` | Rebuild `videogpu.dll`. Check the Python interface, the memory layouts used by both GPU effects and the binary fingerprint before release. |

Both launchers start `_app\main.py`. If the CMD works and the EXE fails, start with the C# launcher. If only one source fails, identify the transport and decoder in the table below. The USB overlay initializes later, when the viewer prepares a frame.

| Selected source | Primary picture sent to the GPU decoder | Additional work |
|---|---|---|
| Visor Native USB | TCP HEVC from `receiver.py` and `hevc.py` | With OSD on, `liveview.py` receives a second stream over USB. `auxiliary.py` decodes H.264 in software and the GPU extracts graphics. |
| DJI Standard Wi-Fi | UDP H.264 from `wifi_liveview.py` and the shared parser in `liveview.py` | Any OSD in the goggles’ shared picture is already part of the video. The viewer adds a temporary latency warning or a persistent recovery preview warning. |
| Custom TCP | TCP HEVC from `receiver.py` and `hevc.py` | Uses its own saved connection settings. Header files are keyed by host and port. |

USB also has a display fallback. If native presentation or hybrid rendering fails, Diagnostics can show the full shared H.264 picture through `usb_fallback.py` and `udp_picture.py`. This can happen with OSD on or off. The selected source stays USB and the recorder continues to take its input from TCP. See [chapter 8B](#tcpv-fallback).

Image adjustments are shared across the three sources. The Diagnostics view uses `framing.py` and `native/framing.hlsl` for the primary picture. The USB fallback draws in software. Test both paths when changing the geometry, color mapping or effect switches. Raw always bypasses the adjustments and the recorder still receives the original compressed video.

### A reversible change you can see

Change the shortcut lettering from gold to light blue in the disposable copy. The active logging label and Properties controls share the same accent. Predict which of the two temporary messages will change, then check both alongside the shortcut strip.

**1. Measure the unedited strip.** Run the following from the disposable release root. It renders three versions of the shortcut strip, one USB recovery message and one Wi-Fi warning in memory. It opens no window, starts no receiver and creates no recording. The short digests make it easy to compare image bytes between runs on the same machine.

```powershell
@'
import hashlib
import pygame as pg
import diagnostic_strip as strip
from preferences import ACTIONS, default_keys

keys = default_keys()
bindings = tuple(keys[name] for name in ACTIONS)
pg.font.init()
try:
    for logging, recording in [(False, False), (True, False), (False, True)]:
        pixels, w, h = strip.badge("", False, 640, logging, recording, bindings)
        assert (w, h, len(pixels)) == (640, 36, 640 * 36 * 4)
        print(strip.ACCENT, logging, recording, hashlib.sha256(pixels).hexdigest()[:16])
    for label, draw in [("USB recovery", strip.recovery_badge), ("Wi-Fi warning", strip.wifi_badge)]:
        pixels, w, h = draw()
        assert 0 < w <= 480 and h == 52 and len(pixels) == w * h * 4
        print(label, hashlib.sha256(pixels).hexdigest()[:16])
finally:
    pg.font.quit()
'@ | & ".\_app\runtime\python.exe" -I -B -
```

**2. Edit one line.** In `_app\theme.py` find `ACCENT = "#f5c66f"`. The pairs of hexadecimal digits give the red, green and blue components. Replace it with the following line and save.

```python
ACCENT = "#90D5FF"
```

**3. Predict and check.** Repeat step 1. The first three digests should change because every shortcut strip contains key names. The fourth should change because `recovery_badge()` uses `ACCENT` for its six-pixel stripe. The fifth should stay the same because `wifi_badge()` uses `TEXT`, `WARNING` and `DANGER`. The columns after the color represent logging, recording and the digest. If the color stays the same, check the working directory and the file you edited. The numbers depend on the font and rendering library, so compare runs from the same copy.

**4. Trace the edit.** `diagnostic_strip.py` imports `ACCENT` from `theme.py`. In `_keys`, `_ink(bold, key, ACCENT)` colors the key itself. The active logging label follows that color. The active recording label stays red. `badge` packages the result as BGRA bytes. An empty status label leaves a 36-pixel-high shortcut strip. A nonempty status label adds another 16 pixels. The native code receives these pixels and dimensions. It never needs the Python constant’s name.

The in-memory check exercises the strip generator only. For an optional visual check during a disarmed bench session, look for light blue shortcut lettering in Diagnostics. Raw hides the shortcuts. The Wi-Fi warning and USB recovery message can each appear in either mode.

**5. Undo.** Restore `ACCENT = "#f5c66f"` and rerun step 1. All five digests should match the baseline. Each run starts a new interpreter, which clears the `_keys`, `recovery_badge` and `wifi_badge` caches.

### Changing a shortcut

For a personal binding, press **P**, select **Details**, press **H** and save. If a key is already in use, the Properties editor swaps the two bindings. For a new *factory default*, edit the `"details"` entry in `preferences.ACTIONS`. For example, changing `("Details", "I")` to `("Details", "H")` assigns H on a fresh installation. First check that the new default is unique.

Trace the difference between a default and a saved choice. `default_keys()` constructs the starting map. `Preferences.load()` can supply a complete saved map from `settings/preferences.json`. `gpu_view.run_gpu` builds the event lookup from the effective map, and `gpu_view.bindings_for` passes the names in action order to the shortcut strip. A private copy with saved bindings may keep showing I even after you changed the default. Test with a fresh extraction to leave the operator’s settings intact.

### Read across file boundaries

Search for a visible phrase, then follow the value that decides when it appears. These read-only commands locate the logging control and the native draw and presentation calls.

```powershell
Select-String -Path .\_app\*.py -SimpleMatch -Pattern 'Logging off','log.toggle','def toggle'
Select-String -Path .\_app\native\*.cpp -SimpleMatch -Pattern 'ft_prepare','ft_draw','ft_show','ft_present'
```

For a syntax check, compile the top-level modules in memory without importing the viewer. The clean build has 23 of these files. A typo in an attribute can still pass this test because the attribute is looked up when the program runs.

```powershell
@'
from pathlib import Path
files = sorted(Path("_app").glob("*.py"))
for path in files:
    compile(path.read_bytes(), str(path), "exec")
print("Syntax OK for", len(files), "files")
'@ | & ".\_app\runtime\python.exe" -I -B -
```

| Proposed change | Start here | Check the coupled behavior |
|---|---|---|
| Change a connection default | `preferences.DEFAULTS`, `Preferences`, `migrate` and `main.options` | Test a clean extraction, a saved profile and a command-line override. Check the active USB defaults in the dataclass as well as the profile table. |
| Change source switching | `preferences.set_source_flags` and `gpu_view.reconfigure` | Retain the saved USB checkbox while moving through Wi-Fi and Custom TCP. Recreate the receiver on a source, endpoint or buffer change. Preserve the active log and split an active recording. |
| Change USB OSD switching | `gpu_view.reconfigure`, `Receiver.toggle_overlay`, `Display.reset_overlay` | An OSD-only change preserves the primary socket, decoder, log and recording. Release a temporary UDP reader before enabling hybrid, so the readers never compete for the same local port. |
| Change Liveview packet handling | `liveview.Session.receive`, `Window`, `Reorder` and `AVC` | Test both UDP clients with a missing fragment, a retransmission, a duplicate and a sequence wrap. Keep their handshake, socket and periodic acknowledgment differences. |
| Change the Wi-Fi warning | `gpu_view.WifiWarning` and `diagnostic_strip.wifi_badge` | Start the five seconds on the first accepted non-provisional presentation of each Wi-Fi connection. Carry the remaining time into Raw and back. A skipped submission must leave the timer untouched. Keep the provisional warning visible while previewing unverified pictures. |
| Change the USB recovery message | `UsbFallback.recovering`, `native_ok` and `diagnostic_strip.recovery_badge` | Show it only after an actual USB fallback picture. Test failed submissions, the first accepted return frame, the one-second deadline and an immediate round trip through Raw. |
| Change the provisional USB overlay | `usb_recovery.PairRecovery`, `Auxiliary.fetch_preview` and `Display.prepare` | Keep the preview, its mask and warning separate from the clean snapshot. Check the combined warning, both 120 ms limits, Raw, fallback, recording and **I** with a preview active. |
| Change picture expiry | `gpu_view.WifiHold`, `gpu_view.STALE`, `raw_blocker`, `play_raw` and `Auxiliary.fetch` | Raw and the USB auxiliary feed each use a 120 ms limit. The provisional overlay also checks native age before preparation. Check the hybrid and fallback paths when the shared picture expires. Test the Wi-Fi Diagnostics 350 ms admission limit and both pause label clocks. Exercise a long outage, restart, resize, recovery and explicit disconnect. |
| Add a timing field | `receiver.Stamp`, `telemetry.HEADERS`, `Log.frame` | Keep row order, units and `report.py` consistent. Check skipped submissions and Raw. Keep USB fallback software draws out of the primary GPU frame statistics. |
| Change recording timestamps | `recorder._Clip` and `Recorder.feed` | Check both HEVC and H.264. Play back the final packet of each clip, switch sources mid-recording and check the `.hevc` and `.h264` fallback paths. |
| Change video fit | `renderer.cpp`, especially `fit` | Verify the native rectangle used by both `overlay.py` and `framing.py`. Include wide, square and narrow windows. |
| Change hybrid resize behavior | `gpu_native.diagnostics_events`, `Receiver.fresh_pending`, `gpu_view.run_gpu` and `overlay.Pipeline.apply` | After a long drag give a fresh pending picture just one attempt before fallback. Check a fresh repeated timestamp across changes of fitted size in `Pipeline.resize_history`. On the next shared picture compare only populated slices. Remove the feed and confirm that expired graphics disappear. |
| Change the adjustment controls | `preferences.Framing`, `FRAMING_LIMITS` and `Properties.draw_image` | Check typed and dragged values, all switches, file selection, cancel, save and restart. Switching off the master must preserve the individual switches, numbers and filename. |
| Change color handling | `color_lut.py`, `framing.py`, `native/framing.hlsl` and `udp_picture.py` | Verify an identity cube, a table that changes channels, both included tables, missing files and a disabled table. Compare the camera, extracted graphics and warning colors separately. |
| Change the image geometry | `Framing.coefficients`, `framing.layout`, `Framer.apply`, `native/framing.hlsl` and `udp_picture.draw_udp` | Compare the two display paths. Check asymmetric crops, a 4:3 picture with 12.5% removed at each side, both signs of each correction, the corner limit and the Raw bypass. |
| Change a native picture field | `Picture` in `bridge.cpp` and `gpu_native.py`, plus `ft_get` | Field order, widths, alignment, error handling and who releases the returned frame. |

### Check a change to the image controls

Trace a slider from `Properties.slide` through `adjust` to the immutable `Framing` value. `enabled` is the master switch. `active` checks whether any enabled effect requires processing. Disabled groups retain their stored values. The dataclass appends its new fields after the old ones so existing positional calls still work. Use keyword arguments such as `Framing(edge=25, enabled=True)` for new code. Test a saved nonzero adjustment with the switch off, then turn it on again. The numbers should survive the change. Load an earlier file without `edge` and check that its existing adjustments and switch survive with Edge correction at zero. When modifying the JSON schema, test both save paths. **Save** uses `Preferences.save` for the entire draft. Closing Properties with its **X** or exiting the viewer with edited image values uses `save_framing` for the image settings alone. Confirm that a temporary command-line host override is absent from that second write. **Cancel** discards the preview.

For a numerical test, call `framing.layout` with a 1440 by 1080 image, a 900 by 900 window and `Framing(left=12.5, right=12.5, enabled=True)` from `preferences`. The result should be `(180, 0, 1080, 1080, 0, 0, 900, 900)`. The first four numbers select the visible source rectangle in the corrected image. The last four place it on the display. Change the crops to 25% left and 0% right. Only the first coordinate should change, from 180 to 360. This catches code that accidentally recenters an asymmetric crop.

`Pipeline.apply` copies the camera picture into the hybrid history before adjusting the live view. Keep that order. The extracted mask is drawn after the adjustment, so display changes leave the reference frames and the positions of the hybrid instruments alone. In a shared Wi-Fi or USB fallback picture, the goggles have already drawn their instruments into the video. Cropping can remove them. Check the viewer's warning independently at high zoom.

### Trace a change across both UDP clients

Start at `Receiver.source`. With Wi-Fi selected, it delegates to `wifi_liveview.stream` before constructing the HEVC cache. A fresh `wifi_liveview.Session` goes into `r.radio` on each connection. USB hybrid starts a separate `Auxiliary` whose `link` uses the base `liveview.Session`. Both clients share the code that validates fragments and rebuilds H.264 pictures. A fix in `Reorder.drain` can affect both.

| Detail | Wi-Fi primary | USB auxiliary |
|---|---|---|
| Initial message parameters | `wifi_liveview.INIT` | `liveview.INIT` |
| Remote UDP port | Selected profile, default 9003 | `preferences.OSD_PORT`, fixed at 9003 |
| Local socket | `wifi_adapter.bind_wifi` pins the matching wireless interface and its IPv4 address. Windows assigns a temporary port. | Binds UDP 12346. For the stock goggles address it also selects local address `192.168.60.1`. |
| Incomplete unit blocking a complete successor | Allow 100 ms during acquisition, then 50 ms from the successor's first fragment | Normally allow 22 ms from the successor's first fragment |
| Periodic acknowledgment when no immediate type was requested | Type 4 | Type 6 |
| Counters sampled in `Log.update` | `r.radio` supplies the `wifi_` columns | `r.aux.link` supplies the transport counters in the `osd_` columns while hybrid is enabled. A temporary fallback reader is separate. |

A decoder restart after queue overflow can advance `r.session` on an existing Wi-Fi connection. Key the warning to the connection object, as `WifiWarning.presented` does. A test that watches only the session number could repeat the warning on a decoder restart. In `seconds.csv`, packet counts are cumulative for each connection. Compare successive samples from the same link and check `events.csv` for reconnects. Adding every row would count the same packets many times.

### Check recovery before changing a retry timer

Use a simulated feed to separate a connection loss from a decoder failure. For example, make a test decoder reject three consecutive USB video packets while the source continues to provide HEVC. Follow the recording request through `Receiver.push` and the failed packets through `Receiver._decode`. The recording queue gets compressed data before the decoder sees it. A decoder error alone should leave the TCP session and active clip intact.

| Code path | Behavior to preserve |
|---|---|
| `Receiver._decode` and its nested `retry_usb` | A single packet `ValueError` can clear on the next successful decode. Three consecutive rejections or a handled hardware failure trigger a USB decoder reset. The worker drains input and waits at least one second for another picture with headers before recreating the decoder. |
| `Auxiliary.check_video` and `liveview.run_link` | Test a silent decoder input after four seconds and one second of loss after a clean publication. Join a predicted stream, deliver an IDR at five seconds and verify prompt recovery on the same UDP connection. Check the 30-second limit both with and without a recent preview, the 250 ms first-IDR allowance and the 120 ms display limit. A manual disconnect must stay disconnected. |
| `UsbFallback.poll` | After a two-second grace period, borrow the existing hybrid feed or open one temporary USB reader. Present only a fresh shared picture. The first successful draw on a new fallback connection starts a five-second warning. |
| `Display.overlay_failed` and `Display.prepare` | Allow a retry after 500 ms when the auxiliary picture is fresh. Verify that repeated errors cannot force a renderer rebuild on every native picture. |
| `gpu_view.run_gpu` and `UsbFallback.hybrid_failed` | A USB display exception schedules another attempt after three seconds. While fallback is active, space out failed hybrid retries too. If the shared picture expires, clear the hybrid retry delay so a working native image can return immediately. |
| `UsbFallback.native_ok` | Restore native display after an accepted presentation with no hybrid error. If the viewer displayed a fallback picture, set `recovered_until` once to the time of acceptance plus `RECOVERY`. Close any temporary reader and leave the hybrid reader under the receiver’s control. |

The viewer loads the native API during startup, before it creates the fallback controller. A missing or incompatible DLL can still prevent the viewer from starting. For an active log, check the USB fallback events in `events.csv` alongside the recording messages. `Summary.txt` includes up to twelve recent USB fallback events. The software display may be moving even when the native presentation count is flat.

Use breakpoints first with recorded input or synthetic data. A paused receiver can build a queue while the source keeps transmitting. Repeat timing measurements without debugger pauses, per-frame prints or other added work.

### Rebuild the GUI launcher

The current executable is a 64-bit .NET Framework 4.x Windows program. The compiler embeds the gold dragon from `native/viewer.ico` in the EXE. The ICO contains transparent 32-bit PNGs at 16, 20, 24, 32, 40, 48, 64, 96, 128 and 256 pixels square. At launch, `Launcher.cs` locates the private Python runtime relative to the executable, enters `Py_Main` and handles startup failures. The Python debug CMD invokes the interpreter directly. The viewer and Properties windows load `native/viewer.png` through pygame. Keep that file identical to the 128-pixel entry in the ICO. Keep the full-resolution transparent dragon in `native/dragon.png` for the waiting screen. Rebuild the launcher after changing the ICO. Updating either external PNG only requires restarting the viewer.

Use a disposable copy with the viewer closed. The following commands **replace the executable in that copy**. They require the Framework C# compiler at the indicated path. The `/out:` argument puts the result back beside `_app`. Run from the release root.

```powershell
Push-Location -LiteralPath .\_app\native
try {
    $compiler = "$env:windir\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
    if (-not (Test-Path -LiteralPath $compiler)) { throw "C# compiler unavailable" }
    & $compiler /nologo /target:winexe /platform:x64 /optimize+ '/out:..\..\TCP Video Streamer.exe' /win32icon:viewer.ico Launcher.cs
    if ($LASTEXITCODE -ne 0) { throw "Launcher build failed" }
} finally {
    Pop-Location
}
(Get-Item -LiteralPath ".\TCP Video Streamer.exe").VersionInfo.FileVersion
```

The launcher uses `3.0.3` for the file, assembly and product versions. The .NET assembly identity adds a trailing zero for the revision. For a release change, check the assembly attributes and `_app\paths.py` together. Keep the early duplicate-launch guard and quiet failure path. Where the folder is writable, the launcher records startup errors in `logs\last-error.txt`. Leave reconnect status in the viewer.

### Read the C++ bridge before rebuilding it

An **application binary interface** (ABI) defines how compiled code and its caller agree about arguments, results and memory layout. Two source files can compile successfully while disagreeing about an ABI. Such a mismatch can make a harmless-looking field access read the wrong address.

| C++ expression | Meaning at this boundary |
|---|---|
| `extern "C"` | Gives the bridge functions C language linkage so Python can locate the exported names. |
| `void **decoder` | The caller provides the address of a slot where `ft_new` writes a decoder handle. |
| `AVFrame *f` and `f->width` | The variable holds an address. The arrow accesses a field through that address. |
| `T *&p` in `release` | A reference lets the helper release the object and clear the caller’s pointer. |
| `Temp<T>` and `~Temp()` | The destructor releases a temporary interface reference when execution leaves the scope. |
| `Guard` | The constructor takes the FFmpeg device lock and the destructor releases it, including on an early return. |
| `HRESULT` and `FAILED` | Windows graphics operations return status codes. The caller can turn a failed code into an explanatory message. |

As a worked example, follow `gpu_native.Decoder.__init__` through `API.call("new", ...)` and the declaration in `API.__init__` to `ft_new(void **decoder, int avc, char *err, int n)`. The second argument selects HEVC for zero and H.264 for nonzero. Trace it back to `self.native_decoder(avc=self.wifi)` in `Receiver._decode`. USB with OSD keeps its primary decoder on HEVC. `API.call` supplies the final error buffer and its size. An older bridge with a different signature can treat the selector as an address. Preserve the entire calling convention when changing any one part.

### Rebuild the GPU bridge on Windows x64

Use the recipe in `_app\native\BUILD.txt`. The release used MinGW-w64 GCC 8.3.0 x64 and FFmpeg 8.0 headers. Only developers rebuilding the DLL need these tools. The Windows viewer uses the FFmpeg libraries packaged with PyAV 16.1.0.

1. Prepare the FFmpeg 8.0 header tree at `_app\native\tools\ffmpeg-8.0` in the disposable copy. The build notes give the reference source archive’s SHA-256. The generated `libavutil/avconfig.h` must define `AV_HAVE_BIGENDIAN` as 0 and `AV_HAVE_FAST_UNALIGNED` as 1.
2. Check the compiler target and include path. Build with both C++ translation units. Leave `FT_TEST_SOFTWARE` undefined. That switch excludes the display entry points for decoder-only checks.
3. Inspect the imported libraries. The bridge binds the FFmpeg libraries dynamically. Its direct dependencies should be Windows system libraries. A dependency on a separate MinGW runtime would break portability.

These commands **replace the GPU bridge in the disposable copy**. Run them from the release root with the viewer closed. The inspection step uses the MinGW tool `objdump`.

```powershell
Push-Location -LiteralPath .\_app\native
try {
    $target = & g++ -dumpmachine
    if ($LASTEXITCODE -ne 0 -or $target -notmatch "^x86_64-.*mingw") { throw "Expected a MinGW-w64 x64 compiler" }
    & g++ -std=c++17 -O2 -shared -s -fno-rtti -fno-exceptions -static-libgcc -static-libstdc++ -Itools/ffmpeg-8.0 bridge.cpp renderer.cpp -luser32 -o videogpu.dll
    if ($LASTEXITCODE -ne 0) { throw "Bridge build failed" }
    & objdump -p .\videogpu.dll | Select-String -SimpleMatch 'DLL Name:'
    Get-FileHash -Algorithm SHA256 -LiteralPath .\videogpu.dll
} finally {
    Pop-Location
}
```

The compiler target should identify 64-bit Windows, typically `x86_64-w64-mingw32`. Check this before proceeding with the build. The `-I` option supplies header declarations. The two `-static-lib` options link the compiler support libraries into the DLL. `ft_bind` checks the versions of the loaded FFmpeg libraries against the headers. The release expects libavcodec 62.11.100 and libavutil 60.8.100. For dependency work, review `_app\packages\av.libs` and the DLL filename patterns in `gpu_native.API.load`.

### Why a new DLL can show video yet lose GPU effects

The primary decoder calls exported functions for both codecs. Hybrid OSD and image adjustments also read the beginning of two application-owned C++ structures. Successful unadjusted playback on Wi-Fi tests the primary decoder. Check each GPU effect separately.

The reference SHA-256 of `_app\native\videogpu.dll` in build `3.0.3` is

```text
a749f90b7a23fd079ad19916f1262aa3dd8f78497be8b946848710073de61ce8
```

Both rendering paths check for 64-bit pointers and compare the DLL digest with `overlay.BINARY`. Precompiled shaders still require this check. A different compiler or build can change the digest. A mismatch prevents both GPU effects from initializing. `gpu_native.Display.prepare` tracks `framing_error` separately from `overlay_error`. A framing error leaves the original image available. Turning the adjustments off for a submitted picture resets the framing resources. With a fresh shared USB picture available, a persistent hybrid error can also lead to fallback. Check the title and log before treating visible OSD as evidence that the shader works. The digest identifies a particular binary. It cannot validate another build’s structure layout.

**Before approving a new binary**, compare `Display.renderer` at offset zero in `bridge.cpp` with the first pointer read in `Pipeline.apply` and in the non-hybrid adjustment branch of `Display.prepare`. Then compare `renderer.cpp`’s `Viewer` with `overlay.Viewer`. The Python declaration mirrors 13 pointer-sized fields followed by the first two unsigned dimensions. On this x64 layout the dimension offsets are 104 and 108 bytes. The Python names `tmp`, `w` and `h` correspond to `intermediate`, `winW` and `winH`. Check offsets against the compiled C++ layout, for example with `offsetof` in a development build. The Python declaration covers a prefix, so the full C++ structure is larger.

Review locking as well. The C++ device guard protects native operations. The Python `API.gate` also serializes the hybrid and framing draws with decoder operations. Verify resource release on resize, reconnect and close. Only after those checks should a maintainer update the digest in a development copy and validate both effects. Keep the original paired files for rollback.

**Hybrid shaders.** To avoid compilation on the first native image, `overlay.programs()` verifies the bridge, checks the SHA-256 digest of `native/overlay.cso` against `OSD_SHA256` and compares the source digest inside the bundle with `native/overlay.hlsl`. Missing or mismatched bytecode triggers in-memory compilation through Windows `d3dcompiler_47.dll`. To rebuild in a development copy, call `overlay.compile_programs('overlay.hlsl', overlay.ENTRIES)` using the bundled interpreter. Write the binary SHA-256 of the exact source bytes, five little-endian 32-bit unsigned bytecode lengths, then the bytecode blocks in entry order. Use the SHA-256 hex digest of the complete new bundle for `overlay.OSD_SHA256`. Compare every block against fresh compilation before packaging. The entry points are `vertex`, `compareFrames`, `selectFrame`, `extract` and `composite`. Preserve the resource assignments in `Pipeline.setup` and the shader registers. Restart after editing to clear the process cache. The viewer skips the hybrid passes when OSD is off. Check the alignment of the extracted graphics against the goggles during a disarmed bench session. See [chapter 8A](#tcpv-hybrid) for the processing steps.

**Image adjustment shaders.** On the first request for an adjustment, `framing.shaders()` loads nine programs for `native\framing.hlsl`. The packaged bytecode bundle, `native\framing.cso`, saves a compilation step when both its hash and the source hash match the pinned values. A missing or mismatched bundle, or an edit to the source, triggers compilation from the HLSL instead. The source must travel with the bundle.

After editing the image adjustment shaders, run the following from the root of a development copy. It creates a new bundle beside the installed one. The command uses the bundled interpreter and refuses to overwrite an existing candidate.

```powershell
@'
import hashlib
import framing
from overlay import APP, compile_programs

native = APP / "native"
source = (native / "framing.hlsl").read_bytes()
codes = compile_programs("framing.hlsl", framing.ENTRIES)
blocks = [codes[name] for name in framing.ENTRIES]
header = framing.HEADER.pack(hashlib.sha256(source).digest(), *(len(b) for b in blocks))
bundle = header + b"".join(blocks)
with (native / "framing.cso.new").open("xb") as output:
    output.write(bundle)
print("CACHE_SHA256 =", repr(hashlib.sha256(bundle).hexdigest()))
'@ | & ".\_app\runtime\python.exe" -I -B -u -
```

After review, replace `_app\native\framing.cso` with the candidate in the development copy. Update `CACHE_SHA256` in `_app\framing.py` with the printed assignment. Keep the separate `overlay.BINARY` bridge fingerprint unchanged. Then [check the shaders and both color tables](#tcpv-11) in a fresh process. Ship the shader source, matching bundle and hash checks together.

The nine programs are the `vertex` entry point and eight pixel programs. In `framing.PIXELS` order they are `fitOnly`, `lensOnly`, `edgeOnly`, `reframe`, `fitLut`, `lensLut`, `edgeLut` and `reframeLut`. Index bits 0, 1 and 2 select a nonzero lens term, a nonzero edge term and a ready color table respectively. Each entry point gives `transform` constant flags, allowing the compiler to remove disabled operations. `Framer.apply` creates the selected pixel shader on demand and reuses it. No second draw is needed for the LUT.

Check the bindings in `Framer.setup`, `Framer.set_lut` and `Framer.apply`. The video texture uses `t0`, the optional immutable 3D texture uses `t1` and the linear sampler uses `s0`. The `Adjustment` constant buffer at `b0` contains three vectors totaling 48 bytes. Keep their order consistent with the twelve floats supplied by Python. They describe the source crop, the destination rectangle and the optics. The last vector carries the squared-radius factors in `optics.xy`, `k1` in `optics.z` and `k2` in `optics.w`. Both coefficients come from `Framing.coefficients`. Verify that `udp_picture._lens_graph` passes the same pair to the software filter. Check the [limit on the second coefficient](#tcpv-framing) with a grid near the corners. The color lookup reads the cube size with `colors.GetDimensions`.

### Check the package that will actually ship

- For every change, check the affected version's `programmers_guide.md` and `quickstart.md`. Update relevant explanations, commands, controls and source references as part of the change. Test the examples and links against the build being packaged. A change to the default UDP port, for example, touches the setup instructions, the connection table and the examples that show the default endpoint.
- Start from a clean release copy. Bring across only reviewed changes. Keep the private interpreter, `python312._pth`, packages, GPU component, both shader sources, `_app\native\overlay.cso`, `_app\native\framing.cso`, `LUTs\Mild contrast.cube`, `LUTs\Shadow lift.cube`, icons, font and licenses together. Exclude personal color tables. Leave development headers, build products other than the required binaries, test utilities, user settings, logs and recordings out of the distribution.
- Check the ZIP by extracting it under a different path with spaces. Verify both launchers, `_app`, both bundled `.cube` files in `LUTs`, `quickstart.md` and `programmers_guide.md`. Run the headless exercises in [chapter 11](#tcpv-11) from that extraction.
- During a disarmed bench test, check one launcher at a time, resizing, Raw and return, recording, and clean shutdown. Exercise USB without OSD, USB hybrid, Custom TCP and Wi-Fi. Verify both HEVC and H.264 playback from the saved clips.
- Test each switch in isolation and in combination. Toggle Color LUT with each supplied table and compare a neutral ramp with the original. Bypass the entire group and verify that no adjustment draw runs. Repeat with the master on, the LUT off and every geometry control neutral or disabled. Check a saved combination after restarting. Confirm that Raw and recordings bypass the color table and that graphics from the hybrid overlay and viewer keep their colors.
- With an uncropped grid at 100% zoom, compare Edge at 0% against the earlier lens-only picture. Set Lens to zero and try both signs of Edge. Confirm that the periphery changes while the center stays fixed. Try Lens at +50% and Edge at +100% together. Verify the amber limit message and the saved values, then lower Lens to zero. The message should clear. Repeat on the shared USB fallback image.
- With a 4:3 grid in a square window, set both side crops to 12.5%, both vertical crops to zero, zoom to 100% and both corrections to zero. Check for a square image without stretching. Toggle the adjustments off and back on. Enter Raw and verify the original framing, then return to Diagnostics and check the square crop. Restart to verify the saved values and switch. Inspect the recorded picture independently.
- With USB hybrid and a native recording active, resize repeatedly and hold the window border for several seconds. Confirm that native decoding and the recording continue, expired symbols disappear and fresh symbols can return without a full reference ring. Compare auxiliary and native session numbers before and after an induced UDP stall.
- For USB hybrid, remove just the auxiliary input and confirm native playback continues. Then restore the shared input and interrupt only native video. Check the USB fallback warning and Diagnostics-only operation. Restore native video and look for `Native/Hybrid mode recovered.` for one second. Repeat with OSD off to exercise temporary reader cleanup.
- In Wi-Fi mode, leave Ethernet connected. Start logging with **L**. Try **R** during playback, then **K**, wait for **Disconnected** and press **R**. Check the preview warning, `provisional` field and Raw blocker if no real keyframe arrives. Confirm the logged interface index and local address belong to the Wi-Fi adapter. Disconnect from the goggles' Wi-Fi network, leave Ethernet active and verify that the viewer waits for Wi-Fi. Rejoin the network and check the first accepted picture and its warning. **Do not use Wi-Fi or USB fallback video for FPV flying.**
- Pause Wi-Fi in Diagnostics and simulate a long outage. Confirm the warning stays visible through a new session and resizing. Test both warning clocks and reject new frames aged 350 ms or more. Check that a fresh picture replaces the held one immediately, that a redraw adds no frame count and that **K** clears the display. The five-second high-latency warning restarts on a new synchronized link.
- In Diagnostics, start logging on Visor Native USB with OSD on. Switch to Wi-Fi and back. Confirm the USB checkbox, first clean publication and renewed GPU overlay draws. Repeat with OSD off and verify that it stays off.
- On a supported USB late join with no IDR, check the 48-picture, 750 ms and eight-match requirements together. Verify the warning stays visible with statistics off. Introduce a mismatch or broken sequence and check withdrawal. Test that Raw and fallback never show the provisional symbols. Supply an unflagged IDR and verify an ordinary publication replaces the preview.
- With a valid preview, check a synchronized native picture, a flagged one and an unsynchronized one. Confirm each warning with **I** off. Exercise both age checks at exactly 120 ms and one nanosecond later. A stale or disconnected native source must never acquire provisional graphics. Check the counters for a skipped presentation and for a window too small for the warning.
- Test extraction against identical scenes with and without instrument pixels. Verify colored strokes, dark and inverted digits, highlights and side indicators. Compare still and moving edges, then deliberately use a poor reference match. A rejected match must leave the camera visible without spurious symbols.
- Start Wi-Fi logging after a short test and check the history entries, socket bounds, coverage and build number. Stop and restart logging. A new log should have no repeated history rows.
- Record which checks actually ran, the DLL digest and the release identifier. Keep simulated checks, disarmed hardware observations and optical delay measurements separate.

[Contents](#tcpv-contents)  ·  [Next — 14. Source index for 3.0.3](#tcpv-14)

<a id="tcpv-14"></a>

## 14. Source index for 3.0.3

These line numbers count from one in build `3.0.3`. In most editors, press **Ctrl+G** to jump to a line. After an edit, search by name. To find `Receiver.push`, look for `class Receiver` and then `def push` inside it.

The 28 Python application modules are in `_app`. Paths beginning with `native/`, `runtime/` or `packages/` also start there. Both launchers and the `LUTs/` folder sit in the release root.

### Launch and settings

| File | Where to look | What to inspect |
|---|---|---|
| `native/Launcher.cs` | `AssemblyFileVersion` 11, `Fail` 27, `Main` 39, `Launch` 53 | Identify the EXE build, log startup errors, suppress duplicate GUI launches and load the bundled interpreter. |
| `TCP_VS_debug.cmd` | Checks 6, interpreter 11, error handling 17 | Run the same Python entry point with console output. |
| `runtime/python312._pth` | Lines 1-4 | Locate the Python library, DLLs, `packages/` and application modules. |
| `main.py` | `options` 16, `record_error` 73, `start_viewer` 89 | Resolve launch flags, apply profile defaults, reject HEVC settings clips on Wi-Fi and handle startup errors. |
| `instance.py` | `single_viewer` 9 | Hold the Windows session mutex shared by both launch paths. |
| `paths.py` | `VERSION` 6, `BUILD` 7, `APP` 10, `HOME` 11, `local_path` 14 | Identify the build, application folder and release root. Check that resolved paths stay inside the release. |
| `preferences.py` | `ACTIONS` 16, `OSD_PORT` 32, `MODES` 33, `DEFAULTS` 34, `default_keys` 72 | Look up key assignments, the USB auxiliary port and the defaults for each source. |
| `preferences.py` | `set_source_flags` 42, `endpoint` 47, `source_name` 52, `validate_endpoint` 59 | Distinguish the saved USB checkbox from the active overlay. Format and check the endpoint. |
| `preferences.py` | `migrate` 131, `Preferences` 173, `endpoints` 185, `validate` 188 | Convert earlier settings, rebuild the profile map and validate shortcut and connection choices. |
| `preferences.py` | `load` 209, `save` 221, `apply_to` 225 | Read and replace the JSON file and update the current launch options. |
| `properties_dialog.py` | `layout` 34, `Properties` 66, `controls` 103, `draw` 108 | Lay out the panel and show the OSD control only for USB. |
| `properties_dialog.py` | `assign` 376, `edit` 391, `endpoint` 458, `activate` 462, `handle` 527 | Follow a keystroke, profile change or Save click through the editor. |

### Diagnostics image adjustments

Use a 4:3 grid to distinguish the original camera rectangle from the adjusted display. The settings apply across sources, and Raw always bypasses them.

| File | Where to look | What to inspect |
|---|---|---|
| `preferences.py` | `FRAMING_LIMITS` 36, `Framing` 77, `active` 95, `geometry_active` 99, `coefficients` 106, `edge_limited` 115, `validate` 118 | Check seven percentages, the master and individual switches, the LUT filename and the limit that prevents folding at the corners. |
| `preferences.py` | `_write` 234, `save_framing` 247 | Replace the settings file atomically. Save only the image settings on exit without persisting connection overrides. |
| `properties_dialog.py` | `IMAGE_SWITCHES` 22, `SWITCH_FOR` 24, `IMAGE_ORDER` 30, `draw_number` 210, `draw_image` 225 | Match each adjustment to its switch and tab position. All four crops share one switch. |
| `properties_dialog.py` | `set_framing` 336, `check_image` 340, `preview_value` 352, `adjust` 355, `slide` 362 | Follow a drag or a typed value into the live preview. |
| `properties_dialog.py` | `current_lut_status` 290, `refresh_lut_status` 295, `draw_lut` 300, `cycle_lut` 322 | Follow a filename selection and check how the panel displays loading and missing-file messages. |
| `color_lut.py` | `LUT_DIR` 11, `DEFAULT_LUT` 12, `MAX_BYTES` 13, `Lut` 19, `valid_name` 26, `_stamp` 33, `load_cube` 41 | Check local filenames, validate the 3D color table and convert it to texture data. |
| `color_lut.py` | `_worker` 14, `_cache` 15, `choices` 80, `resolve_lut` 99, `status` 125 | Rescan the LUTs folder on entry. Follow background loading, cache invalidation and error handling. |
| `gpu_view.py` | `run_gpu` 351 | Follow `dialog.framing` into the preview and `save_framing` on exit. Check both the primary and fallback draws. |
| `framing.py` | `layout` 14, `PIXELS` 36, `ENTRIES` 38, `HEADER` 39, `CACHE_SHA256` 40, `shaders` 44 | Compute the crop and zoom rectangles. Verify the bundled shader programs or compile from source. |
| `framing.py` | `InitialData` 64, `Framer` 68, `close` 76, `set_lut` 81, `setup` 98, `apply` 123 | Upload the selected 3D texture and choose one pixel shader for the active effects. |
| `native/framing.hlsl` | `video` 3, `colors` 4, `Adjustment` 6, `vertex` 12, `transform` 19 | Check the constant buffer, inverse radial map and optional color lookup. |
| `native/framing.hlsl` | `fitOnly` 41, `lensOnly` 42, `edgeOnly` 43, `reframe` 44, `fitLut` 45, `lensLut` 46, `edgeLut` 47, `reframeLut` 48 | Match each of the eight pixel shader entry points to the lens, edge and color switches. |

The release includes `LUTs/Mild contrast.cube` and `LUTs/Shadow lift.cube`. The packaged shader programs are in `_app/native/framing.cso` and `_app/native/overlay.cso`. See [chapter 13](#tcpv-13) for how to regenerate the corresponding file after changing a shader source.

### Primary receiver and HEVC over TCP

| File | Where to look | What to inspect |
|---|---|---|
| `receiver.py` | `Stamp` 52, `video_socket` 73, `Receiver` 86 | Find timing fields, socket lifetime, synchronization and queues. |
| `receiver.py` | `start` 158, `worker` 167, `close` 179, `begin` 278, `connect` 296, `source` 326, `hold` 418 | Trace the Wi-Fi branch or follow the TCP connection through reception, interruption and cleanup. |
| `hevc.py` | `AccessUnit` 14, `AnnexB` 34, `_time_of` 64, `_close_nal` 70, `_emit` 101, `feed` 127, `flush` 178 | Associate reads with byte positions, recognize picture boundaries and emit compressed pictures. |
| `header_cache.py` | `split_sets` 25, `read_file` 43, `write_file` 55, `from_clip` 68 | Validate saved HEVC parameters or obtain them from a local clip. |
| `header_cache.py` | `Cache` 89, `confirm` 119, `Startup` 144, `choose` 162 | Decide when to try saved parameters, switch to live headers and save confirmed settings. |
| `receiver.py` | `push` 228, `decode` 451, `_decode` 457, `native_decoder` 550 | Trace queue admission, overflow and decoder ownership. Identify the `avc=self.wifi` argument that selects the primary codec. |
| `receiver.py` | `switch_raw` 195, `fetch_raw` 207, `fetch` 222, `raw_picture` 429 | Follow presentation mode changes, check for damaged pictures and transfer ownership of a frame to the display loop. |

### UDP Liveview and the Wi-Fi primary picture

If Wi-Fi connects but stays blank, check `wifi_liveview.run_link` for replies and video packets, then `AVC.feed` for H.264 parameters and picture boundaries. USB hybrid shares the fragment and picture handling code. Each transport has its own `run_link` and `stream`.

| File | Where to look | What to inspect |
|---|---|---|
| `liveview.py` | `message` 30, `unpack` 35, `distance` 46, `Window` 51, `encode` 85 | Validate the packet header and track gaps across the sequence number wrap. |
| `liveview.py` | `Reorder` 105, `add` 114, `drain` 137, `AVC` 159, `feed` 172 | Assemble fragments, wait for missing data and turn ordered bytes into H.264 pictures. |
| `liveview.py` | `Session` 211, `hello` 220, `ack` 223, `receive` 229 | Trace the base handshake, acknowledgments and packet classification. |
| `wifi_adapter.py` | `_adapters` 62, `_select` 81, `bind_wifi` 105, `_quality_fields` 122, `_realtime_quality` 146, `link_quality` 178 | Select the wireless interface, bind to its local address and index, and sample link quality for diagnostics. |
| `wifi_liveview.py` | `INIT` 17, `Session` 26, `hello` 74, `run_link` 244, `stream` 333 | Follow the Wi-Fi socket, acknowledgments, connection and retry loop. |
| `wifi_liveview.py` | `sample_timing` 54 | Emit per-interval socket measurements, gaps and cumulative counts. |
| `wifi_timing.py` | `SocketTiming` 6, `observe` 24, `summary` 59 | Measure Windows socket pressure and the wait bound for covered reads. |
| `wifi_liveview.py` | `receive` 77, `holes` 147, `retire` 150, `feedback` 156, `tail_count` 106, `ack` 129 | Check immediate replies, sequence gaps and expiry of incomplete Wi-Fi units. |
| `wifi_liveview.py` | `PictureStall` 22, `keep_connection` 180, `previewed` 189, `decoded` 194, `check_progress` 205, `statistics` 231 | Distinguish silent video from damaged pictures and trace same-session recovery. |
| `wifi_join.py` | `recovery_message` 12, `Join` 37, `consider` 47, `accept` 88 | Track the ordinary decoder attempt, reference preparation and warm-up. |
| `wifi_bootstrap.py` | `_units` 14, `_Bits` 28, `_sequence` 54, `_nal` 92, `_pcm_slice` 113, `make_reference` 128 | Build a neutral Wi-Fi reference or contrasting references for the USB comparison from current headers. |

### Window and presentation

| File | Where to look | What to inspect |
|---|---|---|
| `gpu_view.py` | `_dragon_source` 135, `_scaled_dragon` 149, `idle_screen` 157 | Load the waiting artwork, scale the visible dragon and draw the shortcuts, name and connection status. |
| `gpu_view.py` | `reconfigure` 311, `bindings_for` 347, `run_gpu` 351 | Follow the window loop and decide whether saving Properties needs a new receiver. |
| `gpu_view.py` | `WifiWarning` 26, `strip` 33, `presented` 41 | Start the warning after an accepted Wi-Fi picture and share one timer across Diagnostics and Raw. |
| `gpu_view.py` | `WifiHold` 48, `release` 57, `remember` 68, `current` 80, `pause_due` 85, `can_keep` 74, `show_pause` 91 | Keep the last displayed Wi-Fi surface, label a gap and release the surface on replacement or explicit disconnect. |
| `gpu_view.py` | `STALE` 22, `keys` 120, `raw_blocker` 205, `play_raw` 224, `switch_view` 288 | Check Raw entry, verify the image adjustment bypass, handle input, blank expired frames and restore the window. |
| `theme.py` | `BG` 4, `TEXT` 11, `MUTED` 12, `ACCENT` 13, `ALERT` 17, `WARNING` 18, `RECOVERY` 23 | Find the shared colors for the waiting screen, shortcut strip, Properties controls and notices. |
| `diagnostic_strip.py` | `bundled_font` 12, `wifi_badge` 25, `usb_preview_badge` 37, `_flight_warning` 42, `recovery_badge` 55, `_keys` 67, `badge` 115 | Draw the Wi-Fi and USB warnings, USB recovery message or regular Diagnostics strip. |
| `gpu_native.py` | `window_api` 23, `diagnostics_events` 41, `hwnd_for` 50 | Find the Windows handle and follow the SDL event pump. It releases the Python lock during a window drag so the receiver and decoder can continue working. |
| `receiver.py` | `fresh_pending` 213 | Check for a current-session Diagnostics picture under 350 ms old without consuming it. In `gpu_view.py`, search for `resume_resize` to see when that picture gets one presentation attempt before blanking or USB fallback. Wi-Fi also checks the slot before drawing a pause warning. |
| `gpu_native.py` | `Picture` 65, `Texture` 76, `API` 98, `load` 138 | Check field layouts, establish frame ownership and load the bridge and FFmpeg DLLs. |
| `gpu_native.py` | `decoder` 156, `Decoder` 160, `decode` 167, `compressed` 175, `_receive` 183, `close` 196 | Send compressed bytes, collect hardware frames and release the decoder. |
| `gpu_native.py` | `Display` 206, `reset_framing` 230, `framing_failed` 236, `prepare` 242, `present` 310, `blank` 313, `close` 316 | Prepare a primary picture, apply optional framing in Diagnostics, add optional graphics and request presentation. |

### USB hybrid OSD

For a missing digit on USB, trace the auxiliary picture from UDP reception to `_publish`, then check the shader’s `extract` step. [Chapter 8A](#tcpv-hybrid) explains the matching rules. Both Wi-Fi and USB fallback display a complete shared picture and bypass these shaders.

| File | Where to look | What to inspect |
|---|---|---|
| `receiver.py` | `toggle_overlay` 135 | Start or stop the auxiliary feed while keeping the native TCP picture. |
| `liveview.py` | `INIT` 23, `run_link` 258, `stream` 344 | Check the USB handshake, local adapter and port, acknowledgments and periodic calls to `check_video` after video starts arriving. |
| `auxiliary.py` | `MAX_AGE_NS` 17, `Auxiliary` 31, `fetch` 71, `_discard` 117, `push` 192, `_decode` 221, `_publish` 318 | Decode H.264 with PyAV and supply a clean BGRA image no older than 120 ms. |
| `auxiliary.py` | `_losses` 79, `fetch_preview` 83, `_withdraw` 95, `_publish_preview` 288, `_can_preview` 312 | Follow a provisional USB candidate through generation, loss, age and display checks. |
| `usb_recovery.py` | `_pixels` 11, `_agree` 22, `_one` 28, `PairRecovery` 41, `_prime` 52, `_check_sequence` 72, `decode` 85 | Compare independent reference histories, enforce H.264 frame numbering and qualify the latest real image. |
| `auxiliary.py` | `LIVE_GAP_NS` 18, `START_GAP_NS` 19, `REFRESH_LIMIT_NS` 22, `IDR_DECODE_NS` 23, `begin` 132, `check_video` 150, `drain_events` 142 | Follow initial USB acquisition, mid-stream refresh, automatic retries, log events and the one-second working-session timeout. |
| `gpu_native.py` | `reset_overlay` 217, `overlay_failed` 224, `prepare` 242 | Check the 500 ms delay and the fresh auxiliary picture required before retrying a failed GPU overlay. |
| `overlay.py` | `BINARY` 14, `Viewer` 17, `verify_bridge` 45, `compile_programs` 50, `programs` 78 | Verify the DLL, check the viewer layout and compile the shaders. |
| `overlay.py` | `Resources` 100, `create` 110, `texture` 117, `Pipeline` 126, `setup` 145, `resize_history` 177 | See how a window resize rebuilds native reference textures while preserving the mask at the shared picture's resolution. |
| `overlay.py` | `render` 189, `apply` 196, `write_badge` 273 | Follow the GPU passes, check which views are unbound before the next resize and locate the final overlay of viewer text. |
| `native/overlay.hlsl` | `vertex` 11, `layoutSize` 22, `compareFrames` 36, `selectFrame` 47, `peak` 59, `difference` 60, `runSupport` 66, `extract` 75, `enclosed` 142, `composite` 158 | Compare layouts and native history, select a reference, extract instrument colors and blend the result over native video. |

### USB fallback and GPU recovery

When Diagnostics shows the complete shared picture over USB, follow [chapter 8B](#tcpv-fallback). The display can change while the primary receiver keeps reading TCP. To tell a display failure from a decoder failure, look for `USB display retry` or `Retrying USB video decoder` in the captured events.

| File | Where to look | What to inspect |
|---|---|---|
| `receiver.py` | `USB_RETRY_NS` 26, `USB_DECODER_ERRORS` 27, `retry_usb` 468 | Release the failed decoder, discard its pending output and wait for a fresh start with headers. |
| `gpu_view.py` | `play_raw` 224, `run_gpu` 351 | Follow a return to Diagnostics. Search for `fallback.poll`, `fallback.retry_at`, `fallback.recovering` and `fallback.native_ok`. |
| `usb_fallback.py` | `GRACE` 8, `WARNING` 9, `RECOVERY` 10, `RETRY` 11, `UsbFallback` 14 | Find the fallback grace period, warning and recovery durations and delay before another presentation attempt. |
| `usb_fallback.py` | `close` 29, `restart` 39, `recovering` 48, `native_ok` 53, `hybrid_failed` 65, `poll` 72 | Follow reader ownership, display retries, the first accepted return to native or hybrid video and the one-second confirmation. |
| `udp_picture.py` | `reset_lens` 23, `_lens_graph` 29, `_correct` 47 | Trace the FFmpeg lens and color filters for USB fallback. Check how a failed color lookup leaves the lens and edge correction available. |
| `udp_picture.py` | `_window_functions` 81, `_hidden` 92, `_line` 100, `_banner` 110, `draw_udp` 131 | Check visibility, fit the BGRA image using the same crop and zoom rectangles as the GPU path, draw notices and flip the software surface. |

### Native bridge and renderer

| File | Where to look | What to inspect |
|---|---|---|
| `native/bridge.cpp` | `ft_bind` 65, `ft_new` 83, `ft_send` 117, `Picture` 136, `ft_get` 141, `ft_release` 166 | Check FFmpeg versions, select HEVC or H.264 and follow packet and frame ownership across the C interface. |
| `native/bridge.cpp` | `Display` 173, `Guard` 178, `ft_drop` 183, `ft_prepare` 190, `ft_show` 221, `ft_blank` 227 | Connect Python display calls to the renderer. |
| `native/renderer.cpp` | `Viewer` 40, `create` 87, `resize` 121, `fit` 138, `configure` 150 | Locate Direct3D resources, swap chain, aspect ratio and video processor setup. |
| `native/renderer.cpp` | `ft_render_free` 230, `ft_draw` 236, `ft_badge` 288, `ft_present` 313, `ft_clear` 324 | Process video, draw diagnostics, handle busy submissions, clear and release resources. |

`native/BUILD.txt` describes both builds. Keep `native/videogpu.dll` paired with `gpu_native.py`, `overlay.py` and `framing.py`. A rebuild requires checking the structure layouts and the DLL hash described in [chapter 13](#tcpv-13). The launcher uses `native/viewer.ico`. Both `gpu_view.py` and `properties_dialog.py` load the matching `native/viewer.png`. The waiting screen uses `native/dragon.png`. The LGPL text is in `native/COPYING.LGPLv2.1`.

### Bundled runtime and packages

| Component | Where to look under `_app` |
|---|---|
| CPython 3.12.10 x64 | `runtime/python.exe`, `runtime/python312.dll`, `runtime/python312.zip` and `runtime/LICENSE.txt` |
| PyAV 16.1.0 and FFmpeg | `packages/av/`, `packages/av.libs/` and `packages/av-16.1.0.dist-info/`. PyAV’s license is in `licenses/LICENSE.txt` inside that metadata folder. |
| pygame-ce 2.5.6 | `packages/pygame/` contains the SDL libraries and `freesansbold.ttf`. See `packages/pygame_ce-2.5.6.dist-info/METADATA` for the package and license information. |

### Recording and diagnostics

| File | Where to look | What to inspect |
|---|---|---|
| `recorder.py` | `Recorder` 152, `toggle` 178, `feed` 211, `_run` 232, `close` 271 | Trace the bounded queue, disk worker and shutdown. |
| `recorder.py` | `_template` 35, `_Clip` 44, `write` 105, `close` 130 | Read HEVC or H.264 stream properties, assign timestamps, write Matroska or elementary video and finalize the clip. |
| `telemetry.py` | `stages` 20, `HEADERS` 25, `Log` 50, `toggle` 81, `event` 147, `frame` 154, `sample_quality` 193, `update` 203 | Trace stage timings, session events, individual pictures and rate samples. |
| `telemetry.py` | `archive` 32, `collect` 315, `finish` 324, `close` 344 | Finish CSV output and track background packaging. |
| `report.py` | `report` 11, `rows` 12, `fallback` 51, `stats` 67 | Read the CSV files, list up to twelve recent USB fallback events and calculate per-session figures for `Summary.txt`. |

For a mismatch between the two UDP counter groups in `seconds.csv`, compare the `for link in` loop in `telemetry.py` with the `seconds` entry in `HEADERS`. The Wi-Fi counters come first. The USB OSD counters follow, with `osd_session` at the end. For automatic OSD reconnects, search `events.csv` for `automatic OSD rejoins` in the hybrid session entries. These entries also report GPU updates and draws. A temporary USB fallback reader has no counter group of its own.

In `report.py`, look for `Wi-Fi transport` and `Hybrid OSD transport` to find each summary section. The text of the source labels controls which sections appear.

### Files created during use

These paths start at the release root. `--logs` changes the diagnostic capture and ZIP destination. The latest fatal error still goes to `logs/last-error.txt` when the folder is writable.

| Path | Contents |
|---|---|
| `settings/preferences.json` | Selected source, profiles, saved USB OSD choice, details setting, shortcuts, master and five individual adjustment switches, seven percentages and the selected LUT filename. |
| `settings/headers/<hash>.bin` | Confirmed HEVC parameters for one TCP host and port. |
| `recordings/TCP Video Streamer <timestamp>.mkv` | Compressed primary video. USB and Custom TCP save HEVC. USB fallback leaves the recorder on the native feed. Wi-Fi saves H.264 with any graphics already in the picture. The viewer applies image adjustments, hybrid graphics, warnings, the recovery message and shortcuts only during display. |
| `recordings/TCP Video Streamer <timestamp>.hevc` or `.h264` | Elementary video fallback when the recorder cannot read the initial format for Matroska. |
| `logs/<timestamp>/` | `events.csv`, `frames.csv` and `seconds.csv`, followed by `Summary.txt` when reporting succeeds. |
| `logs/TCP Video Streamer <timestamp>.zip` | The summary and three CSV files for one capture. |

[Contents](#tcpv-contents)  ·  [Next — 15. Glossary and further reading](#tcpv-15)

<a id="tcpv-15"></a>

## 15. Glossary and further reading

### Programming and data

| Term | Meaning in this program |
|---|---|
| ABI | Application binary interface. The byte-level agreement about calls, field layout and ownership between compiled components. |
| ACK | Acknowledgment. In Liveview a control message can describe what has arrived and request missing fragments. |
| API | Application programming interface. The names, inputs, outputs and rules available to a caller. |
| Argument and parameter | A parameter is a name in a function definition. An argument is the value passed when calling it. |
| Bit, byte, KiB, MiB | A bit is one binary choice. Eight bits make a byte. One KiB is 1,024 bytes and one MiB is 1,048,576 bytes. Mbps here uses a million bits per second. |
| Buffer | Temporary storage. Its capacity is how much it could hold. Its occupancy is how much is waiting now. |
| Callback | A function given to another component to call later. FFmpeg can call `choose_format` when selecting the decoder output. |
| Class and instance | A class defines a kind of object. An instance is an actual object with its own state. |
| Context manager | An object used in a Python `with` statement to control entry and cleanup, such as the socket or lock. |
| CSV | A text table with column names and comma-separated fields. Use a CSV reader because quoted fields can contain commas. |
| Datagram | A single message delivered to a UDP socket. Several can contribute to one picture. |
| DLL | Dynamic-link library, a compiled Windows file loaded into the current process. |
| Endpoint | The address and port at one end of a communication path. Specify the transport if both TCP and UDP are possible. |
| Event | In the receiver, a flag a thread can wait on. In pygame, an item such as a key press. In the log, a timestamped description of something that happened. |
| Exception | A signaled failure that interrupts ordinary control flow until a matching handler catches it. |
| FIFO | First in, first out. A queue that returns items in the order they were added. |
| Handle and pointer | A handle identifies a resource. A pointer contains a memory address. A handle can be implemented as a pointer. |
| Immutable | Unable to be changed in place through the ordinary interface. Multiple owners can safely share the compressed `bytes`. |
| Lock | A coordination object allowing one holder to perform a protected operation at a time. |
| Module | A unit of importable Python code, typically a single `.py` file here. |
| Profile | A primary input and its connection settings. The three internal names are `usb`, `wifi` and `tcp`. |
| Process and thread | A process owns a running program’s resources. Threads are independent sequences of work inside the process and share its memory. |
| Session | The term can mean a Liveview connection attempt or the numbered lifetime of a primary decoder. A decoder can restart on the same connection. |
| Sentinel | A special value with an agreed meaning, such as `None` marking the end of a recording. |
| Socket | The operating system’s endpoint for communication. The viewer has its own endpoint and the source has another. |
| UDP | User Datagram Protocol. The application handles Liveview fragment ordering, acknowledgement and recovery. |
| TCP | Transmission Control Protocol. Provides an ordered byte stream. Packet boundaries do not define HEVC pictures. |
| Wrapper | A layer that makes another interface easier to call. `Texture` wraps the lifetime of a native frame. |

### Video and timing

| Term | Meaning in this program |
|---|---|
| Access unit or AU | The compressed units grouped for a picture in the supported single-layer stream. |
| Annex B | A way of separating H.264 or HEVC NAL units in a byte stream using start codes. |
| AVC or H.264 | The codec for the primary picture on Wi-Fi and the shared picture on USB, including fallback. Wi-Fi uses the hardware decoder. The auxiliary path uses software decoding. |
| BGRA | Byte order for blue, green, red and alpha components. Used for the diagnostic strip, the Wi-Fi warning, the USB recovery confirmation and converted auxiliary images. |
| Bitrate | Compressed data per second. It can vary even at a constant picture rate. |
| BT.709 | The color standard assumed by the renderer for this HD video. The current path expects limited-range standard dynamic range input. |
| Cadence | The spacing of successive visible changes. Two runs can have the same average fps and very different cadence. |
| Codec and container | H.264 and HEVC describe compressed video. Matroska organizes compressed packets, timestamps and track information into a file. |
| CPU and GPU | The central processor runs the application and its compiled calls. The graphics device performs hardware video and display operations. |
| D3D11VA | Direct3D 11 Video Acceleration. Allows FFmpeg to use a hardware decoder and retain video images on a Direct3D device. |
| Decoder reference | An earlier reconstructed picture needed to decode another picture. The decoder can retain it after the application releases its own reference. |
| DXGI | DirectX Graphics Infrastructure. The Windows interface used here for the chain of display buffers and presentation. |
| Fallback | Temporary full shared video over USB in Diagnostics. Its own warning and software display are separate from the primary video and recording paths. |
| FPS and Hz | Pictures per second at a named stage, and refresh cycles per second at a display. Always identify which stage counted the pictures. |
| Hybrid OSD | Native camera video plus an estimate of the on-screen display extracted from a second image. It contains no direct telemetry readings. |
| HEVC or H.265 | High Efficiency Video Coding. Both the Visor Native USB and Custom TCP profiles expect this format. |
| IRAP | Intra random access point. The parser uses this family of HEVC picture types to identify key pictures. IDR and CRA are two members with different reference rules. |
| Jitter | Variation in timing, such as uneven arrival intervals around a nominal 10 ms period. |
| Latency | Elapsed time between specified events. Always state the beginning and end, for example first-slice read to submission return. |
| Median and p95 | The middle of a sorted sample and its 95th percentile. The viewer’s percentile helper uses the nearest-rank convention. |
| NAL unit | A Network Abstraction Layer unit. Its header identifies the kind of information carried in the payload. |
| LUT | Lookup table. The viewer uses a [3D color table](#tcpv-color-lut) to map red, green and blue values to new colors. |
| NV12 and P010 | Video surface formats with separate brightness and interleaved color-difference planes, using 8-bit and 10-bit samples respectively. |
| Present | A request to Windows to display the prepared frame. A successful return is the viewer’s timing endpoint, before actual light output can be confirmed. |
| PTS and DTS | Presentation and decoding timestamps in media files. The decoder path also uses the PTS field for a private correlation token. |
| Raw | Fullscreen presentation that stops recording and skips per-frame Diagnostics work. USB hybrid retains clean OSD only. Any remaining USB recovery notice or Wi-Fi warning continues to its original deadline. |
| RNDIS | Remote Network Driver Interface Specification. Windows exposes the USB connection as a network interface. |
| Slice and VCL | A slice carries coded picture data. VCL stands for Video Coding Layer. One picture may have several slices. |
| Surface or texture | A graphics memory resource used for a decoded image, display target or small overlay. |
| Swap chain | A set of buffers through which the app hands prepared images to Windows for display. |
| VPS, SPS and PPS | Video, sequence and picture parameter sets. HEVC needs all three in this client. H.264 uses SPS and PPS. |

### Primary references, organized by what you are trying to understand

The shipped 3.0.3 source is the reference for the behavior described here. These pages explain the underlying interfaces. General PyAV and pygame documentation may describe a different release from the pinned packages. Check the installed versions before using a new feature.

| If you are reading | Useful documentation |
|---|---|
| `Launcher.cs` and `python312._pth` | [Python 3.12 on Windows](https://docs.python.org/3.12/using/windows.html#the-embeddable-package) |
| `receiver.py` | [Python socket programming tutorial](https://docs.python.org/3.12/howto/sockets.html), [threading](https://docs.python.org/3.12/library/threading.html), [queues](https://docs.python.org/3.12/library/queue.html) and [TCP specification, RFC 9293](https://www.rfc-editor.org/rfc/rfc9293.html) |
| Windows socket experiments | [Get-NetTCPConnection](https://learn.microsoft.com/en-us/powershell/module/nettcpip/get-nettcpconnection?view=windowsserver2025-ps) and [Test-NetConnection](https://learn.microsoft.com/en-us/powershell/module/nettcpip/test-netconnection?view=windowsserver2025-ps) |
| `wifi_timing.py`, `wifi_liveview.py`, `wifi_join.py`, `wifi_bootstrap.py`, `usb_recovery.py` and `liveview.py` | [UDP, RFC 768](https://www.rfc-editor.org/rfc/rfc768.html) and [ITU-T H.264](https://www.itu.int/rec/T-REC-H.264/en) |
| `hevc.py` | [ITU-T H.265](https://www.itu.int/rec/T-REC-H.265/en), especially NAL unit syntax and Annex B |
| `gpu_view.py` | [pygame-ce Window reference](https://pyga.me/docs/ref/window.html) |
| `gpu_native.py` | [Python 3.12 ctypes reference](https://docs.python.org/3.12/library/ctypes.html) |
| `bridge.cpp` | [FFmpeg 8.0 decoder interface](https://ffmpeg.org/doxygen/8.0/avcodec_8h_source.html) and [AVFrame fields](https://ffmpeg.org/doxygen/8.0/structAVFrame.html) |
| `renderer.cpp` | Microsoft’s [VideoProcessorBlt](https://learn.microsoft.com/en-us/windows/win32/api/d3d11/nf-d3d11-id3d11videocontext-videoprocessorblt), [Present](https://learn.microsoft.com/en-us/windows/win32/api/dxgi/nf-dxgi-idxgiswapchain-present) and [SetMaximumFrameLatency](https://learn.microsoft.com/en-us/windows/win32/api/dxgi/nf-dxgi-idxgidevice1-setmaximumframelatency) |
| `recorder.py` and `telemetry.py` | [PyAV time bases](https://pyav.org/docs/stable/api/time.html) and [Python performance clocks](https://docs.python.org/3.12/library/time.html) |

### A final reading exercise

The camera moves, the overlay disappears and the recording continues. Which failure would explain all three observations? Follow `Receiver.push`, `Auxiliary.fetch` and `Display.prepare`. In USB hybrid mode an expired shared frame can account for all three. Also check for a change of display path in the fallback events. Now assume the recording contains the goggles' own numbers. That changes the diagnosis. In DJI Standard Wi-Fi the numbers are already in the compressed image. Investigate the shared picture itself before looking at `overlay.hlsl`.

For a final experiment, compare **R** on a healthy Wi-Fi connection with **K** followed by **R**. Follow each action through `gpu_view.run_gpu`. Track which socket survives, where the parser changes, which decoder receives the next access unit and which picture starts a fresh warning interval. Check the same sequence after a decoder queue backlog. The socket, decoder, recording and displayed picture each have a separate lifetime.

[Return to the chapter list](#tcpv-contents)
