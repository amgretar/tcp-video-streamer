# TCP Video Streamer 3.0.3

## Quick start for DJI Goggles 3 on Windows

**Official release for Windows x64** · **Build 3.0.3** · [Programmer's guide](programmers_guide.md) · [Troubleshooting](programmers_guide.md#tcpv-12)

If using a ZIP, extract it to a **new, writable location**. Open the `TCP Video Streamer 3.0.3` folder. Keep the `_app` and `LUTs` folders beside `TCP Video Streamer.exe`. If using Dropbox, make the folder available offline before joining the goggles' network. Start **TCP Video Streamer.exe** using the gold dragon icon.

While the viewer waits for video, the gold dragon appears above the connection message. Press **P** to open Properties, select the source and click **Save**. Gold highlights the selected source and active controls. A fresh copy starts with Visor Native USB and OSD off. The first picture replaces the dragon, and **Diagnostics** appears in the title bar. The gold and charcoal theme leaves the camera image, goggles' OSD and recordings unchanged.

Use Windows 10 or 11 x64 with a Direct3D 11 driver and hardware decoding for your selected format. Keep the aircraft disarmed for setup. Use the goggles for the flight view.

| What you want to see | Choose in Properties | Primary picture |
|---|---|---|
| Camera picture over USB | **Visor Native USB**, OSD off | Native HEVC over TCP |
| Camera picture with flight information over USB | **Visor Native USB**, OSD on | Native HEVC plus graphics extracted from a second USB feed |
| The goggles' shared picture without a USB cable | **DJI Standard Wi-Fi** | Shared H.264 over UDP, including any OSD the goggles provide |
| An existing HEVC server | **Custom TCP** | Raw Annex B HEVC from the address and port you supply |

### Watch over Wi-Fi

> **Wifi streaming has high latency.**  
> **Do not use for FPV flying.**

1. Check that the goggles show live video. Enable **Share Liveview to Mobile Device via Wi-Fi**. Disconnect any phone or other viewer already receiving the shared stream.
2. Join the goggles' own Wi-Fi network in **Windows**. Stay connected if Windows reports no internet. **You can leave Ethernet plugged in.** The viewer selects a Wi-Fi adapter on the goggles' subnet. It leaves other connections alone and never needs your Wi-Fi password.
3. In **P** select **DJI Standard Wi-Fi** and click **Save**. Start with `192.168.2.1`, UDP port `9003` and buffer `0`. This mode can operate without Visor Native Video Output.
4. Look for a moving image. A normal Wi-Fi picture carries the five-second warning above. A **Wi-Fi recovery preview** carries a warning for as long as the picture is unverified. Hiding statistics with **I** leaves these warnings visible.

**Wi-Fi paused** means the picture and all its instrument readings are stale. The last picture stays visible for as long as the interruption lasts, even through automatic reconnection. A new usable picture replaces it immediately. Press **K** to disconnect and clear the picture. Changing the source or connection settings also clears it. Keep using the goggles for flight.

Diagnostics skips new Wi-Fi pictures that have already spent 350 ms in the viewer. On a connected stream, the warning appears 350 ms after the last synchronized decode or 350 ms after the first part of a recovery preview arrived. It can appear sooner if the connection drops. Video can also have been delayed before it reached the viewer. [How the pause works](programmers_guide.md#tcpv-wifi-pause)

**If there is no reply**, check the Windows Wi-Fi connection, the goggles' address and sharing. If two Wi-Fi adapters match and the viewer cannot choose between them, disconnect the second wireless connection. Press **R** to retry immediately.

**If you see a recovery preview**, the viewer joined partway through the video. As the goggles refresh the picture, some areas may look gray, frozen or incorrect. This experimental preview is available only in Diagnostics. Keep using the goggles for the flight view. The warning clears when a genuine keyframe decodes successfully. The preview can continue indefinitely if the goggles send no keyframe. A recording made before a keyframe may play back blank.

**To retry**, press **R**. If Wi-Fi video is still arriving and the decoder is making progress, the viewer keeps that connection and its reference pictures. To force a new connection, press **K**, wait for **Disconnected**, then press **R**. After three seconds without new video fragments on a previously active feed, the viewer retries automatically.

**To test reconnection**, keep the aircraft disarmed, unplug USB, close DJI Fly and select **DJI Standard Wi-Fi**. Ethernet can stay connected. Press **L** to log. Watch a moving subject for a minute. If the picture pauses, check that the warning appears and motion resumes without a flash of the waiting screen. Try **R** once. Next press **K**, wait for **Disconnected** and press **R**. Allow 30 seconds for the image to recover. Repeat the **K** and **R** test without rebooting the aircraft, then press **L** again. The log tracks pauses, distinguishes a recovery preview from a verified picture and records the Wi-Fi adapter, packet gaps and available signal readings. See [Wi-Fi checks](programmers_guide.md#tcpv-12-wifi).

**To measure Wi-Fi delay**, wait for a moving picture and check that the title bar shows **3.0.3**. With the aircraft disarmed, aim the camera at a running stopwatch on your screen. Keep the original stopwatch visible beside the viewer and screen-record both. The difference between the two readings shows the approximate delay. Press **L** before starting if possible, then **L** again after the delay occurs. If logging starts late, the ZIP can still include up to a minute of earlier Wi-Fi timing summaries held in memory. Per-picture timings and radio readings begin with logging.

### Watch over USB

1. Enable **Visor Native Video Output**. Connect the powered goggles by USB data cable. Confirm Windows sees a DJI network adapter. Close other viewers.
2. Select **Visor Native USB**. Start with `192.168.60.2`, TCP port `9100` and buffer `0`. Open the viewer before starting the air unit so it can see the initial video settings. Check for a moving native picture first.
3. For **hybrid OSD or automatic USB fallback**, enable **Share Liveview to Mobile Device via Wi-Fi** on the goggles and leave **Settings → Camera → Advanced Camera Settings → Camera View Recording** on. No recording is required. Both feeds travel over USB. The PC can stay on its usual network. The shared feed uses the same goggles address on UDP `9003` and local UDP port `12346`.
4. For hybrid graphics on native video, press **P**, turn **OSD** on and click **Save**. Changing only OSD keeps native video, logging and recording running. **Digits may lag, disappear or be wrong.** Check them against the goggles.

The viewer copies instrument pixels from the goggles' shared picture. This can preserve colors, dark outlines and highlighted readouts. The goggles can send different icons to Liveview or leave some out. The viewer has no separate DJI font or instrument list to fill in missing details.

**USB OSD / Unverified** means the viewer joined the shared stream without all its earlier pictures. Two decoders now agree, but numbers and symbols can still be missing or wrong. **Check image / USB OSD unverified** also warns that the native camera picture may be damaged or missing reference frames. Both warnings stay visible with statistics hidden. **Do not use for FPV flying.** Read the instruments in the goggles. If the window is too small for the warning, enlarge it to see the overlay. Raw, recordings and USB fallback exclude these provisional graphics.

### If the OSD disappears after switching sources or resizing

**Native only / Waiting for clean OSD** means the native camera picture is available while the viewer waits for usable graphics. Release the mouse button after a resize. Drawing can pause during a drag. The viewer stops using shared pictures more than 120 ms old, measured from arrival on the PC.

When you return from Wi-Fi to **Visor Native USB**, the viewer remembers the **OSD** checkbox. If it was on, the second USB feed restarts. Leave the viewer connected if the title says **USB OSD waiting for a keyframe.** The image may refresh gradually. The viewer can show a marked overlay if two independent decodes agree. Some streams never reach that point. A normal shared picture takes priority as soon as it is available.

Without a first usable picture, the viewer normally retries after four seconds. While video continues without a keyframe it can wait up to 30 seconds. It keeps the connection longer while the unverified overlay continues to update. Once normal graphics are working, a one-second loss triggers a retry of just the shared USB feed. Native playback and recording continue.

If the message persists, check both goggles settings in step 3 and close other viewers. You can save **OSD** off and then on again without changing the connection settings. **R** reconnects both feeds and can split a recording. See [USB overlay checks](programmers_guide.md#tcpv-12-osd).

**To check a missing icon**, keep the aircraft disarmed. In Diagnostics press **L** to start logging. In **DJI Standard Wi-Fi**, note what the full shared picture actually shows. Return to **Visor Native USB** with **OSD** on and allow at least 30 seconds. Check the same icon against a still scene, then a moving scene. Try a wide window to check the side indicators. Press **L** again to save the log. Include a photo or screenshot of the viewer when reporting a missing symbol. A native recording omits the overlay. See the [OSD checks](programmers_guide.md#tcpv-12-osd).

### If USB switches to the shared picture

Only **Visor Native USB** uses this fallback. After two seconds without usable native pictures, the viewer shows the full shared H.264 picture if available. It can include the goggles' own graphics **even with OSD off**. A persistent failure to draw the hybrid overlay can also trigger fallback. If the shared feed is unavailable, any working native picture continues.

This warning appears on the video for five seconds from the first displayed fallback picture and again on each fallback reconnection. No dialog opens.

> **Fell back to high-latency UDP stream because the native stream was unavailable.**  
> **Do not use this high-latency stream for fpv flying.**

Fallback runs in **Diagnostics**. It interrupts Raw and blocks re-entry while active. USB recording stays native-only and never includes fallback video. Your source, OSD setting and PC network stay unchanged.

The viewer keeps retrying native video. When it switches back from the shared picture, **Native/Hybrid mode recovered.** appears on the video for one second. With OSD off you get native video. With OSD on the graphics may take a moment to reappear. Switching to Raw keeps the remaining message time. See [chapter 8B on USB fallback](programmers_guide.md#tcpv-fallback).

### Use an existing TCP server

Choose **Custom TCP**, enter the server's IPv4 address and TCP port, then click **Save**. Use a server that sends a raw Annex B HEVC stream. This input has no hybrid OSD switch. When you return to Visor Native USB, the viewer remembers your USB OSD choice.

### Adjust the image in Diagnostics

Press **P** and choose **Image settings** to see a live preview. **Adjustments** switches all effects off or restores your previous combination. Each effect has its own switch. **Crop edges** controls all four crops together. Switching an effect off skips its processing and keeps its values. Editing a value or selecting a different color table turns on that effect and **Adjustments**. **Reset image** restores the defaults and turns adjustments off.

| Control | How to use it |
|---|---|
| Lens correction | Aim at a grid or door frame. Start at 0% and increase the value to straighten barrel distortion across the picture. Try negative values if lines bend the other way. The range is -100% to +100%. |
| Edge correction | Start at 0%. Adjust from -100% to +100% to fine-tune lines near the corners. You can use this with Lens correction at 0%. Use the four crop controls below to trim the picture. |
| Zoom | Start at 100%. Increase toward 300% to hide dark corners. This trims more of the scene. |
| Crop edges (Left, Right, Top, Bottom) | Each value removes 0 to 45% of that dimension from the chosen edge. The remaining image keeps its proportions. |
| Color LUT | Applies a color lookup table to the picture. Color LUT is off by default. Try `Mild contrast.cube` for a little extra contrast or `Shadow lift.cube` to brighten dark areas. Switch **Color LUT** off to compare without changing your crop. |

**If the corners still bend**, switch off **Zoom** and **Crop edges** so the full grid is visible. Adjust Lens correction first, then Edge correction in small steps. At high positive settings you may see **Edge correction limited to prevent folding at the corners.** Lower Lens correction to allow more positive Edge correction. The viewer keeps both numbers.

**For a square screen with a 4:3 camera**, enable **Crop edges** and set **Left** and **Right** to **12.5%** each. Leave **Top** and **Bottom** at **0%** and **Zoom** at **100%**. A 1440 x 1080 picture then shows the middle 1080 x 1080. If you only want to hide black corners, try a smaller zoom increase with all crops at zero.

**Use your own color table.** Put a 3D `.cube` file in `LUTs` beside the EXE, then reopen **Image settings** to refresh the list. Click the arrows next to the filename or use **Left** and **Right** with the file selector focused. Use a [3D table](programmers_guide.md#tcpv-color-lut) for standard dynamic range video, with 2 to 65 entries per axis, RGB inputs from 0 to 1 and a file size up to 16 MiB. If the chosen file is missing or invalid, select another file or switch off **Color LUT**.

**Save** keeps both Properties pages. Closing Properties with **X** or exiting the viewer keeps the last valid image edits. **Cancel** or **Esc** discards the preview. The saved switches, numbers and filename apply to all sources when you restart.

**For minimum processing**, turn off **Adjustments**. This skips the entire image adjustment pass. To keep other effects active, switch off just **Color LUT**. The viewer skips the color lookup and continues processing the remaining effects. The difference in displayed delay depends on the PC and monitor.

**F** gives you fullscreen Diagnostics with adjustments. **Space** enters Raw, which always bypasses them. Returning to Diagnostics restores your view. Recordings keep the original video. The extracted hybrid OSD and viewer warnings keep their original colors and positions. Graphics already in a Wi-Fi or USB fallback picture change with the image and can be cropped out. See [how image adjustments work](programmers_guide.md#tcpv-framing).

### Controls and recordings

| Default key | Action |
|---|---|
| **P** | Open Properties to change the image, source, connection settings, OSD, statistics or shortcuts. From Raw, this first returns to Diagnostics. Save remembers your choices. Esc cancels. |
| **Space** | Toggle fullscreen Raw and Diagnostics when video is fresh and eligible. Wi-Fi pauses and recovery previews stay in Diagnostics. Raw retains its 120 ms freshness check. Raw keeps the selected video and any normally decoded hybrid overlay, stops recording and pauses frame logging. |
| **F**, **I** | Toggle fullscreen Diagnostics or live statistics. |
| **V** | Start or stop a recording in `recordings`. USB records native video without the extracted OSD. Wi-Fi records the shared picture. The viewer's own text is never recorded. |
| **L** | Start or stop a log in `logs`. The ZIP includes a summary and timing tables. It includes connection addresses and no video. |
| **K**, **R** | Disconnect or retry. For a fresh Wi-Fi connection, use **K**, wait for **Disconnected**, then press **R**. |
| **Q** or **Esc** | Quit from Diagnostics. Alt+F4 closes the active window. |

Each source remembers its connection settings. Changing source, address, port or buffer restarts input and splits an active recording. An active diagnostic log continues. **Wi-Fi paused** means the picture and its instruments are stale. **CHECK IMAGE** or **VERIFY PICTURE** means the picture may be unreliable. Allow a clean reference picture to arrive. If USB video is waiting for settings, restart the disarmed air unit with the viewer open.

To keep existing preferences, close the viewer and copy `settings\preferences.json` into the new release's `settings` folder. Copy any custom `.cube` files into the new `LUTs` folder as well. Older preferences retain their existing adjustments with Edge correction at 0% and Color LUT off. The old **Goggles OSD (USB)** and **Hybrid OSD (USB)** selections both reopen as native USB with hybrid OSD.

If nothing opens, check for an existing viewer or look in `logs\last-error.txt`. Duplicate starts exit quietly. To start directly in Wi-Fi mode with console messages, open PowerShell beside the EXE and run

```powershell
& ".\TCP_VS_debug.cmd" --source wifi
```

Use `--native` for USB with the hybrid overlay off, `--osd` or `--hybrid` for USB with it on, and `--source tcp` for Custom TCP. Both USB choices allow automatic fallback. Close one viewer before starting another.

If the dragon stays on screen, read the message beneath it and check the source in **Properties**. Press **R** to retry. For a missing picture, follow the [Wi-Fi checks](programmers_guide.md#tcpv-12-wifi) or [USB checks](programmers_guide.md#tcpv-12-usb). If the camera picture is moving but the instruments are missing, start with the [OSD checks](programmers_guide.md#tcpv-12-osd).
