#!/usr/bin/env python3
"""Refresh the profile SVGs from public data, retaining the last usable figures."""

import argparse
import json
import os
import re
from collections import Counter
from datetime import UTC, date, datetime, timedelta
from html import escape, unescape
from html.parser import HTMLParser
from pathlib import Path, PurePosixPath
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[2]
ASSETS = ROOT / "assets"
OWNER = "sicksociety"
SUBMISSIONS = f"{OWNER}/neetcode-submissions"
API = "https://api.github.com"
SVG_NS = "http://www.w3.org/2000/svg"
TOKEN = os.getenv("GITHUB_TOKEN")
LIMIT = 24 * 1024 * 1024
COLORS = ("#58a6ff", "#3fb950", "#bc8cff", "#39c5cf", "#e3b341", "#f778ba")
TRACKED_LANGUAGES = ("C++", "Python", "Go", "PowerShell", "TypeScript", "Shell")
NEETCODE_DIFFICULTIES = (("Easy", 26, 60), ("Medium", 33, 155), ("Hard", 5, 35))
NEETCODE_BASELINE = sum(solved for _, solved, _ in NEETCODE_DIFFICULTIES)
NEETCODE_TOTAL = sum(total for _, _, total in NEETCODE_DIFFICULTIES)

TOPICS = (
    "Arrays & Hashing", "Two Pointers", "Sliding Window", "Stack", "Binary Search",
    "Linked List", "Trees", "Tries", "Heap / Priority Queue", "Backtracking",
    "Graphs", "Advanced Graphs", "1-D Dynamic Programming", "2-D Dynamic Programming",
    "Greedy", "Intervals", "Math & Geometry", "Bit Manipulation",
)
GENERIC_FILES = {"solution", "main", "answer", "submission", "solve"}
CONTAINER_FOLDERS = {
    "cpp", "cxx", "src", "source", "solutions", "submissions", "problems",
    "neetcode", "neetcode-250", "leetcode", "code",
}
IGNORED_PATHS = {
    "tests", "test", "examples", "example", "templates", "template", "utils",
    "helpers", "build", "benchmark", "benchmarks", "vendor", "include", "driver",
}
CONTRIBUTIONS = """
query($login: String!, $from: DateTime!, $to: DateTime!) {
  user(login: $login) {
    contributionsCollection(from: $from, to: $to) {
      totalCommitContributions
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date contributionCount } }
      }
    }
  }
}
"""
LANGUAGES = """
query($login: String!, $after: String) {
  user(login: $login) {
    repositories(first: 50, after: $after, ownerAffiliations: [OWNER],
                 isFork: false, privacy: PUBLIC) {
      nodes { languages(first: 100, orderBy: {field: SIZE, direction: DESC}) {
        edges { size node { name } }
      } }
      pageInfo { hasNextPage endCursor }
    }
  }
}
"""


def fetch(url, *, token=None, payload=None):
    headers = {"User-Agent": "sicksociety-profile-stats/1.0"}
    if url.startswith(f"{API}/"):
        headers["Accept"] = "application/vnd.github+json"
        if token:
            headers["Authorization"] = f"Bearer {token}"
    if payload is not None:
        headers["Content-Type"] = "application/json"
    request = Request(url, headers=headers, data=payload)
    with urlopen(request, timeout=12) as response:
        data = response.read(LIMIT + 1)
        if len(data) > LIMIT:
            raise ValueError("response exceeded the size limit")
        return data.decode("utf-8")


def rest(path):
    url = API + path
    try:
        return json.loads(fetch(url, token=TOKEN))
    except HTTPError as error:
        if not TOKEN or error.code not in (401, 403, 404):
            raise
        # The workflow token may be scoped to the profile repository.
        return json.loads(fetch(url))


def graphql(query, **variables):
    if not TOKEN:
        raise ValueError("GitHub GraphQL requires GITHUB_TOKEN")
    payload = json.dumps({"query": query, "variables": variables}).encode()
    result = json.loads(fetch(f"{API}/graphql", token=TOKEN, payload=payload))
    if result.get("errors"):
        raise ValueError("GitHub GraphQL returned errors")
    return result["data"]


class VisibleText(HTMLParser):
    def __init__(self):
        super().__init__()
        self.chunks = []
        self.hidden = False

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style"}:
            self.hidden = True
        if tag == "meta":
            attributes = dict(attrs)
            if (attributes.get("name") == "description" or
                    attributes.get("property") == "og:description"):
                self.chunks.append(attributes.get("content") or "")

    def handle_endtag(self, tag):
        if tag in {"script", "style"}:
            self.hidden = False

    def handle_data(self, data):
        if not self.hidden:
            self.chunks.append(data)


