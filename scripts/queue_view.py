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
"""
import atexit, bisect, fnmatch, io, os, re, subprocess, threading
from pathlib import Path

_VIEWS = {}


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

    def exists(self):
        if os.path.exists(self._s):
            return True
        return self._virtual() and (self._v.blob_id(self._rel) is not None or self._v.is_vdir(self._rel))

    def is_file(self):
        if os.path.isfile(self._s):
            return True
        return not os.path.exists(self._s) and self._virtual() and self._v.blob_id(self._rel) is not None

    def is_dir(self):
        if os.path.isdir(self._s):
            return True
        return not os.path.exists(self._s) and self._virtual() and self._v.is_vdir(self._rel)

    def read_bytes(self):
        try:
            with open(self._s, "rb") as f:
                return f.read()
        except (FileNotFoundError, NotADirectoryError):
            sha = self._v.blob_id(self._rel) if self._virtual() else None
            if sha is None:
                raise
            return self._v.read_blob(sha)

    def read_text(self, encoding=None, errors=None):
        try:
            with open(self._s, encoding=encoding, errors=errors) as f:
                return f.read()
        except (FileNotFoundError, NotADirectoryError):
            sha = self._v.blob_id(self._rel) if self._virtual() else None
            if sha is None:
                raise
            return _decode(self._v.read_blob(sha), encoding, errors)

    def open(self, mode="r", buffering=-1, encoding=None, errors=None, newline=None):
        if not any(c in mode for c in "wax+") and not self._p.exists() and self._virtual():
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
        return out

    def iterdir(self):
        for n in self._names():
            yield self / n

    def glob(self, pattern):
        if not self._v.sparse():                # plain files: pathlib's own glob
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
        return self._p.write_text(data, encoding=encoding, errors=errors, newline=newline)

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


def read_texts(paths, encoding=None, errors="replace"):
    """[text or None] for many QPaths (or plain paths) at once: files that are not checked out are read from git in
    one pipelined batch."""
    out, todo = [None] * len(paths), {}
    for i, p in enumerate(paths):
        if isinstance(p, QPath) and not os.path.exists(p._s) and p._virtual():
            sha = p._v.blob_id(p._rel)
            if sha is not None:
                todo.setdefault(p._v, []).append((i, sha))
                continue
        try:
            with open(os.fspath(p), encoding=encoding, errors=errors) as f:
                out[i] = f.read()
        except OSError:
            pass
    for v, items in todo.items():
        for (i, _), data in zip(items, v.read_many([sha for _, sha in items])):
            if data is not None:
                out[i] = _decode(data, encoding, errors)
    return out
