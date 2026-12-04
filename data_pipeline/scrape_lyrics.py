import csv
import json
import os
import sqlite3
import time
from urllib.parse import quote

import requests

INPUT_FILE = "data/samples/songs_sample_10.csv"
PROGRESS_DB = "data/lyrics_cache.db"
OUTPUT_ALL = "data/songs_with_lyrics.jsonl"
OUTPUT_MATCHED = "data/songs_matched.jsonl"

DELAY = 1.0
BATCH_SIZE = 100
COMMIT_EVERY = 10
SNAPSHOT_INTERVAL = 15 * 60
MAX_REQUESTS = int(os.environ.get("MAX_REQUESTS", "100"))

API_URL = "https://api.lyrics.ovh/v1/{artist}/{title}"


def connect_db():
    db = sqlite3.connect(PROGRESS_DB, timeout=60)
    db.execute("PRAGMA busy_timeout = 60000")
    db.execute("""
        CREATE TABLE IF NOT EXISTS lyrics (
            artist TEXT NOT NULL,
            title TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending',
            lyrics TEXT,
            PRIMARY KEY (artist, title)
        )
    """)
    db.commit()
    return db


def load_selected_songs(db):
    """Load selected songs into a temporary table for filtering."""
    db.execute("""
        CREATE TEMP TABLE IF NOT EXISTS selected_songs (
            artist TEXT NOT NULL,
            title TEXT NOT NULL,
            PRIMARY KEY (artist, title)
        )
    """)
    db.execute("DELETE FROM selected_songs")

    batch = []

    with open(INPUT_FILE, "r", encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)

        for row in reader:
            artist = (row.get("artist") or "").strip()
            title = (row.get("title") or "").strip()

            if artist and title:
                batch.append((artist, title))

            if len(batch) >= 5000:
                db.executemany(
                    """INSERT OR IGNORE INTO selected_songs
                       (artist, title) VALUES (?, ?)""",
                    batch,
                )
                batch.clear()

        if batch:
            db.executemany(
                """INSERT OR IGNORE INTO selected_songs
                   (artist, title) VALUES (?, ?)""",
                batch,
            )

    db.commit()

    count = db.execute(
        "SELECT COUNT(*) FROM selected_songs"
    ).fetchone()[0]

    in_cache = db.execute("""
        SELECT COUNT(*)
        FROM selected_songs s
        JOIN lyrics l
          ON l.artist = s.artist AND l.title = s.title
    """).fetchone()[0]

    missing = count - in_cache

    print(f"Selected unique songs: {count:,}", flush=True)
    print(f"Songs already in database: {in_cache:,}", flush=True)
    print(f"Songs missing from database: {missing:,}", flush=True)

    if missing:
        print(
            "WARNING: Some selected songs are not in the database. "
            "They will not be added automatically.",
            flush=True,
        )


def fetch_lyrics(session, artist, title):
    """Fetch lyrics and return (status, lyrics)."""
    url = API_URL.format(
        artist=quote(artist, safe=""),
        title=quote(title, safe=""),
    )

    for attempt in range(3):
        try:
            response = session.get(url, timeout=20)

            if response.status_code == 404:
                return "not_found", None

            if response.status_code == 200:
                data = response.json()
                lyrics = data.get("lyrics")

                if isinstance(lyrics, str) and lyrics.strip():
                    return "found", lyrics

                return "not_found", None

            if response.status_code == 429 or response.status_code >= 500:
                time.sleep(2 * (attempt + 1))
                continue

            return "error", None

        except (requests.RequestException, ValueError) as exc:
            if attempt == 2:
                print(
                    f"Request failed for {artist} - {title}: {exc}",
                    flush=True,
                )
                return "error", None

            time.sleep(2 * (attempt + 1))

    return "error", None



