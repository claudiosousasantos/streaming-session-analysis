import json
import numpy as np
import pandas as pd

rs = np.random.RandomState(3)

catalog = {
    "movie-42": ("Space Run", 5400),
    "show-7-e1": ("Night Shift S1E1", 1500),
    "movie-99": ("Harbor", 7200),
}

# (session, user, content, device, os, app_version, actions)
# actions: (seconds_since_start, type, skip_to)
scenarios = [
    ("s1", "u1", "movie-42", "tv", "tizen", "2.1", [(0, "play", None), (90, "skip", 150), (600, "pause", None), (720, "resume", None), (3000, "stop", None)]),
    ("s2", "u2", "show-7-e1", "phone", "ios", "2.1", [(0, "play", None), (1500, "ended", None)]),
    ("s3", "u3", "movie-99", "web", "chrome", "1.4", [(0, "play", None), (95, "skip", 160), (300, "pause", None), (330, "resume", None), (900, "pause", None), (1500, "resume", None), (1800, "stop", None)]),
    ("s4", "u4", "movie-42", "tv", "tizen", "2.1", [(0, "play", None), (30, "skip", 60), (200, "skip", 500), (400, "stop", None)]),
    ("s5", "u5", "show-7-e1", "phone", "android", "2.1", [(0, "play", None)]),
    ("s6", "u6", "movie-99", "tv", "webos", "2.1", [(0, "play", None), (1200, "pause", None)]),
    ("s7", "u1", "show-7-e1", "web", "firefox", "1.4", [(0, "play", None), (88, "skip", 148), (1440, "ended", None)]),
    ("s8", "u7", "movie-42", "tv", "tizen", "2.1", [(0, "play", None), (50, "pause", None), (2000, "resume", None), (2500, "stop", None)]),
    ("s9", "u8", "movie-99", "phone", "ios", "2.1", [(0, "play", None), (5, "skip", 95), (3000, "skip", 6100), (4100, "ended", None)]),
    ("s10", "u2", "movie-42", "phone", "ios", "2.1", [(0, "play", None), (45, "stop", None)]),
    ("s11", "u3", "show-7-e1", "tv", "tizen", "2.1", [(0, "play", None), (92, "skip", 152), (400, "pause", None), (420, "resume", None), (1390, "stop", None)]),
    ("s12", "u4", "movie-99", "tv", "webos", "2.1", [(0, "play", None), (4000, "stop", None)]),
]

events = []
eid = 0
base = int(pd.Timestamp("2024-03-01 18:00:00", tz="UTC").timestamp())

for n, (sid, user, content, device, os_name, version, actions) in enumerate(scenarios):
    start = base + n * 7200
    pos = 0.0
    last_t = 0
    playing = False

    for t, kind, skip_to in actions:
        if playing:
            pos += t - last_t                      # the playhead moves while playing
        last_t = t
        eid += 1
        ts_seconds = start + t

        if version.startswith("1."):               # old app: ISO text timestamps
            ts_value = pd.Timestamp(ts_seconds, unit="s", tz="UTC").strftime("%Y-%m-%dT%H:%M:%SZ")
        else:                                      # new app: epoch milliseconds
            ts_value = ts_seconds * 1000 + int(rs.randint(0, 1000))

        ev = {"event_id": "e%03d" % eid, "ts": ts_value, "user": user, "session": sid, "content": content,
              "type": kind, "pos": round(pos, 1), "device": {"type": device, "os": os_name}, "app": version}
        if version.startswith("2."):
            ev["net"] = {"kbps": int(rs.choice([1200, 2500, 4500, 8000]))}
        if kind == "skip":
            ev["to"] = float(skip_to)
            pos = float(skip_to)                   # the playhead jumps
        events.append(ev)

        if kind in ("play", "resume"):
            playing = True
        elif kind in ("pause", "stop", "ended"):
            playing = False

extra = [
    {"event_id": "e900", "ts": base + 5 * 7200 + 700, "user": "u6", "session": "s6", "content": "movie-99", "type": "buffering", "pos": 700.0, "device": {"type": "tv", "os": "webos"}, "app": "2.1"},
    {"event_id": "e901", "ts": base + 2 * 7200 + 700, "user": "u3", "session": "s3", "content": "movie-99", "type": "buffering", "pos": 600.0, "device": {"type": "web", "os": "chrome"}, "app": "1.4"},
    {"event_id": "e902", "ts": (base + 100) * 1000, "user": "u9", "content": "movie-42", "type": "play", "pos": 0.0, "device": {"type": "tv", "os": "tizen"}, "app": "2.1"},
]
events.extend(extra)
events.extend([dict(events[3]), dict(events[10]), dict(events[20])])     # duplicate deliveries

order = rs.permutation(len(events))
events = [events[i] for i in order]                                      # shuffle

lines = [json.dumps(e) for e in events]
lines.insert(7, '{"event_id": "e777", "ts": 1709316000000, "user": "u1", "sess')   # truncated line
lines.insert(15, "this line is not JSON at all")
lines.insert(30, "")

with open("events.jsonl", "w") as f:
    f.write("\n".join(lines) + "\n")

json.dump({k: {"title": v[0], "duration_sec": v[1]} for k, v in catalog.items()}, open("catalog.json", "w"))

print(len(lines), len(events))   # 50 47