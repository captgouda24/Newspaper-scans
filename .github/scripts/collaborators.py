"""Who has access to the repository but has not done anything yet: writes docs/collaborators.json for the dashboard
(docs/index.html, section "Have access, nothing done yet"). Run hourly by .github/workflows/collaborators.yml.

  python3 -I .github/scripts/collaborators.py --out docs/collaborators.json            # write a local file
  python3 -I .github/scripts/collaborators.py --commit docs/collaborators.json         # update main via the API
Token: GH_TOKEN (or GITHUB_TOKEN). Standard library only.

What it can see, and how:
  - Who has access: GET /repos/{repo}/collaborators?affiliation=all. The workflow's GITHUB_TOKEN can normally list
    them (a GitHub App installation token with metadata: read). If that is refused, the list falls back to the logins
    seen anywhere in the repository: pushes (GET /repos/{repo}/activity) and issue authors labelled access-request.
    The fallback cannot see people who were added and never touched the repository; the JSON says which source was used.
  - Pending invitations: GET /repos/{repo}/invitations needs admin rights, which GITHUB_TOKEN cannot be given. With a
    repository secret COLLABORATORS_TOKEN (a token of an admin of the repo) the workflow uses that and lists them too.
  - Invitation or acceptance dates: GitHub does not publish when an invitation was accepted; only a pending
    invitation has a date (created_at), shown when the invitations can be read.
  - Done something: every commit on queue-state has the shared author "newspaper-queue", so commit authors cannot tell
    people apart. Instead the repository activity API says which login pushed each queue-state commit; the head
    commit's message ("queue: <who> finished 3 tasks", "queue: setup check by <who>", ...) gives the --who name the
    login used. A login has done something when one of its pushes finished a task, or when one of its --who names has
    finished tasks or holds claims in status.json. Logins seen to have done something are remembered in the JSON
    (active_logins) and not looked up again.
  - Pushes to other branches (other_pushes, e.g. a pull-request branch) are shown but do not count as queue work.
  - Ran the setup check: a "setup check by <who>" push by that login, or a --who name of the login with a setup check
    in status.json (people[].checked) or a collaborators/<slug>.json on queue-state.
The owner account and bots are left out. Only GitHub logins, avatar URLs and the --who names volunteers chose are
written; no emails or real names.
"""
import argparse, base64, datetime as dt, json, os, re, sys, urllib.error, urllib.parse, urllib.request

REPO = os.environ.get("GITHUB_REPOSITORY", "captgouda24/Newspaper-scans")
OWNER = REPO.split("/")[0]
API = "https://api.github.com"
BRANCH = "queue-state"
MAX_MESSAGES = 15          # head-commit messages read per login per run (API budget: GITHUB_TOKEN has 1,000/hour)
DONE_VERBS = ("finished",)
WORK_VERBS = ("claims", "resumes", "checkpoints", "heartbeats", "releases")
MSG = re.compile(r"^queue: (?:setup check by (?P<setup>.+)|calibration \S+ for (?P<cal>.+?): (?:pass|fail)"
                 r"|(?P<who>.+?) (?P<verb>finished|claims|resumes|checkpoints|heartbeats|releases)\b)")


class Page(list):
    """A list answer, with the URL of the next page (Link: rel="next"), if any."""
    next = None


class ApiError(Exception):
    def __init__(self, status, msg):
        super().__init__(f"HTTP {status}: {msg}")
        self.status = status


def http_api(path, method="GET", body=None):
    tok = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN") or ""
    url = path if path.startswith("http") else API + path
    if not url.startswith(API + "/"):
        tok = ""                                    # the token goes to api.github.com only
    req = urllib.request.Request(url, method=method,
                                 data=None if body is None else json.dumps(body).encode(),
                                 headers={"Accept": "application/vnd.github+json", "User-Agent": "newspaper-scans-dashboard",
                                          "X-GitHub-Api-Version": "2022-11-28",
                                          **({"Authorization": f"Bearer {tok}"} if tok else {})})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            raw = r.read()
            out = json.loads(raw) if raw else None
            if isinstance(out, list):
                out = Page(out)
                m = re.search(r'<([^>]+)>;\s*rel="next"', r.headers.get("Link") or "")
                out.next = m[1] if m else None
            return out
    except urllib.error.HTTPError as e:
        raise ApiError(e.code, e.read()[:300].decode("utf-8", "replace")) from None


