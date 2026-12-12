"""Tests of .github/scripts/collaborators.py on mocked GitHub API answers (no network).

  python3 -I .github/scripts/test_collaborators.py        (or: python3 -m pytest .github/scripts/test_collaborators.py)
"""
import base64, importlib.util, json, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("collaborators", HERE / "collaborators.py")
C = importlib.util.module_from_spec(spec)
spec.loader.exec_module(C)
R = C.REPO


def user(login, typ="User", role="write"):
    return {"login": login, "type": typ, "avatar_url": f"https://avatars.example/{login}", "role_name": role}


def push(login, sha):
    return {"actor": user(login), "after": sha, "activity_type": "push", "ref": "refs/heads/queue-state"}


MESSAGES = {"s1": "queue: setup check by Dana\n\nCo-Authored-By: x", "c1": "queue: Erin claims 3 tasks (ML_a ...)",
            "f1": "queue: Fay finished 2 tasks", "h1": "queue: Fay heartbeats 1 claims", "x1": "Merge something",
            "g1": "queue: setup check by Gus (Gemini, high)"}
PUSHES = {"dana": [push("dana", "s1")], "erin": [push("erin", "c1")], "fay": [push("fay", "f1"), push("fay", "h1")],
          "gus": [push("gus", "g1")], "hal": [push("hal", "x1")]}
STATUS = {"people": [{"who": "Gus (Gemini, high)", "done": 4, "open": 0, "checked": "2026-12-10T00:00:00+00:00"},
                     {"who": "Dana", "done": 0, "open": 0, "checked": "2026-12-11T00:00:00+00:00"}]}


class Mock:
    def __init__(self, collab_ok=True, invites_ok=False, remote=None):
        self.collab_ok, self.invites_ok, self.remote, self.calls, self.put = collab_ok, invites_ok, remote, [], None

    def __call__(self, path, method="GET", body=None):
        self.calls.append((method, path))
        if method == "PUT":
            self.put = (path, body)
            return {}
        if path.startswith(f"/repos/{R}/collaborators"):
            if not self.collab_ok:
                raise C.ApiError(403, "Resource not accessible by integration")
            return [user(l) for l in ("captgouda24", "dana", "erin", "fay", "gus", "hal", "ivy")] + \
                   [user("helper[bot]", "Bot")]
        if path.startswith(f"/repos/{R}/invitations"):
            if not self.invites_ok:
                raise C.ApiError(403, "Resource not accessible by integration")
            return [{"invitee": user("jo"), "created_at": "2026-12-12T01:00:00Z"}]
        if path.startswith(f"/repos/{R}/activity"):
            if "actor=" in path:
                login = path.split("actor=")[1].split("&")[0]
                if "ref=" not in path and login == "ivy":
                    return [{"actor": user("ivy"), "ref": "refs/heads/ivy-fix", "activity_type": "push"}]
                return PUSHES.get(login, [])
            return [push(l, "z") for l in ("fay", "erin")]
        if path.startswith(f"/repos/{R}/issues"):
            return [{"user": user("kim")}]
        if path.startswith(f"/repos/{R}/commits/"):
            return {"commit": {"message": MESSAGES[path.rsplit("/", 1)[1]]}}
        if path.endswith("/status.json"):
            return STATUS
        if path.startswith(f"/repos/{R}/contents/collaborators"):
            return [{"name": "dana.json"}, {"name": "gus-gemini-high.json"}]
        if path.startswith(f"/repos/{R}/contents/docs/collaborators.json"):
            if self.remote is None:
                raise C.ApiError(404, "Not Found")
            return {"sha": "abc", "content": base64.b64encode(json.dumps(self.remote).encode()).decode()}
        raise AssertionError(f"unexpected call {method} {path}")


def by_login(d):
    return {x["login"]: x for x in d["inactive"]}


def test_build_from_collaborators():
    d = C.build(Mock())
    assert d["source"] == "collaborators"
    assert d["active_logins"] == ["fay", "gus"], d["active_logins"]          # finished push; status.json done > 0
    idle = by_login(d)
    assert set(idle) == {"dana", "erin", "hal", "ivy"}, idle                 # owner and bot left out
    assert idle["dana"]["ran_setup_check"] and idle["dana"]["queue_names"] == ["Dana"]
    assert idle["dana"]["setup_checked_at"] == "2026-12-11T00:00:00+00:00"
    assert idle["erin"]["claimed_tasks"] and not idle["erin"]["ran_setup_check"]
    assert idle["hal"]["queue_names"] == [] and idle["hal"]["queue_pushes"] == 1
    assert idle["ivy"]["html_url"] == "https://github.com/ivy" and idle["ivy"]["queue_pushes"] == 0
    assert idle["ivy"]["other_pushes"] == 1 and idle["dana"]["other_pushes"] == 0

    assert d["with_access"] == 6 and d["active_count"] == 2
    assert any("invitations" in n.lower() for n in d["notes"])
    assert "email" not in json.dumps(d)


def test_known_active_not_probed_again():
    m = Mock()
    C.build(m, prev={"active_logins": ["fay", "gus"]})
    assert not any("actor=fay" in p or "actor=gus" in p for _, p in m.calls)


def test_invitations_listed_when_readable():
    idle = by_login(C.build(Mock(invites_ok=True)))
    assert idle["jo"]["pending_invite"] and idle["jo"]["invited_at"] == "2026-12-12T01:00:00Z"


def test_fallback_when_collaborators_refused():
    d = C.build(Mock(collab_ok=False))
    assert d["source"] == "fallback" and any("Could not list collaborators" in n for n in d["notes"])
    assert set(by_login(d)) == {"erin", "kim"} and d["active_logins"] == ["fay"]


def test_commit_only_when_changed():
    m = Mock()
    d = C.main(["--commit", "docs/collaborators.json"], api=m)
    assert m.put and m.put[0].endswith("/contents/docs/collaborators.json") and "[skip ci]" in m.put[1]["message"]
    assert "sha" not in m.put[1]
    m2 = Mock(remote={**d, "generated": "2000-01-01T00:00:00+00:00"})
    C.main(["--commit", "docs/collaborators.json"], api=m2)
    assert m2.put is None                                                    # only the timestamp differs
    m3 = Mock(remote={**d, "inactive": d["inactive"][:1]})
    C.main(["--commit", "docs/collaborators.json"], api=m3)
    assert m3.put and m3.put[1]["sha"] == "abc"


def test_paged_follows_link_next():
    def api(url):
        n = int(url.split("p=")[1]) if "p=" in url else 0
        page = C.Page(range(n * 100, n * 100 + (100 if n < 2 else 5)))
        page.next = f"/x?cursor&p={n + 1}" if n < 2 else None
        return page
    assert len(C.paged(api, "/x")) == 205 and len(C.paged(api, "/x", pages=2)) == 200


if __name__ == "__main__":
    for k, f in list(globals().items()):
        if k.startswith("test_"):
            f()
            print("ok", k)