def public_count(url, keys, label, *, cap):
    html = fetch(url)
    parser = VisibleText()
    parser.feed(html)
    visible = " ".join(" ".join(parser.chunks).split())
    number = r"(?<![\w,])([0-9]+(?:,[0-9]{3})*)(?![\w,+.])"
    # Prefer explicit fields when the page ships structured profile data.
    fields = "|".join(map(re.escape, keys))
    structured = re.findall(
        rf'"(?:{fields})"\s*:\s*"?([0-9]+)"?(?=\s*[,}}])',
        unescape(html).replace(r'\"', '"'), re.I,
    )
    shown = re.findall(
        rf"{number}\s+{label}\b|\b{label}\s*[:–-]?\s*{number}",
        visible, re.I,
    )
    for values in (structured, [value for pair in shown for value in pair if value]):
        counts = {int(value.replace(",", "")) for value in values if len(value) <= 8}
        if len(counts) == 1:
            count = counts.pop()
            if 0 < count <= cap:
                return count
    raise ValueError("no unambiguous public count found")


def slug(value):
    return re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")


def strip_index(value):
    return re.sub(r"^\d{1,5}-", "", value)


def topic_slug(value):
    return strip_index(value).replace("-and-", "-")


TOPIC_NAMES = {topic_slug(slug(name)): name for name in TOPICS}
TOPIC_NAMES.update({
    "array-hashing": "Arrays & Hashing",
    "arrays": "Arrays & Hashing",
    "heap": "Heap / Priority Queue",
    "priority-queue": "Heap / Priority Queue",
    "1d-dp": "1-D Dynamic Programming",
    "1d-dynamic-programming": "1-D Dynamic Programming",
    "2d-dp": "2-D Dynamic Programming",
    "2d-dynamic-programming": "2-D Dynamic Programming",
    "math-geometry": "Math & Geometry",
})


def solution_counts(entries):
    problems = {}
    for entry in entries:
        if entry.get("type") != "blob":
            continue
        path = PurePosixPath(entry["path"])
        if path.suffix.lower() not in {".cpp", ".cc", ".cxx"}:
            continue
        folders = [slug(part) for part in path.parts[:-1]]
        stem = slug(path.stem)
        if IGNORED_PATHS.intersection(folders) or not stem:
            continue
        if re.search(r"(?:^|-)tests?(?:-|$)", stem) or stem in IGNORED_PATHS:
            continue
        topic = next((TOPIC_NAMES[part] for part in map(topic_slug, folders) if part in TOPIC_NAMES), None)
        if stem in GENERIC_FILES:
            candidates = [
                part for part in folders
                if topic_slug(part) not in TOPIC_NAMES and strip_index(part) not in CONTAINER_FOLDERS
            ]
            if not candidates:
                continue
            stem = candidates[-1]
        problem = strip_index(stem)
        if problem and (problem not in problems or problems[problem] is None):
            problems[problem] = topic
    if not problems:
        raise ValueError("no C++ solution paths recognized")
    topics = Counter(topic for topic in problems.values() if topic)
    return {"count": len(problems), "topics": dict(sorted(topics.items()))}


def repository_progress():
    repo = rest(f"/repos/{SUBMISSIONS}")
    ref = quote(repo["default_branch"], safe="")
    tree = rest(f"/repos/{SUBMISSIONS}/git/trees/{ref}?recursive=1")
    if tree["truncated"]:
        raise ValueError("GitHub returned a truncated repository tree")
    return solution_counts(tree["tree"])


def streaks(days, today):
    active = {date.fromisoformat(day["date"]) for day in days if day["contributionCount"]}
    ordered = sorted(day for day in active if today - timedelta(days=364) <= day <= today)
    previous = None
    longest = running = 0
    for day in ordered:
        running = running + 1 if previous is not None and day - previous == timedelta(days=1) else 1
        longest = max(longest, running)
        previous = day
    current = running if previous in (today, today - timedelta(days=1)) else 0
    return current, longest


def github_activity():
    now = datetime.now(UTC)
    start = now.replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=364)
    collection = graphql(
        CONTRIBUTIONS, login=OWNER, **{"from": start.isoformat(), "to": now.isoformat()}
    )["user"]["contributionsCollection"]
    calendar = collection["contributionCalendar"]
    days = [day for week in calendar["weeks"] for day in week["contributionDays"]]
    current, longest = streaks(days, now.date())
    return {
        "commits": collection["totalCommitContributions"],
        "contributions": calendar["totalContributions"],
        "current": current,
        "longest": longest,
    }


