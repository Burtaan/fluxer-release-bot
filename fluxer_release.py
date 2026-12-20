import json
import os
import time
from pathlib import Path

import requests


# ---------------------------------------------------------
# CONFIGURATION
# ---------------------------------------------------------

API_URL = "https://api.github.com/repos/fluxerapp/fluxer/releases/latest"

STATE_FILE = Path("fluxer_state.json")
WEBHOOK_URL = os.environ.get("FLUXER_WEBHOOK_URL")
GITHUB_TOKEN = os.environ.get("GITHUB_TOKEN")

BOT_NAME = "Fluxer | Releases"
EMBED_COLOR = 0x4F8FD6

SESSION = requests.Session()
SESSION.headers.update({
    "User-Agent": "Fluxer-Release-Bot/1.0",
    "Accept": "application/vnd.github+json",
})

if GITHUB_TOKEN:
    SESSION.headers["Authorization"] = f"Bearer {GITHUB_TOKEN}"


# ---------------------------------------------------------
# STATE MANAGEMENT
# ---------------------------------------------------------

def load_state():
    if not STATE_FILE.exists():
        return {}

    try:
        with STATE_FILE.open("r", encoding="utf-8") as file:
            state = json.load(file)

        if not isinstance(state, dict):
            raise ValueError("fluxer_state.json must contain a JSON object.")

        return state

    except (json.JSONDecodeError, OSError, ValueError) as error:
        raise RuntimeError(f"Failed to load fluxer_state.json: {error}")


def save_state(state):
    try:
        with STATE_FILE.open("w", encoding="utf-8") as file:
            json.dump(state, file, indent=2, ensure_ascii=False)

    except OSError as error:
        raise RuntimeError(f"Failed to save fluxer_state.json: {error}")


# ---------------------------------------------------------
# RELEASE DISCOVERY
# ---------------------------------------------------------

def get_latest_release():
    print("Checking latest Fluxer server release...")

    try:
        response = SESSION.get(API_URL, timeout=30)
        response.raise_for_status()

    except requests.RequestException as error:
        raise RuntimeError(f"Could not fetch the latest release: {error}")

    release = response.json()

    if not release.get("tag_name") or not release.get("html_url"):
        raise RuntimeError("Release response is missing tag_name or html_url.")

    return release


# ---------------------------------------------------------
# FLUXER WEBHOOK
# ---------------------------------------------------------

def build_embed(release):
    embed = {
        "title": f"New Fluxer server release: {release['tag_name']}",
        "url": release["html_url"],
        "color": EMBED_COLOR,
        "author": {"name": "Fluxer · Server release"},
        "footer": {"text": "Full details: click the title"},
    }

    published = release.get("published_at")

    if published:
        embed["timestamp"] = published.replace("Z", "+00:00")

    return embed


def post_message(embeds):
    payload = {
        "username": BOT_NAME,
        "embeds": embeds,
        "allowed_mentions": {"parse": []},
    }

    for attempt in range(2):
        try:
            response = SESSION.post(
                WEBHOOK_URL,
                json=payload,
                timeout=30
            )

        except requests.RequestException as error:
            raise RuntimeError(
                f"Could not send webhook to Fluxer: {error}"
            )

        if response.status_code == 429 and attempt == 0:
            try:
                wait = float(response.json().get("retry_after", 2))
            except (ValueError, TypeError):
                wait = 2

            time.sleep(wait + 0.5)
            continue

        if not response.ok:
            raise RuntimeError(
                f"Fluxer returned HTTP {response.status_code}: "
                f"{response.text[:1000]}"
            )

        return


# ---------------------------------------------------------
# MAIN
# ---------------------------------------------------------

def main():
    if not WEBHOOK_URL:
        raise RuntimeError(
            "FLUXER_WEBHOOK_URL is missing. "
            "Check your GitHub Actions repository secret."
        )

    release = get_latest_release()
    tag = release["tag_name"]

    state = load_state()
    last_tag = state.get("last_tag")

    if tag == last_tag:
        print(f"No new release (latest is {tag}).")
        return

    if last_tag is None:
        print(f"First run: announcing the current release {tag}.")
    else:
        print(f"New release {tag} (previous: {last_tag}).")

    post_message([build_embed(release)])

    save_state({"last_tag": tag})

    print(f"Successfully announced: {tag}")


# ---------------------------------------------------------
# ENTRY POINT
# ---------------------------------------------------------

if __name__ == "__main__":
    try:
        main()

    except Exception as error:
        print(f"\nERROR: {error}")
        raise
