"""Build a small text report from the completed CSV logs."""

import csv
from collections import deque
from statistics import median

from telemetry import pct
from paths import BUILD, FILE_PREFIX, TITLE


def report(folder):
    def rows(file):
        with (folder / (file + ".csv")).open(encoding="utf-8", newline="") as f:
            yield from csv.DictReader(f)

    by_session = {}
    for row in rows("frames"):
        if row["flip_end_ms"]:
            session = row["session"]
            if session not in by_session:
                if len(by_session) >= 5:
                    del by_session[next(iter(by_session))]
                by_session[session] = deque(maxlen=1200)
            by_session[session].append(row)
    events = list(rows("events"))
    sources = [e["event"].split(" | ", 1)[1] for e in events
               if e["event"].startswith("Video source | ")]
    source = " -> ".join(dict.fromkeys(sources)) or "Video capture"
    out = [
        TITLE.upper() + "     /     " + source,
        "Viewer build " + BUILD,
        folder.name,
        "",
        "Times in ms. The local measurement begins with the first slice read",
        "and ends when the display call returns. The monitor is outside it.",
        "",
    ]
    labels = [
        e["event"]
        for e in events
        if e["event"].startswith(
            ("GPU path:", "GPU fallback:", "GPU timing", "GPU test:", "GPU results:")
        )
    ]
    if labels:
        out.extend(labels)
        out.append("")
    switches = [e["event"] for e in events if e["event"].startswith("Raw ")]
    if switches:
        out += ["Mode changes (Raw video has no frame statistics)"] + switches + [""]
    fallback = [e for e in events if e["event"].startswith("USB fallback")]
    if fallback:
        out += ["Shared UDP over USB (last 12 events). Frame timings and recordings cover primary video only."]
        out += [f"{e['t_ms']} ms    {e['event']}" for e in fallback[-12:]] + [""]
    recording = [
        e["event"]
        for e in events
        if e["event"].startswith(("Recording ", "Saved " + FILE_PREFIX, "No keyframe recorded"))
    ]
    if recording:
        out += ["Recordings stay in the recordings folder."] + recording + [""]
    if not by_session:
        out.append(
            "No primary picture presented during logging. Review events.csv for connection and display changes."
        )

    def stats(label, arr):
        out.append("%-26s %8.2f %8.2f" % (label, median(arr), pct(arr, 0.95)))

    for sid, frames in by_session.items():
        clean = [r for r in frames if r["synced"] == "1" and r["corrupt"] == "0"]
        used = clean or frames
        out += [
            "Session "
            + sid
            + "    /    last "
            + str(len(frames))
            + " presented images",
            (
                "Using %d images after a keyframe" % len(clean)
                if clean
                else "Provisional only. No synchronized images in this window."
            ),
            "Decoder    " + ("Hardware" if used[-1]["hardware"] == "1" else "CPU"),
            "                             median      p95",
        ]

        cols = "first_ms last_ms boundary_ms submit_ms decoded_ms draw_start_ms flip_end_ms".split()
        labels = [
            "Read span",
            "Boundary wait",
            "Decode queue",
            "Decoder residence",
            "Ready for display",
            "Draw + flip",
        ]
        for label, left, right in zip(labels, cols, cols[1:]):
            stats(label, [float(r[right]) - float(r[left]) for r in used])
        stats("Local total", [float(r["first_to_flip_ms"]) for r in used])
        pending = [int(r["unread_B"]) / 1024 for r in used if int(r["unread_B"]) >= 0]
        if pending:
            stats("TCP unread (KiB)", pending)
        out.append("")
    notices = [
        e["event"]
        for e in events
        if e["event"].startswith(
            (
                "Fell 40",
                "Graphics decoding failed",
                "D3D11 unavailable",
                "First picture decoded",
                "No usable graphics",
            )
        )
    ]
    for msg in notices:
        out.append(msg)
    for e in events:
        if e["event"].startswith("Cut tail:"):
            out.append(e["event"])
    secs = list(rows("seconds"))
    active = [row for row in secs if float(row["decode_fps"]) > 0]
    if active:
        out += [
            "",
            "Per-second samples during decoding (includes startup and reconnects)",
            "Median rate %.2f Mbps, decoded %.1f fps, presented %.1f fps"
            % tuple(
                median(float(row[k]) for row in active)
                for k in ["Mbps", "decode_fps", "shown_fps"]
            ),
            "Last socket capacity %s B, peak sampled input queue %s frames"
            % (active[-1]["rcvbuf_B"], max(int(row["fifo_frames"]) for row in active)),
            "Decoder errors %s, skipped decoded images %s in this capture at last sample"
            % (secs[-1]["decoder_errors"], secs[-1]["skipped_total"]),
        ]
    if any("Wi-Fi" in name for name in sources):
        timing = sum(e["event"].startswith("Wi-Fi timing ") for e in events)
        prior = sum(e["event"].startswith("Wi-Fi history ") for e in events)
        out += ["", "Wi-Fi receive timing in events.csv",
                f"{timing} current intervals and {prior} earlier intervals.",
                "Socket wait bounds apply only to covered reads, from the last observed",
                "empty socket. Delay before the socket is outside this measurement."]
        out += ["", "Wi-Fi transport (cumulative per connection, sampled once per second)"]
        links = {row["session"]: row for row in secs if int(row.get("wifi_packets", 0))}
        for sid, row in links.items():
            out += [f"Session {sid}    {row['wifi_packets']} packets    "
                    f"{row['wifi_gap_events']} gaps    {row['wifi_recovered']} recovered    "
                    f"{row['wifi_rejected']} rejected"]
        out += [e["event"] for e in events if e["event"].startswith("Wi-Fi session ")]
    if any("Hybrid OSD" in name for name in sources):
        out += ["", "Hybrid OSD transport (cumulative per connection, sampled once per second)"]
        links = {(row["session"], row["osd_session"]): row for row in secs
                 if int(row.get("osd_packets", 0))}
        for (sid, oid), row in links.items():
            out += [f"Session {sid} / OSD {oid}    {row['osd_packets']} packets    "
                    f"{row['osd_gap_events']} gaps    {row['osd_recovered']} recovered    "
                    f"{row['osd_rejected']} rejected"]
        hybrid = [e["event"] for e in events if e["event"].startswith("Hybrid USB session ")]
        if hybrid:
            out += ["Hybrid timing measures native video. OSD age starts at the PC.", hybrid[-1]]
    out += [
        "",
        "Rows use separate percentiles and need not add up. TCP unread is a",
        "snapshot after the boundary read. It excludes data still in transit.",
        "Confirm physical delay with a high-speed camera. Bench use only.",
    ]
    (folder / "Summary.txt").write_text("\n".join(out) + "\n", encoding="utf-8")
