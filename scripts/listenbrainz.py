#!/usr/bin/env python3
"""Refresh Hugo's data/listenbrainz.json using public data. Python 3.10+."""

import json
import os
import time
from datetime import datetime, timezone
from http.client import HTTPException
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.error import HTTPError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

BASE_URL = "https://api.listenbrainz.org/1"
OUTPUT = Path(__file__).resolve().parents[1] / "data" / "listenbrainz.json"


def sources(username):
    user = "user/" + quote(username, safe="")
    # Each entry gives the Hugo key, API path, payload field and query.
    return [
        ("listen_count", f"{user}/listen-count", "count", {}),
        ("recent_tracks", f"{user}/listens", "listens", {"count": 10}),
        ("top_artists_month", f"stats/{user}/artists", "artists", {"range": "this_month", "count": 10}),
        ("top_artists_all_time", f"stats/{user}/artists", "artists", {"range": "all_time", "count": 10}),
        ("top_albums", f"stats/{user}/releases", "releases", {"range": "all_time", "count": 10}),
        ("top_tracks", f"stats/{user}/recordings", "recordings", {"range": "all_time", "count": 10}),
    ]


def fetch(path, field, params):
    """Return one value, or None to keep the previous value for this section."""
    url = f"{BASE_URL}/{path}"
    if params:
        url += "?" + urlencode(params)
    request = Request(url, headers={
        "User-Agent": "KiriazidisBlog/1.0 (+https://kiriazidis.com/)",
        "Accept": "application/json",
    })

    for attempt in range(2):
        try:
            with urlopen(request, timeout=10) as response:
                # A 204 has no JSON body. More requests won't compute the stats.
                if response.status == 204:
                    print("HTTP 204 (no data yet)")
                    return None
                if response.status != 200:
                    print(f"HTTP {response.status}, skipping")
                    return None
                body = response.read()
                content_type = response.headers.get("Content-Type", "unknown")
            break
        except HTTPError as error:
            error.close()
            if error.code == 429:
                raise
            if error.code not in (408, 500, 502, 503, 504) or attempt:
                print(f"HTTP {error.code}, skipping")
                return None
            print(f"HTTP {error.code}, retrying once... ", end="", flush=True)
        except (OSError, HTTPException) as error:
            if attempt:
                print(f"{error}, skipping")
                return None
            print(f"{error}, retrying once... ", end="", flush=True)
        time.sleep(1)

    if not body.strip():
        print("HTTP 200 with an empty body, skipping")
        return None
    try:
        value = json.loads(body)["payload"][field]
    except (ValueError, KeyError, TypeError) as error:
        print(f"HTTP 200 ({content_type}), invalid response for {field}: {error}")
        return None
    if field == "count":
        valid = type(value) is int and value >= 0
    else:
        valid = isinstance(value, list) and all(isinstance(row, dict) for row in value)
    if not valid:
        print(f"HTTP 200, unexpected format for {field}, skipping")
        return None
    print(f"HTTP 200 ({value if field == 'count' else str(len(value)) + ' entries'})")
    return value


def load_cache(username):
    if OUTPUT.exists():
        try:
            data = json.loads(OUTPUT.read_text(encoding="utf-8"))
        except ValueError:
            print("Ignoring unreadable cached JSON.")
        else:
            if isinstance(data, dict) and data.get("username") == username:
                return data
    return {}


def save(data):
    """Replace the file only after the new JSON is fully written."""
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile("w", dir=OUTPUT.parent, encoding="utf-8", delete=False) as tmp:
        path = Path(tmp.name)
        try:
            json.dump(data, tmp, indent=2, ensure_ascii=False)
            tmp.write("\n")
            tmp.close()
            path.replace(OUTPUT)
        finally:
            path.unlink(missing_ok=True)


def main():
    username = os.environ.get("LISTENBRAINZ_USERNAME", "").strip()
    if not username:
        raise SystemExit("Set LISTENBRAINZ_USERNAME to your ListenBrainz username.")
    queries = sources(username)
    data = load_cache(username)
    has_cache = any(data.get(key) is not None for key, *_ in queries)
    data["username"] = username
    for key, _, field, _ in queries:
        data.setdefault(key, None if field == "count" else [])

    updates = 0
    for key, path, field, params in queries:
        print(f"{key}: ", end="", flush=True)
        try:
            value = fetch(path, field, params)
        except HTTPError as error:
            if error.code != 429:
                raise
            print("HTTP 429, rate limited. Stopping this refresh.")
            break
        if value is None:
            continue
        data[key] = value
        data["updated_at"] = datetime.now(timezone.utc).isoformat()
        # Save before asking for the next section, even if the user later hits Ctrl+C.
        save(data)
        updates += 1

    if updates:
        print(f"Saved {updates}/{len(queries)} sections to {OUTPUT}.")
    elif has_cache:
        print("No new data. Kept the existing file unchanged.")
    else:
        raise SystemExit("No usable responses or matching cache. No file written.")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        raise SystemExit("\nInterrupted. Any completed sections were already saved.") from None
