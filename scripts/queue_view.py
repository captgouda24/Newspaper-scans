"""Read a queue folder (a checkout of the queue-state branch) whether it is a full or a SPARSE checkout.

Why (2026-12-10): a full checkout of queue-state is ~575,000 files in ~90,000 folders (one file per task in
tasks/params, tasks/virtual, claims and done; two per issue in results/): about 661,000 inodes. Codex Cloud's
filesystem has 524,288, and the queue clone died half-way with 4 GB of disk still free. A sparse queue folder checks
out only the small folders (queue.SPARSE_CONE: ~4,000 files); every other file stays in git's object store (a few
pack files) and is marked skip-worktree in git's index.

QPath looks like a pathlib.Path (`/`, exists, is_file, is_dir, read_text, read_bytes, write_text, mkdir, unlink,
iterdir, glob, rglob, name, stem, parent, open, os.fspath) and answers for a file that is not checked out from the
index (`git ls-files -s -t`: path -> blob id, skip-worktree entries only) and the object store (one long-running
`git cat-file --batch`). A real file in the folder always wins: files a queue command writes outside the checked-out
folders are real files until queue.py pushes them and then settles them (skip-worktree, file removed). In a full
checkout (core.sparseCheckout off) a QPath is plain files.

Loaded by path (scripts/ on sys.path would shadow Python's own `queue` with scripts/queue.py):
    spec = importlib.util.spec_from_file_location("newspaper_queue_view", ROOT / "scripts" / "queue_view.py")
or through scripts/queue.py (queue.WT is a QPath; queue.view_path(p) wraps any folder).

THE ARCHIVE (2026-12-10, notes/queue_footprint.md Stage B). scripts/queue_compact.py moves the files of tasks finished
more than 6 hours ago (tasks/params, tasks/virtual, claims, results/<type>/<id>/) into immutable files on the branch:
    archive/FORMAT                               the format number (ARCHIVE_FORMAT); newer than this code: refuse
    archive/index/<part>.tsv.gz                  one line per archived item: kind, task id, file names (results)
    archive/<kind>/<part>.jsonl.gz               the files: one line per file, "<path>\t<content>"
<part> is the hour the tasks were finished (YYYYMMDDHH, UTC), with "-<n>" for a later part of the same hour. <kind> is
claims, virtual, params/<type> or results/<type>. <content> is the file as a JSON string (a file that is valid UTF-8;
it reads back byte-identical) or "=" and base64. done/<id>.json markers are NOT archived.
QPath reads through to the archive, in full and sparse folders: a path that is neither a file nor (sparse) in git's
index but is archived exists, reads, globs and lists as before. A real file (or git index entry) wins; a results
folder with any live file hides its archived files entirely (a re-finished task replaces its results). Archive
files are read once per process and kept in a memory-bounded cache (QUEUE_ARCHIVE_CACHE_MB, default 96): bulk scans
should read through read_texts / iter_texts, which read each archive file once whatever the order of the paths.
"""
import atexit, base64, bisect, collections, fnmatch, gzip, io, json, os, re, subprocess, sys, threading
from pathlib import Path

_VIEWS = {}
ARCHIVE_FORMAT = 1                  # the archive layout this code reads (archive/FORMAT on the branch)
ARCHIVE_DIR = "archive"
SIMPLE_KINDS = {"claims": "claims/", "virtual": "tasks/virtual/"}    # kind -> folder of <id>.json (params: per type)


def git_version():
    """(major, minor) of the git on PATH, or (0, 0)."""
    try:
        out = subprocess.run(["git", "--version"], capture_output=True, text=True, timeout=30).stdout
        m = re.search(r"(\d+)\.(\d+)", out)
        return (int(m.group(1)), int(m.group(2))) if m else (0, 0)
    except Exception:
        return (0, 0)


