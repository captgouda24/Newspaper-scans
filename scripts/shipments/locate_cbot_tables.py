"""Locate table pages in the CBOT 'Annual Report of the Trade and Commerce of Chicago' microform run on
archive.org (ids 5222970_N, N = report number; report year = 1857 + N, per claude/terminal-grades).
Writes data/terminal/cbot_table_pages.csv: one row per (volume, table_type) with matching leaves."""
import sys, re, csv
sys.path.insert(0, __import__("os").path.dirname(__file__))
import ia_tools as T
PATS = {
 "daily_cash_future_prices": r"daily\s+(closing\s+)?prices|prices\s+(of\s+\w+\s+)?for\s+cash\s+and\s+future|daily\s+range",
 "weekly_range_prices": r"weekly\s+range\s+of\s+(cash\s+)?prices|weekly\s+cash\s+prices",
 "monthly_range_prices": r"monthly\s+range\s+of\s+prices|bi-?monthly\s+prices",
 "receipts_by_railroad": r"(receipts|received)\s+(and\s+shipments\s+)?(of\s+[\w\s,]+?)?by\s+(routes|railroads|the\s+several\s+railroads|each\s+railroad)",
 "freight_rates": r"freight\s+(charges|rates)|lake\s+(\(steam\)\s+)?and\s+rail\s+freights|all.rail\s+freights|grain\s+freights|rates\s+of\s+freight",
 "livestock_receipts": r"receipts\s+and\s+shipments\s+of\s+(cattle|hogs|live\s+stock)",
}
out = sys.argv[1]; ids = sys.argv[2:]
with open(out, "w", newline="") as f:
    w = csv.writer(f); w.writerow(["archive_id", "report_no", "report_year", "table_type", "n_pages", "leaves", "printed_pages"])
    for ident in ids:
        try: P = T.pages(ident)
        except Exception as e: print(ident, "ERR", e); continue
        N = int(re.split(r"[_-]", ident)[-1]); yr = 1857 + N
        for k, p in PATS.items():
            hits = [(n, pp) for n, pp, t in P if re.search(p, t, re.I)]
            w.writerow([ident, N, yr, k, len(hits), " ".join(str(h[0]) for h in hits), " ".join(str(h[1]) for h in hits if h[1])])
        f.flush(); print(ident, len(P), flush=True)
