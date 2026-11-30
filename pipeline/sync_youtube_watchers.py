#!/usr/bin/env python3
"""Incrementally archive watched YouTube sources as timestamped wiki notes.

The presence of a Markdown note containing the video ID is the durable state.
Videos are completed one at a time, so interrupted runs safely resume without
discarding completed work. English creator captions are preferred, followed by
YouTube automatic captions.
"""

from __future__ import annotations

import argparse
import fcntl
import html
import json
import re
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "pipeline" / "youtube_watch_sources.json"
YTDLP = Path("/opt/homebrew/bin/yt-dlp")
LOCK = ROOT / ".context" / "youtube-watcher.lock"
STATE = ROOT / ".context" / "youtube-watcher-state.json"

SPACE_RE = re.compile(r"\s+")
CUE_RE = re.compile(r"\[(?:music|applause|laughter|cheering|singing|__+)[^\]]*\]", re.I)


def run(command: list[str], *, timeout: int = 1800) -> subprocess.CompletedProcess[str]:
    return subprocess.run(command, check=True, text=True, capture_output=True, timeout=timeout)


def ytdlp_json(url: str, *, flat: bool = False, playlist_end: int | None = None) -> dict:
    command = [str(YTDLP), "--dump-single-json", "--no-warnings"]
    if flat:
        command.append("--flat-playlist")
    else:
        command += ["--skip-download", "--no-playlist"]
    if playlist_end:
        command += ["--playlist-end", str(playlist_end)]
    command.append(url)
    return json.loads(run(command).stdout)


def clean_caption(text: str) -> str:
    text = html.unescape(text).replace(">>", " ")
    return SPACE_RE.sub(" ", CUE_RE.sub(" ", text)).strip()


def timestamp(milliseconds: int) -> str:
    seconds = max(0, milliseconds // 1000)
    hours, seconds = divmod(seconds, 3600)
    minutes, seconds = divmod(seconds, 60)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d}"


def caption_blocks(payload: dict) -> list[tuple[int, str]]:
    cues: list[tuple[int, str]] = []
    previous = ""
    for event in payload.get("events", []):
        text = clean_caption("".join(segment.get("utf8", "") for segment in event.get("segs", [])))
        if not text or text == previous:
            continue
        cues.append((int(event.get("tStartMs", 0)), text))
        previous = text

    blocks: list[tuple[int, str]] = []
    block_start: int | None = None
    block_text: list[str] = []
    words = 0
    for start, text in cues:
        if block_start is None:
            block_start = start
        if block_text and (start - block_start >= 45_000 or words + len(text.split()) > 120):
            blocks.append((block_start, " ".join(block_text)))
            block_start, block_text, words = start, [], 0
        block_text.append(text)
        words += len(text.split())
    if block_text and block_start is not None:
        blocks.append((block_start, " ".join(block_text)))
    return blocks


def safe_filename(title: str) -> str:
    cleaned = re.sub(r'[<>:"/\\|?*]', "", title).strip(". ")
    return (cleaned[:180] or "untitled").rstrip()


def yaml_value(value: object) -> str:
    return json.dumps(value, ensure_ascii=False)


def existing_note(video_id: str) -> Path | None:
    suffix = f"[{video_id}].md"
    for root_name in ("Messages", "FLOW", "Marriage Wiki"):
        root = ROOT / root_name
        if not root.exists():
            continue
        for path in root.rglob("*.md"):
            if path.name.endswith(suffix):
                return path
    return None


def list_videos(source: dict) -> list[dict]:
    payload = ytdlp_json(
        source["url"], flat=True,
        playlist_end=int(source.get("scan_limit") or 0) or None,
    )
    entries = []
    for entry in payload.get("entries") or []:
        video_id = entry.get("id")
        if not video_id:
            continue
        entries.append({
            "id": video_id,
            "title": entry.get("title"),
            "url": f"https://www.youtube.com/watch?v={video_id}",
        })
    return entries


def download_caption(video_id: str, url: str, directory: Path) -> tuple[Path, str]:
    template = directory / f"{video_id}.%(ext)s"
    command = [
        str(YTDLP), "--skip-download", "--write-subs", "--write-auto-subs",
        "--sub-langs", "en-orig,en", "--sub-format", "json3",
        "--no-warnings", "--no-progress", "--no-playlist",
        "-o", str(template), url,
    ]
    run(command)
    originals = sorted(directory.glob(f"{video_id}.en-orig.json3"))
    english = sorted(directory.glob(f"{video_id}.en.json3"))
    matches = originals or english or sorted(directory.glob(f"{video_id}.*.json3"))
    if not matches:
        raise RuntimeError("no English captions were available")
    method = "youtube_auto_captions" if originals else "youtube_captions"
    return matches[0], method


