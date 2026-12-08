These are the analysis scripts for `notes/sampling_check.md`. Run them in order from an empty work directory. They
read `~/.newspaper-queue` and write JSON there:

1. `build.py`: writes `issues.json`, one row per finished `market_local` result.
2. `papers.py`: writes `papers.json`, one row per paper, with traits.
3. `a1.py` to `a7.py`: the Part 1 tables.
4. `plot.py`: the figure.
5. `sample.py`: draws the Part 2 sample (seed 20261208).
6. `scripts/markets/sampling_fullread.py`: re-reads every page of the sampled issues.
7. `p2.py`: collects the results.
8. `zoom.py`: fetches the zooms for the hand check.

`cats.py` holds the hand classification of the never-papers.