def slug(s):    # as scripts/queue.py slug(): the file name of collaborators/<slug>.json
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-") or "anon"


def is_bot(u):
    login = u.get("login", "")
    return u.get("type") == "Bot" or login.endswith("[bot]") or login.lower() in ("github-actions", "dependabot")


def paged(api, path, pages=10):
    """Up to `pages` pages of a list endpoint, following Link rel="next" (page numbers and the activity API's cursors)."""
    out, url = [], f"{path}{'&' if '?' in path else '?'}per_page=100"
    for _ in range(pages):
        got = api(url) or []
        out += got
        url = getattr(got, "next", None)
        if not url or len(got) < 100:
            break
    return out


def list_access(api, notes):
    """(users, source): everyone with access as GitHub user dicts, plus pending invitees (pending=True)."""
    users, source = {}, "collaborators"
    try:
        for u in paged(api, f"/repos/{REPO}/collaborators?affiliation=all"):
            users[u["login"]] = {**u, "pending": False}
    except ApiError as e:
        source = "fallback"
        notes.append(f"Could not list collaborators ({e}); listing logins seen in the repository instead, which misses "
                     "people who were added and never touched it.")
        for a in paged(api, f"/repos/{REPO}/activity?activity_type=push", pages=30):
            if a.get("actor"):
                users.setdefault(a["actor"]["login"], {**a["actor"], "pending": False})
        try:
            for i in paged(api, f"/repos/{REPO}/issues?state=all&labels=access-request", pages=3):
                users.setdefault(i["user"]["login"], {**i["user"], "pending": False})
        except ApiError:
            pass
    try:
        for inv in paged(api, f"/repos/{REPO}/invitations", pages=3):
            u = inv.get("invitee") or {}
            if u.get("login") and u["login"] not in users:
                users[u["login"]] = {**u, "pending": True, "invited_at": inv.get("created_at")}
    except ApiError as e:
        notes.append(f"Pending invitations not readable ({e.status}; needs an admin token: repository secret "
                     "COLLABORATORS_TOKEN). Accepted-invitation dates are not published by GitHub.")
    return users, source


def queue_people(api, notes):
    try:
        st = api(f"https://raw.githubusercontent.com/{REPO}/{BRANCH}/status.json")
        people = {p["who"]: p for p in (st or {}).get("people") or [] if p.get("who")}
    except (ApiError, ValueError, OSError) as e:
        notes.append(f"status.json not readable ({e}).")
        people = {}
    try:
        files = {f["name"][:-5] for f in api(f"/repos/{REPO}/contents/collaborators?ref={BRANCH}") or []
                 if f.get("name", "").endswith(".json")}
    except ApiError as e:
        notes.append(f"collaborators/ on {BRANCH} not readable ({e.status}).")
        files = set()
    return people, files


