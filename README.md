# Streaming Session Analysis

A Python script that turns a messy log of video playback events (play, pause, resume, skip, stop) into one row per viewing session, measuring watch time, pauses, skips, and how each session ended.

## Files
- `make_events.py`: creates a sample event log (`events.jsonl`) and a content catalog (`catalog.json`), with problems built in on purpose
- `analyze_events.py`: reads the log and analyzes it

**Problems built into the sample log:** a cut-off JSON line, a line that isn't JSON, a blank line, duplicate deliveries, events out of order, two timestamp formats (epoch milliseconds from the new app, ISO text from the old app), an event with no session ID, and event types the analysis doesn't use (buffering).

## How it works
1. **Read safely:** parse line by line, and count unreadable and blank lines instead of crashing
2. **Flatten the nested fields** (device, network speed) with `json_normalize`
3. **Validate:** drop events with missing required fields or unknown types, and count them
4. **Parse timestamps in two formats:** numeric values as epoch milliseconds and text values as ISO dates, combined into one UTC column
5. **Remove duplicate deliveries** by event ID, and **sort each session's events by time** (reporting the out-of-order steps before and after)
6. **Replay each session as a small state machine:** track when playing started and stopped to add up watch time, time spent paused, the number of pauses and skips, seconds skipped, the furthest position reached, and the last event
7. **Join the catalog** for titles and durations, calculate watched and reached percentages, and classify each session as FINISHED, NEARLY FINISHED (reached 95%+), STOPPED EARLY, BOUNCE (under 60 seconds watched), LEFT PAUSED, or UNCLOSED (no stop event)
8. **Skip patterns** by position (minute buckets) and quick summaries by device

## Example results (sample data)

50 lines were read: 47 parsed, 2 unreadable, 1 blank. Then 1 event with missing fields, 2 with unknown types, and 3 duplicates were removed, leaving **41 clean events**. Out-of-order steps: 14 before sorting, 0 after.

| Session | Title | Device | Watched | Pauses | Skips | Reached | Outcome |
|---------|-------|--------|---------|--------|-------|---------|---------|
| s1 | Space Run | tv | 2,880 s | 1 | 1 | 54.4% | STOPPED EARLY |
| s2 | Night Shift S1E1 | phone | 1,500 s | 0 | 0 | 100% | FINISHED |
| s3 | Harbor | web | 1,170 s | 2 | 1 | 17.2% | STOPPED EARLY |
| s4 | Space Run | tv | 400 s | 0 | 2 | 13.0% | STOPPED EARLY |
| s5 | Night Shift S1E1 | phone | 0 s | 0 | 0 | 0% | UNCLOSED |
| s6 | Harbor | tv | 1,200 s | 1 | 0 | 16.7% | LEFT PAUSED |
| s7 | Night Shift S1E1 | web | 1,440 s | 0 | 1 | 100% | FINISHED |
| s8 | Space Run | tv | 550 s | 1 | 0 | 10.2% | STOPPED EARLY |
| s9 | Harbor | phone | 4,100 s | 0 | 2 | 100% | FINISHED |
| s10 | Space Run | phone | 45 s | 0 | 0 | 0.8% | BOUNCE |
| s11 | Night Shift S1E1 | tv | 1,369 s | 1 | 1 | 95.3% | NEARLY FINISHED |
| s12 | Harbor | tv | 4,000 s | 0 | 0 | 55.6% | STOPPED EARLY |

- **Outcomes:** 5 stopped early, 3 finished, 1 bounce, 1 nearly finished, 1 left paused, 1 unclosed
- **Skip pattern:** four sessions jumped about 60 to 65 seconds forward at around the 1:30 mark, the kind of pattern a "skip intro" button would address
- **Watch time (closed sessions):** average 28.3 minutes, median 22.8 minutes
- **Session s9** watched only 56.9% but *reached* 100%, because the viewer skipped over 3,100 seconds, which is why the script tracks watched and reached separately

## How to run
```bash
python make_events.py
python analyze_events.py
```
This creates `events.jsonl`, `catalog.json`, and `session_summary.csv` in the same folder.

## What I learned
- Reading JSON Lines safely with `try/except` per line, and counting what failed
- Flattening nested JSON with `json_normalize`
- Handling two timestamp formats in one column: `to_numeric(errors="coerce")`, converting each group, and combining with `fillna`
- Why event logs arrive duplicated and out of order, and how to fix both
- Replaying events as a state machine with `itertuples()`, keeping state such as "playing since"
- The difference between watched time and position reached
- Classifying outcomes with ordered rules
- Summarizing with named aggregations, including a `lambda`

## Limitations
- **Sample data only.**
- Watch time comes from event timestamps sent by the devices, not from measured playback.
- An unclosed session has unknown watch time, but the device table counts it as 0 seconds.
- Buffering events are dropped as an unknown type.
- A rewind (skipping backwards) would count as negative skipped time.
- Averages per skip bucket can hide differences between individual skips.
- Only two timestamp formats are recognized. A timestamp in seconds would be misread as milliseconds.

## Dependencies
Requires NumPy and pandas:
```bash
pip install numpy pandas
```