def github_languages():
    totals = Counter()
    cursor = None
    while True:
        repos = graphql(LANGUAGES, login=OWNER, after=cursor)["user"]["repositories"]
        for repo in repos["nodes"]:
            languages = repo["languages"]
            if not languages:
                continue
            for edge in languages["edges"]:
                totals[edge["node"]["name"]] += edge["size"]
        page = repos["pageInfo"]
        if not page["hasNextPage"]:
            break
        next_cursor = page["endCursor"]
        if not next_cursor or next_cursor == cursor:
            raise ValueError("GitHub repository pagination did not advance")
        cursor = next_cursor
    total = sum(totals.values())
    if not total:
        return []
    ordered = sorted(TRACKED_LANGUAGES, key=lambda name: -totals[name])
    return [[name, totals[name] / total] for name in ordered]


def collect(label, function, *args, **kwargs):
    try:
        return function(*args, **kwargs)
    except (HTTPError, URLError, TimeoutError, OSError, TypeError, ValueError, KeyError) as error:
        status = f" (HTTP {error.code})" if isinstance(error, HTTPError) else ""
        print(f"{label}: source unavailable{status}; using the existing card data where possible.")
        return None


def saved_metrics(path):
    if not path.exists():
        return {}
    try:
        metadata = ElementTree.parse(path).findtext(f"{{{SVG_NS}}}metadata")
        return json.loads(metadata) if metadata else {}
    except (ElementTree.ParseError, ValueError):
        return {}


def svg_card(path, title, description, state, body, *, height):
    metadata = escape(json.dumps(state, ensure_ascii=False, sort_keys=True, separators=(",", ":")))
    svg = f"""<svg xmlns="{SVG_NS}" width="960" height="{height}" viewBox="0 0 960 {height}" role="img" aria-labelledby="title description">
  <title id="title">{escape(title)}</title>
  <desc id="description">{escape(description)}</desc>
  <metadata>{metadata}</metadata>
  <style>
    text {{ font-family: ui-monospace, Consolas, "Liberation Mono", monospace }}
    .heading {{ fill: #f0f6fc; font-size: 23px; font-weight: 700 }}
    .value {{ fill: #f0f6fc; font-size: 43px; font-weight: 700 }}
    .label {{ fill: #aebed0; font-size: 15px }}
    .small {{ fill: #aebed0; font-size: 14px }}
    .blue {{ fill: #79baff }}
    .green {{ fill: #7ee787 }}
  </style>
  <rect x="1" y="1" width="958" height="{height - 2}" rx="16" fill="#0d1117" stroke="#4b6480" stroke-width="2"/>
  {body}
</svg>
"""
    path.write_text(svg, encoding="utf-8")


def platform_card(path, state):
    cyber = state.get("cyber")
    repo = state.get("repo") or {}
    scraped_count = state.get("neet") or 0
    repo_cpp_count = repo.get("count", 0)
    neet_count = max(scraped_count, repo_cpp_count, NEETCODE_BASELINE)
    neet_value = f"{neet_count:,} / {NEETCODE_TOTAL}"
    difficulty = " · ".join(
        f"{name} {solved}/{total}" for name, solved, total in NEETCODE_DIFFICULTIES
    )
    cyber_value = "50+" if cyber is None else f"{cyber:,}"
    cyber_source = "PROFILE BASELINE" if cyber is None else "CYBERDEFENDERS PROFILE"
    if neet_count == NEETCODE_BASELINE:
        neet_source = "VERIFIED BASELINE"
    elif neet_count == scraped_count:
        neet_source = "NEETCODE PROFILE · DIFFICULTY BASELINE"
    else:
        neet_source = "GITHUB REPOSITORY · DIFFICULTY BASELINE"
    topics = sorted(repo.get("topics", {}).items(), key=lambda item: (-item[1], item[0]))
    footer = ["NeetCode 250 · C++ data structures and algorithms"]
    if repo:
        footer = [f"C++ repository · {repo['count']:,} problems"]
        for topic, count in topics:
            detail = f"{topic} {count}"
            if len(footer[-1]) + len(detail) + 3 <= 104:
                footer[-1] += f" · {detail}"
            else:
                footer.append(detail)
    footer_markup = "\n  ".join(
        f'<text x="30" y="{232 + 22 * index}" class="small">{escape(line)}</text>'
        for index, line in enumerate(footer)
    )
    body = f"""
  <path d="M480 25V194M29 203H931" stroke="#303d4d"/>
  <rect x="30" y="27" width="5" height="23" rx="2.5" fill="#3fb950"/>
  <rect x="509" y="27" width="5" height="23" rx="2.5" fill="#58a6ff"/>
  <text x="47" y="46" class="heading">CyberDefenders</text>
  <text x="526" y="46" class="heading">NeetCode 250</text>
  <text x="30" y="108" class="value green">{cyber_value}</text>
  <text x="509" y="108" class="value blue">{neet_value}</text>
  <text x="30" y="136" class="label">BLUE TEAM &amp; DFIR LABS</text>
  <text x="509" y="136" class="label">PROBLEMS SOLVED</text>
  <text x="30" y="161" class="small">{cyber_source}</text>
  <text x="509" y="161" class="small">{neet_source}</text>
  <text x="509" y="185" class="small">{difficulty}</text>
  {footer_markup}"""
    svg_card(
        path, "Competitive and lab platforms",
        f"CyberDefenders: {cyber_value} labs. NeetCode: {neet_value} solved. "
        f"Verified difficulty baseline: {difficulty}. {' · '.join(footer)}",
        state, body, height=256 + 22 * (len(footer) - 1),
    )