def export_snapshot(db):
    """Export all cached songs with their metadata and lyrics."""
    import pandas as pd

    print("Creating combined JSONL snapshots...", flush=True)

    metadata_file = "data/songs_genre_filtered.csv"
    metadata = pd.read_csv(metadata_file, dtype=str).fillna("")

    # Match metadata to the database using artist and title.
    metadata["artist"] = metadata["artist"].str.strip()
    metadata["title"] = metadata["title"].str.strip()
    metadata = metadata.drop_duplicates(subset=["artist", "title"])

    cached = pd.read_sql_query(
        "SELECT artist, title, status, lyrics FROM lyrics",
        db
    )

    combined = metadata.merge(
        cached,
        on=["artist", "title"],
        how="inner"
    )

    # Keep all registered songs in the full file.
    combined["lyrics"] = combined["lyrics"].where(
        combined["status"] == "found", None
    )

    all_tmp = OUTPUT_ALL + ".tmp"
    matched_tmp = OUTPUT_MATCHED + ".tmp"

    combined.drop(columns=["status"]).to_json(
        all_tmp, orient="records", lines=True, force_ascii=False
    )

    combined[combined["status"] == "found"].drop(
        columns=["status"]
    ).to_json(
        matched_tmp, orient="records", lines=True, force_ascii=False
    )

    os.replace(all_tmp, OUTPUT_ALL)
    os.replace(matched_tmp, OUTPUT_MATCHED)

    print(f"Total songs exported: {len(combined):,}", flush=True)
    print(
        f"Songs with lyrics: {(combined['status'] == 'found').sum():,}",
        flush=True,
    )



def print_cache_status(db):
    print("Cache status for selected songs:", flush=True)

    rows = db.execute("""
        SELECT l.status, COUNT(*)
        FROM lyrics l
        JOIN selected_songs s
          ON s.artist = l.artist AND s.title = l.title
        GROUP BY l.status
    """).fetchall()

    counts = {status: count for status, count in rows}

    for status in ("found", "not_found", "error", "pending"):
        print(f"  {status}: {counts.get(status, 0):,}", flush=True)


def main():
    if MAX_REQUESTS < 0:
        raise ValueError("MAX_REQUESTS must be 0 or greater.")

    db = connect_db()
    session = requests.Session()
    session.headers.update({
        "User-Agent": "LyricsDatasetResearch/1.0"
    })

    try:
        load_selected_songs(db)

        if MAX_REQUESTS == 0:
            print(
                "FULL RUN: processing all selected pending songs.",
                flush=True,
            )
        else:
            print(
                f"TEST RUN: processing up to {MAX_REQUESTS} "
                "selected pending requests.",
                flush=True,
            )

        # Retry previous errors only for songs in the selected CSV.
        db.execute("""
            UPDATE lyrics
            SET status = 'pending'
            WHERE status = 'error'
              AND EXISTS (
                  SELECT 1
                  FROM selected_songs s
                  WHERE s.artist = lyrics.artist
                    AND s.title = lyrics.title
              )
        """)
        db.commit()

        processed = 0
        since_commit = 0
        last_snapshot = time.time()

        while MAX_REQUESTS == 0 or processed < MAX_REQUESTS:
            remaining = (
                BATCH_SIZE
                if MAX_REQUESTS == 0
                else min(BATCH_SIZE, MAX_REQUESTS - processed)
            )

            rows = db.execute("""
                SELECT l.artist, l.title
                FROM lyrics l
                JOIN selected_songs s
                  ON s.artist = l.artist AND s.title = l.title
                WHERE l.status = 'pending'
                ORDER BY l.rowid
                LIMIT ?
            """, (remaining,)).fetchall()

            if not rows:
                print("No selected pending requests remain.", flush=True)
                break

            for artist, title in rows:
                status, lyrics = fetch_lyrics(session, artist, title)

                db.execute("""
                    UPDATE lyrics
                    SET status = ?, lyrics = ?
                    WHERE artist = ? AND title = ?
                """, (status, lyrics, artist, title))

                processed += 1
                since_commit += 1

                if since_commit >= COMMIT_EVERY:
                    db.commit()
                    since_commit = 0

                if processed == 1 or processed % 10 == 0:
                    print(
                        f"Processed {processed} requests this run; "
                        f"latest result: {status} — {artist} - {title}",
                        flush=True,
                    )

                time.sleep(DELAY)

                if time.time() - last_snapshot >= SNAPSHOT_INTERVAL:
                    db.commit()
                    export_snapshot(db)
                    last_snapshot = time.time()

                if MAX_REQUESTS != 0 and processed >= MAX_REQUESTS:
                    break

        db.commit()
        print_cache_status(db)
        export_snapshot(db)

        print(
            "Run finished. Existing cached lyrics were preserved.",
            flush=True,
        )

    finally:
        session.close()
        db.close()


if __name__ == "__main__":
    main()
