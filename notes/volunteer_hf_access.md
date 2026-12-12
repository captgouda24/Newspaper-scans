# Note for volunteers: Hugging Face access for the Nebraska portal issues (2026-12-12)

Text the owner can send as is:

> **Nebraska portal issues need two Hugging Face hosts**
>
> The queue now also has Nebraska newspaper issues from sites outside Chronicling America (task ids starting
> `ML_adv` or `ML_unl`). Their page images are stored only on Hugging Face, so a machine has to reach two hosts to
> read them:
>
> - `huggingface.co`
> - `us.aws.cdn.hf.co`
>
> In a Claude Code cloud session: claude.ai/code → the environment menu → edit → Network access → add both to the
> allowed hosts (keep the others: `www.loc.gov`, `tile.loc.gov`, `chroniclingamerica.loc.gov`, `github.com`). The
> Python package `huggingface_hub` must be installed too (`pip install huggingface_hub`; cloud sessions usually
> have it). No token or login is needed: the dataset is public.
>
> Nothing else changes. A machine without that access is simply not given portal issues any more; it reads
> Chronicling America issues as before. Until now such machines claimed portal issues and gave every one back at
> once ("prelocate failed"), which only slowed the queue down. Running machines get this update by themselves (the
> feeder restarts on new code). The feeder checks Hugging Face when it starts and again every hour, and its log says
> `PORTAL ISSUES NOT CLAIMED` with the reason while it cannot reach them. After you add the hosts, the next hourly
> check picks it up (or restart the run to pick it up at once).

## Why (for the record)

On 2026-12-12 five of the six machines that claimed portal issues released each one at once with "prelocate
failed" (feeder.py `portal_unready`). A portal issue needs its regions and its page images from Hugging Face; Chronicling
America issues have their regions in the repository and fall back to loc.gov for images, so those machines read CA
issues normally. Reproduced here by blocking hosts through a local proxy:

| What the machine lacks | Before | After this change |
|---|---|---|
| `huggingface.co` (all of Hugging Face) | every portal issue released | no portal issue claimed |
| `us.aws.cdn.hf.co` | every portal issue released (regions and images unreadable) | no portal issue claimed |
| `cas-server.xethub.hf.co` only (the setup list never had it) | regions download hung (Xet protocol, `hf_xet` installed), batch marked missing for 30 min: every portal issue of it released | works: regions are in the repo and downloads no longer use Xet |
| Python package `huggingface_hub` | every portal issue released | no portal issue claimed |

The likeliest cause on most machines was the third row: environments set up from COLLABORATE.md allow `huggingface.co`
and `us.aws.cdn.hf.co`, but recent `huggingface_hub` versions download Xet-stored files (the portal regions) through
`cas-server.xethub.hf.co`, and keep retrying when it is blocked. The images themselves are read with plain HTTP range
requests, which need only the two listed hosts. Fixes: the portal regions are now in the repository
(`data/markets/bulk_regions/portal/`), the feeder downloads with `HF_HUB_DISABLE_XET=1`, and the feeder probes one
real portal page image and claims with `queue.py claim --no-portal` until that works (`scripts/tests/test_portal_capability.py`).