def write_note(source: dict, metadata: dict, caption_path: Path, method: str) -> tuple[Path, int]:
    video_id = metadata["id"]
    title = metadata.get("title") or video_id
    url = metadata.get("webpage_url") or f"https://www.youtube.com/watch?v={video_id}"
    published_raw = metadata.get("upload_date") or metadata.get("release_date")
    published = None
    if published_raw and re.fullmatch(r"\d{8}", str(published_raw)):
        published = f"{published_raw[:4]}-{published_raw[4:6]}-{published_raw[6:8]}"
    duration = metadata.get("duration")
    payload = json.loads(caption_path.read_text(encoding="utf-8"))
    blocks = caption_blocks(payload)
    if not blocks:
        raise RuntimeError("caption file contained no usable speech")

    destination = ROOT / source["destination"]
    destination.mkdir(parents=True, exist_ok=True)
    path = destination / f"{safe_filename(title)} [{video_id}].md"
    frontmatter = {
        "title": title,
        "channel": source.get("channel") or metadata.get("channel") or metadata.get("uploader"),
        "platform": "YouTube",
        "video_id": video_id,
        "url": url,
        "published": published,
        "year": int(published[:4]) if published else None,
        "duration_min": round(float(duration) / 60) if duration else None,
        "series": source.get("series"),
        "playlist_url": source["url"] if source.get("kind") == "playlist" else None,
        "source": "autocaption" if method == "youtube_auto_captions" else "caption",
        "transcript_method": method,
        "transcript_status": "unverified",
        "match": "exact",
    }
    lines = ["---"]
    for key, value in frontmatter.items():
        if value is not None:
            lines.append(f"{key}: {yaml_value(value)}")
    lines += [
        "---", "", f"# {title}", "", f"[Watch the original message on YouTube]({url})", "",
        "> [!warning] Automated transcript",
        "> This transcript comes from YouTube captions and has not been human-reviewed. Verify wording against the video before relying on a quotation.",
        "", "## Transcript", "",
    ]
    for start, text in blocks:
        seconds = start // 1000
        lines += [f"[{timestamp(start)}]({url}&t={seconds}s) {text}", ""]
    path.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
    return path, len(blocks)


def write_state(state: dict) -> None:
    STATE.parent.mkdir(parents=True, exist_ok=True)
    state["updated_at"] = datetime.now(timezone.utc).isoformat()
    STATE.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def write_playlist_index(source: dict, entries: list[dict]) -> Path:
    destination = ROOT / source["destination"]
    destination.mkdir(parents=True, exist_ok=True)
    path = destination / "Homecoming 2026.md"
    lines = [
        "---",
        f"title: {yaml_value(source['name'])}",
        f"playlist_url: {yaml_value(source['url'])}",
        'platform: "YouTube"',
        'series: "Homecoming 2026"',
        "---",
        "",
        f"# {source['name']}",
        "",
        f"[Open the complete YouTube playlist]({source['url']})",
        "",
        "Each archived transcript links every timestamp to the corresponding moment in the original video.",
        "",
        "## Sessions and highlights",
        "",
    ]
    for entry in entries:
        note = existing_note(entry["id"])
        title = entry.get("title") or entry["id"]
        if note and destination in note.parents:
            relative = note.relative_to(destination).with_suffix("")
            lines.append(f"- [[{relative}|{title}]]")
        else:
            lines.append(f"- [{title}]({entry['url']}) — not currently available for transcription")
    path.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
    return path


def rebuild_corpus() -> None:
    subprocess.run([sys.executable, str(ROOT / "pipeline" / "build_corpus.py")], check=True)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", action="append", help="source ID to sync; may be repeated")
    parser.add_argument("--max-new", type=int, default=1, help="maximum new notes per run across all sources")
    parser.add_argument("--rebuild-corpus", action="store_true", help="rebuild the local chatbot index after changes")
    parser.add_argument("--list", action="store_true", help="show configured sources and exit")
    args = parser.parse_args()

    if not YTDLP.exists():
        raise SystemExit(f"yt-dlp not found at {YTDLP}")
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    sources = config.get("sources") or []
    if args.list:
        for source in sources:
            print(f"{source['id']}: {source['name']} -> {source['destination']}")
        return 0
    if args.source:
        wanted = set(args.source)
        sources = [source for source in sources if source["id"] in wanted]
        missing = wanted - {source["id"] for source in sources}
        if missing:
            raise SystemExit(f"Unknown source ID(s): {', '.join(sorted(missing))}")

    LOCK.parent.mkdir(parents=True, exist_ok=True)
    with LOCK.open("w", encoding="utf-8") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print("Another YouTube watcher run is active; exiting.")
            return 0

        state = {"status": "running", "written": [], "skipped": 0, "errors": []}
        write_state(state)
        written = 0
        for source in sources:
            print(f"Checking {source['name']}...", flush=True)
            try:
                entries = list_videos(source)
            except Exception as error:
                state["errors"].append({"source": source["id"], "error": str(error)[:1000]})
                print(f"  ERROR listing source: {error}", flush=True)
                continue
            for entry in entries:
                existing = existing_note(entry["id"])
                if existing:
                    state["skipped"] += 1
                    continue
                if written >= args.max_new:
                    break
                try:
                    print(f"  Transcribing {entry.get('title') or entry['id']} [{entry['id']}]", flush=True)
                    metadata = ytdlp_json(entry["url"])
                    with tempfile.TemporaryDirectory(prefix="dhmm-youtube-") as temporary:
                        caption_path, method = download_caption(entry["id"], entry["url"], Path(temporary))
                        path, blocks = write_note(source, metadata, caption_path, method)
                    state["written"].append({"video_id": entry["id"], "path": str(path.relative_to(ROOT))})
                    written += 1
                    write_state(state)
                    print(f"  Wrote {path.relative_to(ROOT)} ({blocks} timestamped blocks)", flush=True)
                except Exception as error:
                    state["errors"].append({"video_id": entry["id"], "error": str(error)[:1000]})
                    write_state(state)
                    print(f"  ERROR: {error}", flush=True)
            if source.get("kind") == "playlist":
                index = write_playlist_index(source, entries)
                print(f"  Updated {index.relative_to(ROOT)}", flush=True)
            if written >= args.max_new:
                break

        if written and args.rebuild_corpus:
            print("Rebuilding chatbot corpus...", flush=True)
            rebuild_corpus()
        state["status"] = "complete" if not state["errors"] else "complete_with_errors"
        write_state(state)
        print(f"Done: {written} new note(s), {state['skipped']} already archived, {len(state['errors'])} error(s).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
