import json
import pandas as pd

# ---------- 1. Read the JSON Lines file safely ----------
records = []
bad_lines = 0
blank_lines = 0

with open("events.jsonl") as f:
    for line in f:
        line = line.strip()
        if line == "":
            blank_lines += 1
            continue
        try:
            records.append(json.loads(line))
        except json.JSONDecodeError:
            bad_lines += 1

print(f"Lines parsed: {len(records)} | unreadable: {bad_lines} | blank: {blank_lines}")

# ---------- 2. Flatten the nested fields ----------
df = pd.json_normalize(records)
df = df.rename(columns={"device.type": "device_type", "device.os": "device_os", "net.kbps": "net_kbps"})

# ---------- 3. Validate ----------
required = ["event_id", "ts", "user", "session", "content", "type"]
missing_required = df[required].isnull().any(axis=1)
df = df[~missing_required]

valid_types = {"play", "pause", "resume", "skip", "stop", "ended"}
unknown_type = ~df["type"].isin(valid_types)
print(f"Missing required fields: {missing_required.sum()} | unknown event types: {unknown_type.sum()}")
df = df[~unknown_type]

# ---------- 4. Timestamps in two formats ----------
ts_number = pd.to_numeric(df["ts"], errors="coerce")
time_from_ms = pd.to_datetime(ts_number, unit="ms", utc=True)
time_from_text = pd.to_datetime(df["ts"].where(ts_number.isnull()), errors="coerce", utc=True)
df["time"] = time_from_ms.fillna(time_from_text)

# ---------- 5. Duplicates and ordering ----------
before = len(df)
df = df.drop_duplicates(subset="event_id")
duplicates = before - len(df)

backwards_before = (df.groupby("session")["time"].diff().dt.total_seconds() < 0).sum()
df = df.sort_values(["session", "time"]).reset_index(drop=True)
backwards_after = (df.groupby("session")["time"].diff().dt.total_seconds() < 0).sum()

print(f"Duplicates removed: {duplicates} | out-of-order steps: {backwards_before} before sorting, {backwards_after} after")
print(f"Clean events: {len(df)}")

# ---------- 6. Replay each session ----------
rows = []

for session_id, g in df.groupby("session"):
    playing_since = None
    paused_since = None
    watch = 0.0
    pause_time = 0.0
    pauses = 0
    skips = 0
    skipped = 0.0
    max_pos = 0.0
    last_type = None

    for e in g.itertuples():
        max_pos = max(max_pos, e.pos)

        if e.type in ("play", "resume"):
            if paused_since is not None:
                pause_time += (e.time - paused_since).total_seconds()
                paused_since = None
            playing_since = e.time

        elif e.type in ("pause", "stop", "ended"):
            if playing_since is not None:
                watch += (e.time - playing_since).total_seconds()
                playing_since = None
            if e.type == "pause":
                pauses += 1
                paused_since = e.time

        elif e.type == "skip":
            skips += 1
            skipped += e.to - e.pos
            max_pos = max(max_pos, e.to)

        last_type = e.type

    rows.append({
        "session": session_id,
        "user": g["user"].iloc[0],
        "content": g["content"].iloc[0],
        "device_type": g["device_type"].iloc[0],
        "events": len(g),
        "watch_sec": watch,
        "pause_sec": pause_time,
        "pauses": pauses,
        "skips": skips,
        "skipped_sec": skipped,
        "max_pos": max_pos,
        "last_event": last_type,
        "unclosed": playing_since is not None,
    })

sessions = pd.DataFrame(rows)

# ---------- 7. Add the catalog and classify outcomes ----------
catalog = json.load(open("catalog.json"))
cat = pd.DataFrame(catalog).T.rename_axis("content").reset_index()
sessions = pd.merge(sessions, cat, on="content", how="left")

sessions["watched_pct"] = (sessions["watch_sec"] / sessions["duration_sec"] * 100).round(1)
sessions["reached_pct"] = (sessions["max_pos"] / sessions["duration_sec"] * 100).clip(upper=100).round(1)
sessions[["watch_sec", "pause_sec", "skipped_sec", "max_pos"]] = sessions[["watch_sec", "pause_sec", "skipped_sec", "max_pos"]].round(0)


def outcome(row):
    if row["unclosed"]:
        return "UNCLOSED (no stop event)"
    elif row["last_event"] == "ended":
        return "FINISHED"
    elif row["last_event"] == "pause":
        return "LEFT PAUSED"
    elif row["watch_sec"] < 60:
        return "BOUNCE (under 60s)"
    elif row["reached_pct"] >= 95:
        return "NEARLY FINISHED"
    else:
        return "STOPPED EARLY"


sessions["outcome"] = sessions.apply(outcome, axis=1)

print("\nSESSIONS")
print(sessions[["session", "title", "device_type", "watch_sec", "pauses", "pause_sec", "skips", "skipped_sec",
                "watched_pct", "reached_pct", "outcome"]].to_string(index=False))

print("\nOUTCOMES")
print(sessions["outcome"].value_counts())

# ---------- 8. Skip patterns ----------
skips = df[df["type"] == "skip"].copy()
skips["jump_sec"] = skips["to"] - skips["pos"]
skips["from_bucket"] = (skips["pos"] // 60 * 60).astype(int)

print("\nSKIPS BY POSITION (minute buckets)")
print(skips.groupby("from_bucket").agg(skips=("session", "count"), avg_jump_sec=("jump_sec", "mean")).round(1))

# ---------- 9. Quick summary ----------
closed = sessions[~sessions["unclosed"]]
print(f"\nAverage watch time (closed sessions): {closed['watch_sec'].mean() / 60:.1f} min | "
      f"median: {closed['watch_sec'].median() / 60:.1f} min")

print("\nBY DEVICE")
print(sessions.groupby("device_type").agg(
    sessions=("session", "count"),
    avg_watch_min=("watch_sec", lambda s: s.mean() / 60),
    skips=("skips", "sum"),
).round(1))

sessions.to_csv("session_summary.csv", index=False)