class View:
    """The index and object reads of one queue folder. Caches are tied to the index file (its size, time and inode):
    any git command that rewrites the index drops them; queue.py's own index edits (remove) keep them up to date."""

    def __init__(self, root):
        self.root = Path(root)
        self.root_s = str(self.root)
        self._gitdir = None
        self._index_file = None
        self._spfile = None
        self._sp_key = object()
        self._sparse = False
        self._cone_tops = frozenset()
        self._cone = ()           # cone-mode folders checked out with everything below them
        self._ikey = None
        self._idx = {}            # top folder -> (sorted paths, {path: blob id}) of skip-worktree entries
        self._cat = None
        self._cat_lock = threading.Lock()
        self._archive = None

    @property
    def archive(self):
        """The folder's Archive (archived tasks' files; see the module notes)."""
        if self._archive is None:
            self._archive = Archive(self)
        return self._archive

    # ---- git dir, sparse state
    def git(self, *args, input=None):
        return subprocess.run(["git", "-c", "core.quotepath=off", *args], cwd=str(self.root), input=input,
                              capture_output=True, stdin=None if input is not None else subprocess.DEVNULL)

    def gitdir(self):
        if self._gitdir is None:
            g = self.root / ".git"
            if g.is_file():                      # a linked worktree: "gitdir: <path>"
                try:
                    t = g.read_text().strip()
                    if t.startswith("gitdir:"):
                        g = Path(t.split(":", 1)[1].strip())
                        g = g if g.is_absolute() else (self.root / g).resolve()
                except OSError:
                    pass
            self._gitdir = g
            self._spfile = g / "info" / "sparse-checkout"
        return self._gitdir

    def sparse(self):
        """True when this folder is a sparse checkout (cone mode): files outside self.cone() come from git. One stat
        of git's index per call: `sparse-checkout set` / `disable` rewrite the index too."""
        self._check_index()
        return self._sparse

    def _check_sparse(self):
        self.gitdir()
        try:
            st = os.stat(self._spfile)
            k = (st.st_mtime_ns, st.st_size)
        except OSError:
            k = None
        if k != self._sp_key:
            self._sp_key = k
            self._sparse, self._cone, self._cone_tops = False, (), frozenset()
            if k is not None:
                r = self.git("config", "--bool", "core.sparseCheckout")
                if r.returncode == 0 and r.stdout.strip() == b"true":
                    self._sparse = True
                    r = self.git("sparse-checkout", "list")
                    if r.returncode == 0:
                        self._cone = tuple(l.strip().strip("/") for l in r.stdout.decode("utf-8", "replace")
                                           .splitlines() if l.strip())
                        self._cone_tops = frozenset(d.split("/", 1)[0] for d in self._cone)
            self._idx.clear()

    def cone(self):
        """The folders a sparse checkout has (root files and files directly in their parent folders are in too)."""
        self.sparse()
        return self._cone

    def in_cone(self, rel):
        """True if this path (a file or folder) is checked out in full in a sparse folder (the cone's own folders and
        everything below them; files in the root folder; files directly in a parent folder of a cone folder)."""
        if not self.sparse():
            return True
        top, slash, _ = rel.partition("/")
        if slash and top not in self._cone_tops:
            return False                    # the common case, fast: inside a top folder the cone does not touch
        if any(rel == d or rel.startswith(d + "/") for d in self._cone):
            return True
        parent = rel.rpartition("/")[0]
        if parent == "" or any(d.startswith(parent + "/") for d in self._cone):
            # a file directly in the root or in a parent of a cone folder; a folder there is out unless it is a parent
            return not self.is_vdir(rel) or any(d.startswith(rel + "/") for d in self._cone)
        return False

    # ---- index entries that are not checked out (skip-worktree)
    def _check_index(self):
        if self._index_file is None:
            self._index_file = str(self.gitdir() / "index")
        try:
            st = os.stat(self._index_file)
            k = (st.st_mtime_ns, st.st_size, st.st_ino)
        except OSError:
            k = None
        if k != self._ikey:
            self._idx.clear()
            self._ikey = k
            self._check_sparse()
            if self._archive is not None:
                self._archive.invalidate()

    def _top(self, rel):
        top = rel.split("/", 1)[0]
        self._check_index()
        if top not in self._idx:
            paths, sha = [], {}
            r = self.git("ls-files", "-s", "-t", "-z", "--", top + "/")
            for e in r.stdout.split(b"\0"):
                if not e.startswith(b"S "):
                    continue
                meta, _, p = e.partition(b"\t")
                p = p.decode("utf-8", "surrogateescape")
                paths.append(p)
                sha[p] = meta.split()[2].decode()
            paths.sort()
            self._idx[top] = (paths, sha)
        return self._idx[top]

    def blob_id(self, rel):
        if not rel or not self.sparse():
            return None
        return self._top(rel)[1].get(rel)

    def is_vdir(self, rel):
        """True if some file below this folder is in the index and not checked out."""
        if not self.sparse():
            return False
        if not rel:
            return True
        paths = self._top(rel)[0]
        pre = rel + "/"
        i = bisect.bisect_left(paths, pre)
        return i < len(paths) and paths[i].startswith(pre)

    def vchildren(self, rel):
        """{name: is_folder} of the entries directly below this folder that are not checked out."""
        out = {}
        if not self.sparse():
            return out
        if not rel:
            for top in self._top_folders():
                out[top] = True
            return out
        paths = self._top(rel)[0]
        pre = rel + "/"
        i = bisect.bisect_left(paths, pre)
        n = len(pre)
        while i < len(paths) and paths[i].startswith(pre):
            name, slash, _ = paths[i][n:].partition("/")
            out[name] = bool(slash)
            if slash:       # skip the rest of this subfolder
                i = bisect.bisect_left(paths, pre + name + "0", i)   # "0" sorts right after "/"
            else:
                i += 1
        return out

    def _top_folders(self):
        r = self.git("ls-files", "-t", "-z")
        return sorted({e[2:].decode("utf-8", "surrogateescape").split("/", 1)[0]
                       for e in r.stdout.split(b"\0") if e.startswith(b"S ") and b"/" in e})

    def vfiles_below(self, rel):
        """Every not-checked-out file at or below this path."""
        if not self.sparse() or not rel:
            return []
        paths, sha = self._top(rel)
        out = [rel] if rel in sha else []
        pre = rel + "/"
        i = bisect.bisect_left(paths, pre)
        while i < len(paths) and paths[i].startswith(pre):
            out.append(paths[i]); i += 1
        return out

    def remove(self, rels):
        """Drop these not-checked-out files from the index (a delete outside the checked-out folders: there is no file
        for `git add -A` to see missing). Keeps the caches in step."""
        rels = [r for r in rels if r]
        if not rels:
            return
        r = self.git("update-index", "--force-remove", "-z", "--stdin",
                     input=b"".join(x.encode("utf-8", "surrogateescape") + b"\0" for x in rels))
        if r.returncode != 0:
            raise RuntimeError("git update-index --force-remove failed: " + r.stderr.decode("utf-8", "replace"))
        for x in rels:
            t = self._idx.get(x.split("/", 1)[0])
            if t and x in t[1]:
                del t[1][x]
                i = bisect.bisect_left(t[0], x)
                if i < len(t[0]) and t[0][i] == x:
                    del t[0][i]
        try:
            st = os.stat(self.gitdir() / "index")
            self._ikey = (st.st_mtime_ns, st.st_size, st.st_ino)
        except OSError:
            self._ikey = None

    # ---- objects
    def _catfile(self):
        if self._cat is None or self._cat.poll() is not None:
            self._cat = subprocess.Popen(["git", "cat-file", "--batch"], cwd=str(self.root), stdin=subprocess.PIPE,
                                         stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            atexit.register(self.close)
        return self._cat

    def read_blob(self, sha):
        with self._cat_lock:
            p = self._catfile()
            p.stdin.write(sha.encode() + b"\n")
            p.stdin.flush()
            hdr = p.stdout.readline().split()
            if len(hdr) < 3 or hdr[1] == b"missing":
                raise FileNotFoundError(f"git object {sha} is missing")
            data = p.stdout.read(int(hdr[2]) + 1)
            return data[:-1]

    def read_many(self, shas):
        """The contents of many blobs, in order, pipelined (a writer thread feeds cat-file while this reads): ~3x
        faster than one read_blob per file for the 100,000-file scans of load_tasks and write_status."""
        out = []
        with self._cat_lock:
            p = self._catfile()

            def feed():
                try:
                    for i in range(0, len(shas), 2000):
                        p.stdin.write(b"".join(x.encode() + b"\n" for x in shas[i:i + 2000]))
                    p.stdin.flush()
                except OSError:
                    pass
            t = threading.Thread(target=feed, daemon=True)
            t.start()
            for _ in shas:
                hdr = p.stdout.readline().split()
                if len(hdr) < 3 or hdr[1] == b"missing":
                    out.append(None)
                    continue
                out.append(p.stdout.read(int(hdr[2]) + 1)[:-1])
            t.join()
        return out

    def close(self):
        p, self._cat = self._cat, None
        if p is not None:
            try:
                p.stdin.close()
                p.wait(timeout=10)
            except Exception:
                try:
                    p.kill()
                except Exception:
                    pass


# ---------------------------------------------------------------- the archive (see the module notes)
def part_key(part):
    """Sort key of a part name: (hour, n) for "<YYYYMMDDHH>" and "<YYYYMMDDHH>-<n>"."""
    h, _, n = part.partition("-")
    return (h, int(n) if n.isdigit() else 0)


def encode_record(rel, data):
    """One archive line (bytes, no newline) for the file rel with content data (bytes)."""
    if "\t" in rel or "\n" in rel:
        raise ValueError(f"path not archivable: {rel!r}")
    try:
        payload = json.dumps(data.decode("utf-8"), ensure_ascii=False).encode("utf-8")
    except UnicodeDecodeError:
        payload = b"=" + base64.b64encode(data)
    return rel.encode("utf-8", "surrogateescape") + b"\t" + payload


def decode_payload(payload):
    """The file's bytes from the content part of an archive line."""
    if payload[:1] == b"=":
        return base64.b64decode(payload[1:])
    return json.loads(payload).encode("utf-8")


def decode_record(line):
    """(rel, bytes) of one archive line."""
    tab = line.index(b"\t")
    return line[:tab].decode("utf-8", "surrogateescape"), decode_payload(line[tab + 1:])


def split_part(blob):
    """{rel: undecoded content} of an archive data file: a file's content is decoded only when it is read."""
    out = {}
    for ln in gzip.decompress(blob).split(b"\n"):
        if ln:
            tab = ln.index(b"\t")
            out[ln[:tab].decode("utf-8", "surrogateescape")] = ln[tab + 1:]
    return out


def decode_part(blob):
    """[(rel, bytes)] of an archive data file (the gzip'd bytes)."""
    return [decode_record(ln) for ln in gzip.decompress(blob).split(b"\n") if ln]


def item_paths(kind, tid, names=()):
    """The queue paths an archived item stands for."""
    if kind == "claims":
        return [f"claims/{tid}.json"]
    if kind == "virtual":
        return [f"tasks/virtual/{tid}.json"]
    if kind.startswith("params/"):
        return [f"tasks/params/{tid}.json"]
    if kind.startswith("results/"):
        return [f"{kind}/{tid}/{n}" for n in names]
    raise ValueError(f"unknown archive kind {kind!r}")


class Archive:
    """The archive of one queue folder: its index (every archived item: kind, part, file names) and a memory-bounded
    cache of its data files. Reloaded when git's index changes (a sync, a reset) or on invalidate()."""

    def __init__(self, v):
        self.v = v
        self._stale = True
        self._parts = []              # sorted part names loaded
        self._key = None              # the index parts' names (and blob ids) loaded
        self.files = {}               # folder ("claims", "tasks/virtual", "tasks/params") -> {"<id>.json": (kind, part)}
        self.res = {}                 # result type -> {task id: (part, frozenset of file names)}
        self._resdirs = {}            # (type, task id) -> {sub folder: True} below the task folder
        self._data = collections.OrderedDict()   # (kind, part) -> {rel: bytes}
        self._data_bytes = 0
        self._loads = collections.Counter()
        self._warned = False
        self._loading = False
        self.cap = float(os.environ.get("QUEUE_ARCHIVE_CACHE_MB", "96")) * 1e6

    def invalidate(self):
        self._stale = True

    def ensure(self):
        if not self._stale or self._loading:
            return
        self._loading = True
        try:
            self._refresh()
            self._stale = False
        finally:
            self._loading = False

    def _refresh(self):
        idx = QPath(self.v, f"{ARCHIVE_DIR}/index")
        try:
            names = sorted((n for n in idx._names() if n.endswith(".tsv.gz")), key=lambda n: part_key(n[:-7]))
        except (FileNotFoundError, NotADirectoryError):
            names = []
        key = tuple((n, self.v.blob_id(f"{ARCHIVE_DIR}/index/{n}")) for n in names)
        if key == self._key:
            return
        old = set(self._key or ())
        new = [k for k in key if k not in old]
        if self._key is None or len(old - set(key)) or (new and self._parts and
                                                         part_key(new[0][0][:-7]) < part_key(self._parts[-1])):
            self.files, self.res, self._resdirs, self._parts = {}, {}, {}, []     # a part went away or came early
            self._data.clear(); self._data_bytes = 0
            new = list(key)
        blobs = read_bytes_many([idx / n for n, _ in new])
        for (n, _), b in zip(new, blobs):
            if b is None:
                continue
            part = sys.intern(n[:-7])
            for ln in gzip.decompress(b).decode("utf-8", "surrogateescape").split("\n"):
                if not ln or ln.startswith("#"):
                    continue
                kind, tid, names = (ln.split("\t") + ["", ""])[:3]
                if kind.startswith("results/"):
                    typ = kind[8:]
                    fs = frozenset(names.split("|")) if names else frozenset()
                    self.res.setdefault(typ, {})[tid] = (part, fs)     # a later part replaces the whole folder
                    self._resdirs.pop((typ, tid), None)
                else:
                    folder = item_paths(kind, tid)[0].rpartition("/")[0]
                    self.files.setdefault(folder, {})[tid + ".json"] = (sys.intern(kind), part)
            self._parts.append(part)
        self._parts.sort(key=part_key)
        self._key = key

    def empty(self):
        self.ensure()
        return not self.files and not self.res

    # ---- lookups (rel: a path in the queue folder, forward slashes)
    @staticmethod
    def archivable(rel):
        return rel.startswith(("claims/", "tasks/", "results/"))

    def locate(self, rel):
        """(kind, part) holding this file, or None. Does not look at live files (QPath does)."""
        if not self.archivable(rel):
            return None
        self.ensure()
        if rel.startswith("results/"):
            p = rel.split("/", 3)
            if len(p) < 4:
                return None
            e = self.res.get(p[1], {}).get(p[2])
            return (f"results/{p[1]}", e[0]) if e and p[3] in e[1] else None
        folder, _, name = rel.rpartition("/")
        return self.files.get(folder, {}).get(name)

    def result_folder(self, rel):
        """"results/<type>/<id>" if rel is in an archived results folder (or is one), else None."""
        if not rel.startswith("results/"):
            return None
        p = rel.split("/", 3)
        if len(p) < 3:
            return None
        self.ensure()
        return f"results/{p[1]}/{p[2]}" if p[2] in self.res.get(p[1], {}) else None

    def _subdirs(self, typ, tid):
        k = (typ, tid)
        if k not in self._resdirs:
            ds = set()
            for n in self.res[typ][tid][1]:
                parts = n.split("/")
                for i in range(1, len(parts)):
                    ds.add("/".join(parts[:i]))
            self._resdirs[k] = ds
        return self._resdirs[k]

    def is_dir(self, rel):
        if rel in ("", ):
            return False
        self.ensure()
        if rel in self.files and self.files[rel]:
            return True
        if rel == "tasks":
            return any(self.files.get(f) for f in ("tasks/params", "tasks/virtual"))
        if rel == "results":
            return any(self.res.values())
        if not rel.startswith("results/"):
            return False
        p = rel.split("/", 3)
        d = self.res.get(p[1])
        if not d:
            return False
        if len(p) == 2:
            return True
        if p[2] not in d:
            return False
        return len(p) == 3 or p[3] in self._subdirs(p[1], p[2])

    def children(self, rel):
        """{name: is_folder} of archived entries directly in this folder."""
        self.ensure()
        if rel == "":
            out = {}
            if self.files.get("claims"):
                out["claims"] = True
            if self.is_dir("tasks"):
                out["tasks"] = True
            if self.is_dir("results"):
                out["results"] = True
            return out
        if rel == "tasks":
            return {f.split("/")[1]: True for f in ("tasks/params", "tasks/virtual") if self.files.get(f)}
        if rel in self.files:
            return dict.fromkeys(self.files[rel], False)
        if rel == "results":
            return {t: True for t, d in self.res.items() if d}
        if not rel.startswith("results/"):
            return {}
        p = rel.split("/", 3)
        d = self.res.get(p[1]) or {}
        if len(p) == 2:
            return dict.fromkeys(d, True)
        if p[2] not in d:
            return {}
        pre = "" if len(p) == 3 else p[3] + "/"
        subs, out = self._subdirs(p[1], p[2]), {}
        for n in d[p[2]][1]:
            if n.startswith(pre):
                head = n[len(pre):].split("/", 1)[0]
                out[head] = (pre + head) in subs
        return out

    def items(self):
        """Every archived item: (kind, task id, part, file names)."""
        self.ensure()
        for folder, d in self.files.items():
            for name, (kind, part) in d.items():
                yield kind, name[:-5], part, ()
        for typ, d in self.res.items():
            for tid, (part, names) in d.items():
                yield f"results/{typ}", tid, part, tuple(sorted(names))

    def task_ids(self):
        """Every task id with anything archived."""
        self.ensure()
        out = set()
        for d in self.files.values():
            out.update(n[:-5] for n in d)
        for d in self.res.values():
            out.update(d)
        return out

    # ---- data
    def data_file(self, kind, part):
        return f"{ARCHIVE_DIR}/{kind}/{part}.jsonl.gz"

    def record(self, kind, part, rel):
        """The bytes of one archived file (None if this part does not hold it)."""
        p = self.records(kind, part).get(rel)
        return None if p is None else decode_payload(p)

    def records(self, kind, part):
        """{rel: undecoded content} of one archive data file (cached; least recently used dropped past the cap).
        decode_payload() gives a file's bytes."""
        k = (kind, part)
        d = self._data.get(k)
        if d is not None:
            self._data.move_to_end(k)
            return d
        blob = QPath(self.v, self.data_file(kind, part)).read_bytes()
        d = split_part(blob)
        self._loads[k] += 1
        if self._loads[k] >= 4 and not self._warned:
            self._warned = True
            sys.stderr.write(f"note: archive file {self.data_file(kind, part)} read {self._loads[k]} times in this "
                             "process (cache too small for this scan): bulk reads should go through read_texts / "
                             "iter_texts, or raise QUEUE_ARCHIVE_CACHE_MB\n")
        n = sum(len(x) for x in d.values())
        self._data[k] = d
        self._data_bytes += n
        while self._data_bytes > self.cap and len(self._data) > 1:
            _, old = self._data.popitem(last=False)
            self._data_bytes -= sum(len(x) for x in old.values())
        return d

    def read(self, rel):
        loc = self.locate(rel)
        if loc is None:
            return None
        return self.record(*loc, rel)


def view(root):
    """The View of a queue folder (one per folder per process)."""
    k = os.path.abspath(os.fspath(root))
    if k not in _VIEWS:
        _VIEWS[k] = View(k)
    return _VIEWS[k]


def _norm(rel):
    rel = rel.replace("\\", "/")
    parts = [p for p in rel.split("/") if p not in ("", ".")]
    return "/".join(parts)


def _decode(data, encoding=None, errors=None):
    import locale
    t = data.decode(encoding or locale.getpreferredencoding(False), errors or "strict")
    return t.replace("\r\n", "\n").replace("\r", "\n")


class QPath(os.PathLike):
    """A path in a queue folder that also answers for files a sparse checkout leaves out (see the module notes)."""
    __slots__ = ("_v", "_rel", "_s")

    def __init__(self, root, rel=""):
        self._v = root if isinstance(root, View) else view(root)
        self._rel = _norm(rel) if rel else ""
        self._s = os.path.join(self._v.root_s, *self._rel.split("/")) if self._rel else self._v.root_s

    @property
    def _p(self):
        return Path(self._s)

    # ---- path-like
    def __fspath__(self):
        return self._s

    def __str__(self):
        return self._s

    def __repr__(self):
        return f"QPath({self._s!r})"

    def __eq__(self, o):
        if isinstance(o, (str, os.PathLike)):
            return os.path.normcase(self._s) == os.path.normcase(os.path.abspath(os.fspath(o)))
        return NotImplemented

    def __hash__(self):
        return hash(os.path.normcase(self._s))

    def __lt__(self, o):
        return self._s < os.fspath(o)

    def __truediv__(self, o):
        if type(o) is str and o and "/" not in o and "\\" not in o and o not in (".", "..", ".git") \
                and not (o[1:2] == ":"):
            q = QPath.__new__(QPath)                 # the common case, fast: one plain name
            q._v, q._rel, q._s = self._v, (f"{self._rel}/{o}" if self._rel else o), os.path.join(self._s, o)
            return q
        o = os.fspath(o)
        if os.path.isabs(o):
            return Path(o)
        rel = _norm(f"{self._rel}/{o}" if self._rel else o)
        if rel.split("/", 1)[0] == ".git" or ".." in rel.split("/"):
            return Path(self._s) / o             # git's own files and anything outside: plain paths
        return QPath(self._v, rel)

    def joinpath(self, *a):
        p = self
        for x in a:
            p = p / x
        return p

    @property
    def rel(self):
        """The path inside the queue folder, with forward slashes ("" for the folder itself)."""
        return self._rel

    @property
    def view(self):
        return self._v

    @property
    def name(self):
        return self._rel.rpartition("/")[2] if self._rel else os.path.basename(self._s)

    @property
    def stem(self):
        n = self.name
        i = n.rfind(".")
        return n[:i] if 0 < i < len(n) - 1 else n

    @property
    def suffix(self):
        n = self.name
        i = n.rfind(".")
        return n[i:] if 0 < i < len(n) - 1 else ""

    @property
    def parent(self):
        return QPath(self._v, self._rel.rpartition("/")[0]) if self._rel else Path(self._s).parent

    def with_name(self, n):
        return self.parent / n

    def with_suffix(self, s):
        return self.parent / (self.stem + s)

    def __getattr__(self, k):                   # anything else: the real path's (as_posix, parts, resolve, ...)
        return getattr(Path(self._s), k)

    # ---- reads
    def _virtual(self):
        return bool(self._rel) and self._v.sparse() and not self._v.in_cone(self._rel)

    def _live_dir(self, rel):
        """True if this folder exists as a real folder or (sparse) has files in git's index."""
        if os.path.isdir(os.path.join(self._v.root_s, *rel.split("/"))):
            return True
        v = self._v
        return v.sparse() and not v.in_cone(rel) and v.is_vdir(rel)

    def _arch_hidden(self):
        """True if this path is in a results folder that has live files (they replace the archived ones)."""
        f = self._v.archive.result_folder(self._rel)
        return f is not None and self._rel.count("/") >= 2 and self._live_dir(f)

    def _archived(self):
        """(kind, part) if this file is read from the archive (not a live file), else None."""
        if not Archive.archivable(self._rel):
            return None
        loc = self._v.archive.locate(self._rel)
        if loc is None or self._arch_hidden():
            return None
        return loc

    def _archived_dir(self):
        if not (self._rel and (Archive.archivable(self._rel + "/") or self._rel == "tasks")):
            return False
        return self._v.archive.is_dir(self._rel) and not self._arch_hidden()

    def exists(self):
        if os.path.exists(self._s):
            return True
        if self._virtual() and (self._v.blob_id(self._rel) is not None or self._v.is_vdir(self._rel)):
            return True
        return self._archived() is not None or self._archived_dir()

    def is_file(self):
        if os.path.isfile(self._s):
            return True
        if os.path.exists(self._s):
            return False
        if self._virtual() and self._v.blob_id(self._rel) is not None:
            return True
        return self._archived() is not None

    def is_dir(self):
        if os.path.isdir(self._s):
            return True
        if os.path.exists(self._s):
            return False
        if self._virtual() and self._v.is_vdir(self._rel):
            return True
        return self._archived_dir()

    def _read_missing(self):
        """The bytes of a file that is not in the folder: from git's index (sparse) or the archive; else None."""
        sha = self._v.blob_id(self._rel) if self._virtual() else None
        if sha is not None:
            return self._v.read_blob(sha)
        loc = self._archived()
        if loc is not None:
            return self._v.archive.record(*loc, self._rel)
        return None

    def read_bytes(self):
        try:
            with open(self._s, "rb") as f:
                return f.read()
        except (FileNotFoundError, NotADirectoryError):
            data = self._read_missing()
            if data is None:
                raise
            return data

    def read_text(self, encoding=None, errors=None):
        try:
            with open(self._s, encoding=encoding, errors=errors) as f:
                return f.read()
        except (FileNotFoundError, NotADirectoryError):
            data = self._read_missing()
            if data is None:
                raise
            return _decode(data, encoding, errors)

    def open(self, mode="r", buffering=-1, encoding=None, errors=None, newline=None):
        if not any(c in mode for c in "wax+") and not self._p.exists() and (self._virtual() or self._archived()):
            data = self.read_bytes()
            if "b" in mode:
                return io.BytesIO(data)
            return io.StringIO(_decode(data, encoding, errors), newline=newline)
        if any(c in mode for c in "wax+") and self._v.sparse():
            self._p.parent.mkdir(parents=True, exist_ok=True)
        return open(self._p, mode, buffering, encoding, errors, newline)

    def _names(self):
        """{name: is_folder} of the entries directly in this folder (checked out or not)."""
        out = {}
        if os.path.isdir(self._s):
            for e in os.scandir(self._s):
                if self._rel or e.name != ".git":
                    out[e.name] = e.is_dir()
        elif not self.is_dir():
            raise FileNotFoundError(f"no such folder: {self._p}")
        if self._v.sparse() and not (self._rel and self._v.in_cone(self._rel) and not self._v.is_vdir(self._rel)):
            for n, d in self._v.vchildren(self._rel).items():
                out.setdefault(n, d)
        if (not self._rel or self._rel == "tasks" or Archive.archivable(self._rel + "/")) and not self._arch_hidden():
            for n, d in self._v.archive.children(self._rel).items():
                out.setdefault(n, d)
        return out

    def iterdir(self):
        for n in self._names():
            yield self / n

    def glob(self, pattern):
        if not self._v.sparse() and self._v.archive.empty():     # plain files: pathlib's own glob
            for p in Path(self._s).glob(pattern):
                yield QPath(self._v, p.relative_to(self._v.root).as_posix())
            return
        parts = [x for x in pattern.replace("\\", "/").split("/") if x]
        yield from self._glob(parts)

    def _glob(self, parts):
        if not parts:
            yield self
            return
        head, rest = parts[0], parts[1:]
        try:
            names = self._names()
        except (FileNotFoundError, NotADirectoryError):
            return
        if head == "**":
            yield from self._glob(rest)            # zero folders
            for n, d in names.items():
                if d:
                    yield from (self / n)._glob(parts)
            return
        rx = re.compile(fnmatch.translate(head))
        for n, d in names.items():
            if rx.match(n) and (d or not rest):
                yield from (self / n)._glob(rest)

    def rglob(self, pattern):
        return self.glob("**/" + pattern)

    # ---- writes (outside the checked-out folders they are real files until queue.py pushes and settles them)
    def mkdir(self, mode=0o777, parents=False, exist_ok=False):
        if self._v.sparse() and self._virtual():
            self._p.mkdir(mode, parents=True, exist_ok=True)
            return
        self._p.mkdir(mode, parents=parents, exist_ok=exist_ok)

    def write_text(self, data, encoding=None, errors=None, newline=None):
        if self._v.sparse():
            self._p.parent.mkdir(parents=True, exist_ok=True)
        # as Path.write_text, through open(): Path.write_text takes newline= only from Python 3.10, and the project
        # supports 3.9 (2026-12-10: `queue.py check` crashed on it)
        with self._p.open("w", encoding=encoding, errors=errors, newline=newline) as fh:
            return fh.write(data)

    def write_bytes(self, data):
        if self._v.sparse():
            self._p.parent.mkdir(parents=True, exist_ok=True)
        return self._p.write_bytes(data)

    def unlink(self, missing_ok=False):
        had = False
        try:
            self._p.unlink()
            had = True
        except FileNotFoundError:
            pass
        if self._virtual() and self._v.blob_id(self._rel) is not None:
            self._v.remove([self._rel])
            had = True
        if not had and self._archived() is not None:
            had = True              # archived: immutable, kept (a live file written here later wins)
        if not had and not missing_ok:
            raise FileNotFoundError(f"no such file: {self._p}")

    def rmtree(self):
        """Delete this folder (or file) and everything below it, checked out or not (shutil.rmtree + the index)."""
        import shutil
        if self._p.is_dir():
            shutil.rmtree(self._p)
        elif self._p.exists():
            self._p.unlink()
        if self._virtual():
            self._v.remove(self._v.vfiles_below(self._rel))


def unlink_many(paths):
    """Delete many files at once: real files are unlinked, files that are not checked out leave the index in one git
    call per queue folder (QPath.unlink would run git once per file)."""
    todo = {}
    for p in paths:
        try:
            os.unlink(os.fspath(p))
        except FileNotFoundError:
            pass
        if isinstance(p, QPath) and p._virtual() and p._v.blob_id(p._rel) is not None:
            todo.setdefault(p._v, []).append(p._rel)
    for v, rels in todo.items():
        v.remove(rels)


def rmtree(p):
    """shutil.rmtree for a QPath (also its files that are not checked out) or a plain path."""
    if isinstance(p, QPath):
        p.rmtree()
    else:
        import shutil
        shutil.rmtree(p)


def view_path(p):
    """QPath for a folder inside a queue folder (a git checkout of queue-state), else Path(p) unchanged."""
    p = Path(os.path.abspath(os.fspath(p)))
    for root in (p, *p.parents):
        if (root / ".git").exists():
            return QPath(root, p.relative_to(root).as_posix())
    return p


def iter_bytes(paths, chunk=5000):
    """(i, bytes or None) for every path (QPaths or plain paths), in the order that reads fastest: real files, then
    files from git's index in pipelined batches, then archived files one archive file at a time (each read once,
    whatever the order of the paths). Memory: one batch or one archive file at a time (and the archive cache)."""
    blobs, arch = {}, {}
    for i, p in enumerate(paths):
        if isinstance(p, QPath) and not os.path.exists(p._s):
            sha = p._v.blob_id(p._rel) if p._virtual() else None
            if sha is not None:
                blobs.setdefault(p._v, []).append((i, sha))
                continue
            loc = p._archived()
            if loc is not None:
                arch.setdefault((p._v, loc), []).append((i, p._rel))
                continue
        try:
            with open(os.fspath(p), "rb") as f:
                yield i, f.read()
        except OSError:
            yield i, None
    for v, items in blobs.items():
        for k in range(0, len(items), chunk):
            part = items[k:k + chunk]
            yield from zip((i for i, _ in part), v.read_many([sha for _, sha in part]))
    for (v, loc), items in sorted(arch.items(), key=lambda kv: (kv[0][1][0], part_key(kv[0][1][1]))):
        recs = v.archive.records(*loc)
        for i, rel in items:
            p = recs.get(rel)
            yield i, None if p is None else decode_payload(p)


def read_bytes_many(paths):
    """[bytes or None] for many paths at once (see iter_bytes)."""
    out = [None] * len(paths)
    for i, b in iter_bytes(paths):
        out[i] = b
    return out


def iter_texts(paths, encoding=None, errors="replace"):
    """(i, text or None) for every path, in the order that reads fastest (see iter_bytes). For scans of many files
    whose order does not matter: memory stays bounded."""
    for i, b in iter_bytes(paths):
        yield i, (None if b is None else _decode(b, encoding, errors))


def read_texts(paths, encoding=None, errors="replace"):
    """[text or None] for many QPaths (or plain paths) at once: files that are not checked out are read from git in
    one pipelined batch, archived ones one archive file at a time."""
    paths = list(paths)
    out = [None] * len(paths)
    for i, t in iter_texts(paths, encoding, errors):
        out[i] = t
    return out
