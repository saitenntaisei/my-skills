"""Pin every plugin in marketplace.json to the newest upstream commit.

The pin is the last commit that touched the skill folder itself, so changes to
other files or neighbouring skills upstream do not cause an update here.
A plugin that cannot be checked keeps its current pin, and the exit code is 1.
"""
import json
import os
import posixpath
import re
import sys
import urllib.parse
import urllib.request

MARKETPLACE = ".claude-plugin/marketplace.json"


def api(endpoint, **query):
    request = urllib.request.Request(
        f"https://api.github.com/{endpoint}?{urllib.parse.urlencode(query)}",
        headers={"Accept": "application/vnd.github+json"},
    )
    if token := os.environ.get("GITHUB_TOKEN"):
        request.add_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


def latest_sha(plugin):
    source = plugin["source"]
    match = re.fullmatch(r"https://github\.com/([\w.-]+/[\w.-]+?)(?:\.git)?", source["url"])
    if not match:
        raise ValueError(f"not a GitHub URL: {source['url']}")
    repo = match[1]
    (skill,) = plugin["skills"]
    path = posixpath.normpath(posixpath.join(source["path"], skill))
    commits = api(f"repos/{repo}/commits", per_page=1, path=path)
    if not commits:
        raise ValueError(f"no commits for {path!r} in {repo}")
    sha = commits[0]["sha"]
    if not re.fullmatch(r"[0-9a-f]{40}", sha):
        raise ValueError(f"unexpected commit id: {sha!r}")
    # Fails if upstream moved or deleted the directory in that commit.
    api(f"repos/{repo}/contents/{urllib.parse.quote(path)}", ref=sha)
    return sha


def main():
    with open(MARKETPLACE, encoding="utf-8") as file:
        marketplace = json.load(file)
    failed = False
    for plugin in marketplace["plugins"]:
        source = plugin["source"]
        try:
            sha = latest_sha(plugin)
        except Exception as error:
            print(f"::error::{plugin['name']}: {error}")
            failed = True
            continue
        old = source.get("sha")
        print(f"{plugin['name']}: {'unchanged' if old == sha else f'{old} -> {sha}'}")
        source["sha"] = sha
    with open(MARKETPLACE, "w", encoding="utf-8", newline="\n") as file:
        json.dump(marketplace, file, indent=2, ensure_ascii=False)
        file.write("\n")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
