"""DarkLens watcher: reads public news feeds and sends new dark web stories to Telegram.
Uses only Python's standard library. Reads public RSS/Atom feeds only."""
import json
import os
import re
import sys
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

# Edit this list freely. Open each URL in a browser first to check it works.
FEEDS = {
    "BleepingComputer": "https://www.bleepingcomputer.com/feed/",
    "The Hacker News": "https://feeds.feedburner.com/TheHackersNews",
    "SecurityWeek": "https://feeds.feedburner.com/securityweek",
    "Chainalysis": "https://www.chainalysis.com/blog/feed/",
}

# A story is sent only if its title or summary contains one of these (lowercase).
KEYWORDS = [
    "dark web", "darkweb", "darknet", "dark-web", "dark net",
    "underground market", "stolen credentials", "leak site",
    "marketplace seized", "marketplace takedown", "europol", "operation tornado",
]

SEEN_FILE = "seen.json"
MAX_ALERTS_PER_RUN = 10
ATOM = "{http://www.w3.org/2005/Atom}"


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "DarkLensWatcher/1.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read()


def clean(text):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", text or "")).strip()


def parse(xml_bytes):
    """Return a list of (id, title, link, summary) from an RSS or Atom feed."""
    root = ET.fromstring(xml_bytes)
    out = []
    for it in root.iter("item"):
        link = (it.findtext("link") or "").strip()
        out.append((it.findtext("guid") or link, clean(it.findtext("title")),
                    link, clean(it.findtext("description"))))
    for en in root.iter(ATOM + "entry"):
        link_el = en.find(ATOM + "link")
        link = link_el.get("href", "") if link_el is not None else ""
        out.append((en.findtext(ATOM + "id") or link, clean(en.findtext(ATOM + "title")),
                    link, clean(en.findtext(ATOM + "summary"))))
    return out


def matches(title, summary):
    blob = (title + " " + summary).lower()
    return any(k in blob for k in KEYWORDS)


def send(token, chat_id, text):
    data = urllib.parse.urlencode({
        "chat_id": chat_id, "text": text, "disable_web_page_preview": "true",
    }).encode()
    urllib.request.urlopen(
        urllib.request.Request(f"https://api.telegram.org/bot{token}/sendMessage", data=data),
        timeout=30,
    ).read()


def main():
    token = os.environ.get("TELEGRAM_TOKEN")
    chat_id = os.environ.get("TELEGRAM_CHAT_ID")
    if not token or not chat_id:
        sys.exit("Missing TELEGRAM_TOKEN or TELEGRAM_CHAT_ID")

    first_run = not os.path.exists(SEEN_FILE)
    seen = set()
    if not first_run:
        with open(SEEN_FILE, encoding="utf-8") as f:
            seen = set(json.load(f))

    found = []
    for name, url in FEEDS.items():
        try:
            for uid, title, link, summary in parse(fetch(url)):
                if uid and uid not in seen:
                    seen.add(uid)
                    if matches(title, summary):
                        found.append((name, title, link))
        except Exception as e:  # one broken feed must not stop the others
            print(f"WARNING: could not read {name}: {e}")

    if first_run:
        send(token, chat_id, "DarkLens alerts are on. You will get new dark web stories here.")
    else:
        for name, title, link in found[:MAX_ALERTS_PER_RUN]:
            send(token, chat_id, f"[{name}] {title}\n{link}")
        if len(found) > MAX_ALERTS_PER_RUN:
            send(token, chat_id, f"...and {len(found) - MAX_ALERTS_PER_RUN} more new stories.")

    with open(SEEN_FILE, "w", encoding="utf-8") as f:
        json.dump(sorted(seen)[-3000:], f)
    print(f"Done. {len(found)} matching new stories.")


if __name__ == "__main__":
    main()
