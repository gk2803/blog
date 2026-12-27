from datetime import datetime
import json
import os
from pathlib import Path
from urllib.request import Request, urlopen

BASE_URL = "https://wger.de/api/v2/"
API_KEY = os.environ["WGER_API_KEY"]
OUTPUT = Path("data/workouts.json")

def generate_workout_posts(sessions):
    directory = Path("content/fit/logs")
    directory.mkdir(parents=True, exist_ok=True)

    existing_ids = set()

    # Find workouts that already have a Hugo post.
    for path in directory.glob("*.md"):
        if path.name == "_index.md":
            continue

        content = path.read_text(encoding="utf-8")
        metadata, _ = json.JSONDecoder().raw_decode(content.lstrip())

        if "session_id" in metadata:
            existing_ids.add(metadata["session_id"])

    created = 0

    for session in sessions:
        session_id = session["id"]

        # Skip workouts that already have a post.
        if session_id in existing_ids:
            continue

        start = datetime.fromisoformat(session["datetime_start"])
        filename = start.strftime("%Y-%m-%d") + ".md"
        path = directory / filename

        # Avoid filename collisions.
        if path.exists():
            path = directory / f"{path.stem}-{session_id}.md"

        frontmatter = {
            "title": start.strftime("Workout — %d %B %Y"),
            "date": session["datetime_start"],
            "type": "fit",
            "session_id": session_id,
        }

        with path.open("x", encoding="utf-8") as file:
            file.write(
                json.dumps(frontmatter, indent=2, ensure_ascii=False)
                + "\n"
            )

        existing_ids.add(session_id)
        created += 1
        print(f"Created {path}")

    print(f"Created {created} new workout posts." )       

def fetch_all(endpoint):
    """Retrieve all pages from a wger API endpoint."""
    url = f"{BASE_URL}{endpoint}/?limit=100"
    results = []

    while url:
        request = Request(
            url,
            headers={
                "Authorization": f"Token {API_KEY}",
                "Accept": "application/json",
            },
        )

        with urlopen(request, timeout=30) as response:
            data = json.load(response)

        results.extend(data["results"])
        url = data["next"]

    return results


def main():
    sessions = fetch_all("workoutsession")
    logs = fetch_all("workoutlog")
    logs.sort(
        key=lambda log: (
            datetime.fromisoformat(log["date"]),
            log["id"],
        )
    )
    translations = fetch_all("exercise-translation")

    # Identify exercises present in the workout history.
    exercise_ids = {log["exercise"] for log in logs}

    # Map exercise IDs to their English names.
    exercises = {
        str(item["exercise"]): item["name"]
        for item in translations
        if item["language"] == 2
        and item["exercise"] in exercise_ids
    }

    # Construct the data structure for Hugo.
    data = {
        "exercises": exercises,
        "sessions": [
            {
                "id": session["id"],
                "datetime_start": session["datetime_start"],
                "datetime_end": session["datetime_end"],
            }
            for session in sessions
        ],
        "logs": [
            {
                "session": log["session"],
                "date": log["date"],
                "exercise": log["exercise"],
                "weight": log["weight"],
                "weight_unit": log["weight_unit"],
                "repetitions": log["repetitions"],
                "repetitions_unit": log["repetitions_unit"],
            }
            for log in logs
        ],
    }

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)

    OUTPUT.write_text(
        json.dumps(data, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    generate_workout_posts(sessions)

    print(f"Fetched {len(sessions)} workout sessions")
    print(f"Fetched {len(logs)} sets")
    print(f"Resolved {len(exercises)} exercise names")
    print(f"Saved to {OUTPUT}")
    


if __name__ == "__main__":
    main()
