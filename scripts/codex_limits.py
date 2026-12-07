"""Read subscription limits without starting a model turn."""
import datetime as dt
import json
import subprocess
import threading


def account_limits():
    requests = [
        {"id": 1, "method": "initialize", "params": {"clientInfo": {"name": "newspaper", "version": "1"}}},
        {"method": "initialized"},
        {"id": 2, "method": "account/rateLimits/read"},
    ]
    try:
        proc = subprocess.Popen(["codex", "app-server"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL, text=True, encoding="utf-8")
    except OSError:
        return {}
    timer = threading.Timer(8, proc.kill)
    timer.start()
    try:
        for request in requests:
            proc.stdin.write(json.dumps(request) + "\n")
            proc.stdin.flush()
            if "id" not in request:
                continue
            for line in proc.stdout:
                response = json.loads(line)
                if response.get("id") == request["id"]:
                    if "error" in response:
                        return {}
                    break
            else:
                return {}
        limits = response["result"]["rateLimits"]
        out = {"observed_at": dt.datetime.now(dt.timezone.utc).isoformat()}
        for window in (limits.get("primary"), limits.get("secondary")):
            if not window:
                continue
            key = {300: "five_hour", 10080: "seven_day"}.get(window.get("windowDurationMins"))
            if key:
                out[key] = {"used_pct": window["usedPercent"], "resets_at": dt.datetime.fromtimestamp(
                    window["resetsAt"], dt.timezone.utc).isoformat() if window.get("resetsAt") else None}
        return out
    except (OSError, KeyError, TypeError, ValueError, OverflowError):
        return {}
    finally:
        timer.cancel()
        proc.kill()
        proc.wait()
        proc.stdout.close()
        proc.stdin.close()