def probe(api, login, people, files, cache):
    """What one login has done on queue-state: {names, active, setup, setup_at, claimed}."""
    r = {"names": [], "active": False, "setup": False, "setup_at": None, "claimed": False}
    pushes = api(f"/repos/{REPO}/activity?actor={urllib.parse.quote(login)}&ref=refs/heads/{BRANCH}"
                 f"&activity_type=push&per_page=100") or []
    # oldest first (setup check, first claims), then the most recent (finished), so a few reads decide most logins
    shas = [p["after"] for p in reversed(pushes) if p.get("after")]
    order = list(dict.fromkeys(shas[:MAX_MESSAGES // 2] + shas[::-1][:MAX_MESSAGES - MAX_MESSAGES // 2]))
    for sha in order:
        if sha not in cache:
            try:
                cache[sha] = ((api(f"/repos/{REPO}/commits/{sha}") or {}).get("commit") or {}).get("message", "")
            except ApiError:
                cache[sha] = ""
        m = MSG.match(cache[sha].split("\n", 1)[0])
        if not m:
            continue
        name = (m["setup"] or m["cal"] or m["who"] or "").strip()
        if name and name not in r["names"]:
            r["names"].append(name)
        if m["setup"]:
            r["setup"] = True
        if m["verb"] in DONE_VERBS:
            r["active"] = True
        elif m["verb"] in WORK_VERBS:
            r["claimed"] = True
        if r["active"]:
            break
    for n in r["names"]:
        p = people.get(n) or {}
        if (p.get("done") or 0) > 0 or (p.get("open") or 0) > 0:
            r["active"] = True
        if p.get("checked"):
            r["setup"] = True
            r["setup_at"] = max(r["setup_at"] or "", p["checked"])
        if slug(n) in files:
            r["setup"] = True
    r["pushes"] = len(pushes)
    return r


def build(api, prev=None, now=None):
    prev = prev or {}
    notes = []
    users, source = list_access(api, notes)
    people, files = queue_people(api, notes)
    known_active = set(prev.get("active_logins") or [])
    active, idle, cache = [], [], {}
    for login in sorted(users, key=str.lower):
        u = users[login]
        if login.lower() == OWNER.lower() or is_bot(u):
            continue
        if login in known_active and not u.get("pending"):
            active.append(login)
            continue
        r = probe(api, login, people, files, cache) if not u.get("pending") else \
            {"names": [], "active": False, "setup": False, "setup_at": None, "claimed": False, "pushes": 0}
        if r["active"]:
            active.append(login)
            continue
        other = 0
        if not u.get("pending"):     # work outside the queue (a pull-request branch, a fix on main): shown, not counted
            try:
                other = sum(1 for a in api(f"/repos/{REPO}/activity?actor={urllib.parse.quote(login)}&per_page=100") or []
                            if a.get("ref") != f"refs/heads/{BRANCH}")
            except ApiError:
                pass
        idle.append({"login": login, "html_url": f"https://github.com/{login}",
                     "avatar_url": u.get("avatar_url") or f"https://github.com/{login}.png",
                     "role": u.get("role_name") or ("invited" if u.get("pending") else None),
                     "pending_invite": bool(u.get("pending")), "invited_at": u.get("invited_at"),
                     "queue_names": r["names"], "ran_setup_check": r["setup"], "setup_checked_at": r["setup_at"],
                     "claimed_tasks": r["claimed"], "queue_pushes": r["pushes"], "other_pushes": other})
    return {"generated": (now or dt.datetime.now(dt.timezone.utc)).isoformat(timespec="seconds"),
            "source": source, "notes": notes,
            "with_access": len(active) + len(idle), "active_count": len(active),
            "active_logins": sorted(active, key=str.lower), "inactive": idle}


def same(a, b):
    strip = lambda d: {k: v for k, v in (d or {}).items() if k != "generated"}
    return strip(a) == strip(b)


def read_remote(api, path):
    """(json, sha) of path on main, or (None, None)."""
    try:
        f = api(f"/repos/{REPO}/contents/{path}?ref=main")
        return json.loads(base64.b64decode(f["content"])), f["sha"]
    except ApiError as e:
        if e.status == 404:
            return None, None
        raise


def main(argv=None, api=http_api):
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--out", help="write the JSON to this local file")
    g.add_argument("--commit", metavar="PATH", help="update PATH on main through the contents API when the list changed")
    a = ap.parse_args(argv)
    if a.out:
        prev = None
        if os.path.exists(a.out):
            try:
                prev = json.load(open(a.out))
            except ValueError:
                pass
        d = build(api, prev)
        with open(a.out, "w") as f:
            json.dump(d, f, indent=1)
            f.write("\n")
        print(f"{len(d['inactive'])} of {d['with_access']} with access have done nothing yet (source: {d['source']})")
        return d
    prev, sha = read_remote(api, a.commit)
    d = build(api, prev)
    print(f"{len(d['inactive'])} of {d['with_access']} with access have done nothing yet (source: {d['source']})")
    for n in d["notes"]:
        print(f"note: {n}")
    if same(prev, d):
        print("unchanged; nothing committed")
        return d
    body = {"message": f"dashboard: collaborators list ({len(d['inactive'])} with access, nothing done) [skip ci]",
            "content": base64.b64encode((json.dumps(d, indent=1) + "\n").encode()).decode(), "branch": "main"}
    if sha:
        body["sha"] = sha
    api(f"/repos/{REPO}/contents/{a.commit}", method="PUT", body=body)
    print(f"committed {a.commit} to main")
    return d


if __name__ == "__main__":
    main()
