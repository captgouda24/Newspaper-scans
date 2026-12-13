"""Upload one packed UNL pilot title to HF (nebraska/unl/page_images/, nebraska/unl/text/) and copy the small files
(regions, manifest) to data/nebraska/unl/ in git; commit and push the branch. Deletes the local images afterwards."""
import shutil, subprocess, sys
from pathlib import Path
from huggingface_hub import HfApi
ROOT = Path(__file__).resolve().parents[2]
W = ROOT / "work" / "nebraska" / "unl"
l = sys.argv[1]
P = W / "_packed"
ops = [(P / f"{l}.tar", f"nebraska/unl/page_images/{l}.tar"),
       (P / f"{l}.manifest.jsonl.gz", f"nebraska/unl/page_images/{l}.manifest.jsonl.gz"),
       (P / f"{l}.text.jsonl.gz", f"nebraska/unl/text/{l}.text.jsonl.gz"),
       (P / f"{l}.regions.jsonl.gz", f"nebraska/unl/regions/{l}.regions.jsonl.gz")]
from huggingface_hub import CommitOperationAdd
HfApi().create_commit(repo_id="captgouda24/newspaper-ads-data", repo_type="dataset",
                      operations=[CommitOperationAdd(path_in_repo=d, path_or_fileobj=str(s)) for s, d in ops],
                      commit_message=f"nebraska/unl pilot: {l} (UNL Nebraska Newspapers, public domain)")
dst = ROOT / "data" / "nebraska" / "unl"; dst.mkdir(parents=True, exist_ok=True)
for s in (P / f"{l}.regions.jsonl.gz", P / f"{l}.manifest.jsonl.gz"):
    shutil.copy(s, dst / s.name)
g = lambda *a: subprocess.run(["git", "-C", str(ROOT), *a], check=False)
g("add", str(dst))
g("commit", "-qm", f"UNL pilot: {l} regions + image manifest (images on HF nebraska/unl/)\n\n"
  "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>\n"
  "Claude-Session: https://claude.ai/code/session_014M8YDkpGyrzd9XGMUy1dak")
for k in range(4):
    g("pull", "-q", "--rebase", "--autostash", "origin", "claude/nebraska-sources")
    if g("push", "-q", "origin", "HEAD:claude/nebraska-sources").returncode == 0:
        break
shutil.rmtree(W / l / "images")
(P / f"{l}.tar").unlink()
print("uploaded", l)
