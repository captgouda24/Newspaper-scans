// Settings from the environment, read on each call (as nd/server/ndserver/config.py) so tests can change them.
import { resolve } from "node:path";

export const dataDir = () => resolve(process.env.ND_DATA || "./data");
export const adminToken = (): string | null => process.env.ND_ADMIN_TOKEN || null;

// int("3600") in Python: a bad value is an error, not a default.
function envInt(name: string, dflt: string): number {
  const v = (process.env[name] ?? dflt).trim();
  if (!/^[+-]?\d+(_\d+)*$/.test(v)) throw new Error(`invalid literal for int() with base 10: '${v}' (${name})`);
  return Number(v.replace(/_/g, ""));
}
function envFloat(name: string, dflt: string): number {
  const v = (process.env[name] ?? dflt).trim();
  const n = Number(v.replace(/_/g, ""));
  if (v === "" || Number.isNaN(n) && !/^[+-]?nan$/i.test(v)) throw new Error(`could not convert string to float: '${v}' (${name})`);
  return n;
}

export const leaseSeconds = () => envInt("ND_LEASE_SECONDS", "3600");
export const verifyRate = () => envFloat("ND_VERIFY_RATE", "0.05");
export const stretchTasks = () => envInt("ND_STRETCH_TASKS", "5");
export const workerVersionMin = () => process.env.ND_WORKER_VERSION_MIN ?? "0.1.0";

export const PIECES = 2;
export const PER_TASK = 2;
export const MAX_FAILURES = 3;
export const WAIT_SECONDS = 300;
export const MAX_ARCHIVE_BYTES = 50 * 1024 * 1024;
export const MAX_UNPACKED_BYTES = 300 * 1024 * 1024;
export const MAX_FILES = 400;

// The project's rows.csv header (scripts/dun/build_rows.py). A submitted rows.csv must start with these columns.
export const ROWS_HEADER = ("edition_date,loc_id,image,side,column,segment,line,state,town,county,town_population_if_given," +
  "banking_note,margin_trade_symbol,firm_name,line_of_trade,capital_rating_code,credit_rating_code," +
  "divided_liability_d,worth_low_usd,worth_high_usd,credit_grade,notes,check_flag,key_id").split(",");
