# TCP Video Streamer 3.0.3 quick start

Use the full Windows release ZIP. GitHub's source download does not include the executable. You need Windows 10 or 11 x64, Direct3D 11 and hardware video decoding.

**Keep the aircraft disarmed during setup. Use the goggles for flying.**

Extract the ZIP to a writable folder. Keep `_app` and `LUTs` beside `TCP Video Streamer.exe`. Close other video viewers, then follow one connection method below.

## USB with Visor

1. Leave the air unit off. Power on the DJI Goggles 3 with firmware version v01.00.1600, enable the (paid) **[Visor Native Video Output](https://visor.technology/#:~:text=Native%20Video%20Output)** or compatible free mod and connect the goggles to the PC with a USB data cable.
2. Open **TCP Video Streamer.exe**. Press **P** for Properties and select **Visor Native USB**. Use `192.168.60.2`, TCP port `9100` and buffer `0`. Leave **OSD** off and click **Save**.
3. Power on the air unit. Move the camera and confirm the picture moves on the PC.

**To add flight information**, enable **Share Liveview to Mobile Device via Wi-Fi** and **Settings > Camera > Advanced Camera Settings > Camera View Recording** in the goggles. The PC stays on USB. Press **P**, turn on **OSD** and click **Save**. Check the readings against the goggles.

## Wi-Fi without Visor

1. Confirm live video in the goggles and enable **Share Liveview to Mobile Device via Wi-Fi**.
2. **If you already know the password, skip to step 4.** Otherwise, connect your iPhone to the goggles over Wi-Fi through **DJI Fly**. Wait for live video on the phone.
3. While still connected, open **Settings > Wi-Fi** on the iPhone. Tap the **(i)** next to the goggles' network, then tap **Password**. Use Face ID, Touch ID or your passcode to reveal it. Note the network name and password.
4. Disconnect the iPhone from the goggles. In Windows, join the same Wi-Fi network using that password. Stay connected even if Windows reports no internet.
5. Open **TCP Video Streamer.exe**. Press **P**, select **DJI Standard Wi-Fi** and click **Save**. Use `192.168.2.1`, UDP port `9003` and buffer `0`.

**Wi-Fi video has high latency. Do not use it for FPV flying.** If you see **Wi-Fi paused**, the picture and readings are stale.

## Custom TCP server

Start your raw Annex B HEVC server. Open **TCP Video Streamer.exe**, press **P**, select **Custom TCP**, enter the server address and TCP port, then click **Save**.

## No picture?

- **Nothing opens.** Check for an existing viewer window, then look in `logs\last-error.txt`.
- **USB.** Check that Windows detects a DJI network adapter. If the viewer is waiting for video settings, restart the disarmed air unit with the viewer open. [USB checks](programmers_guide.md#tcpv-12-usb)
- **Wi-Fi.** Check that Windows is still connected to the goggles and sharing is enabled. Press **R** to retry. [Wi-Fi checks](programmers_guide.md#tcpv-12-wifi)
- **Video works but flight information is missing.** [Check the OSD settings](programmers_guide.md#tcpv-12-osd)