def activity_card(path, state):
    activity = state.get("activity")
    languages = state.get("languages") or [(name, None) for name in TRACKED_LANGUAGES]
    metrics = (
        ("Commits", "commits", "blue"), ("Contributions", "contributions", ""),
        ("Current streak", "current", "green"), ("Longest streak", "longest", ""),
    )
    rows = []
    for index, (label, key, accent) in enumerate(metrics):
        x, y = 30 + index % 2 * 225, 111 + index // 2 * 75
        value = f"{activity[key]:,}" if activity is not None else "—"
        if activity is not None and key in {"current", "longest"}:
            value += "d"
        rows.append(f'<text x="{x}" y="{y}" class="value {accent}">{value}</text>')
        rows.append(f'<text x="{x}" y="{y + 23}" class="label">{label}</text>')

    bars = []
    for index, (name, share) in enumerate(languages):
        y = 78 + index * 26
        color = COLORS[index]
        if name == "Shell":
            name = "Shell / Bash"
        bars.append(f'<text x="485" y="{y + 11}" class="small">{escape(name)}</text>')
        bars.append(f'<rect x="692" y="{y + 2}" width="183" height="7" rx="3" fill="#243347"/>')
        if share:
            bars.append(f'<rect x="692" y="{y + 2}" width="{max(1, 183 * share):.1f}" height="7" rx="3" fill="{color}"/>')
        value = f"{share:.1%}" if share is not None else "—"
        bars.append(f'<text x="930" y="{y + 11}" text-anchor="end" class="small">{value}</text>')
    footer = "Contribution activity over the last 365 days" if activity else "Awaiting the first successful stats sync"
    body = f"""
  <path d="M455 24V222M28 230H932" stroke="#303d4d"/>
  <text x="30" y="49" class="heading">GitHub activity</text>
  <text x="485" y="49" class="heading">Language breakdown</text>
  {"".join(rows)}
  {"".join(bars)}
  <text x="30" y="255" class="small">{escape(footer)}</text>
  <text x="485" y="255" class="small">Share of bytes in public source repositories</text>"""
    svg_card(
        path, "GitHub activity and language breakdown",
        "GitHub commit contributions, contribution streaks, and selected public source languages by byte share.",
        state, body, height=278,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline", action="store_true", help="render from local data without network access")
    options = parser.parse_args()
    ASSETS.mkdir(exist_ok=True)
    platforms = ASSETS / "lab-progress.svg"
    github = ASSETS / "github-stats.svg"
    platform_state = saved_metrics(platforms)
    github_state = saved_metrics(github)
    if not options.offline:
        updates = {
            "cyber": collect(
                "CyberDefenders", public_count, "https://cyberdefenders.org/p/sicksociety",
                ("labsSolved", "solvedLabs", "completedLabsCount", "completedLabs"),
                r"(?:labs\s+(?:solved|completed)|(?:completed|solved)\s+labs)", cap=10_000,
            ),
            "neet": collect(
                "NeetCode", public_count, "https://neetcode.io/user/TitanVex473",
                ("problemsSolved", "totalSolved", "totalProblemsSolved", "solvedCount"),
                r"(?:problems\s+solved|solved\s+problems)", cap=NEETCODE_TOTAL,
            ),
            "repo": collect("NeetCode repository", repository_progress),
        }
        platform_state.update({key: value for key, value in updates.items() if value is not None})
        for key, function in (("activity", github_activity), ("languages", github_languages)):
            value = collect(f"GitHub {key}", function)
            if value is not None:
                github_state[key] = value
    platform_state.pop("use_repo", None)
    platform_card(platforms, platform_state)
    activity_card(github, github_state)


if __name__ == "__main__":
    main()
