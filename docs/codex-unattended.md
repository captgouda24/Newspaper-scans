# Unattended Codex market readers

Use the Codex CLI signed in with ChatGPT on a persistent host. From a checkout current with main, verify unattended access once per installation:

    python3 scripts/doctor.py --headless --who "Jane Doe (GPT-6.1 Sol, medium)"

Choose a dated deadline including the volunteer's UTC offset. For example, the following Linux user service runs independently of the terminal, owns the child processes, and retries failures after five minutes. Substitute the actual date, volunteer and checkout. For operation across logout the user's systemd manager must remain active.

    systemd-run --user --unit=newspaper-jane --working-directory="$PWD" \
      --property=Restart=on-failure --property=RestartSec=5min \
      --setenv="PATH=$PATH" \
      /usr/bin/python3 scripts/lanes.py --engine codex \
      --who "Jane Doe (GPT-6.1 Sol, medium)" --lanes 2 \
      --week-stop-at 60 --until 2026-12-08T08:00:00-05:00

Inspect work/lanes/status-*.json for live reader count, the completion delta for this invocation and its stop reason. Stop the service with systemctl --user stop newspaper-jane. The weekly limit reserves half a percentage point and admission tapers to one reader near the threshold. Meter lag and concurrent use of the account can still cause overshoot.

For scheduled cloud invocations keep the same absolute deadline, volunteer name and persistent workspace mounted at the same path. Configure the scheduler for one concurrent invocation. LANES_STATE_DIR may point to a shared lock-capable volume for the supervisor identity, lock and status. Preserve work/market-feed and work/queue-tasks for pending work. A restarted feeder reconciles its handoffs with queue-state and releases interrupted preparations. The scheduler must stop relaunching on terminal success. An isolated ephemeral checkout needs external durable storage and a scheduler to provide these guarantees.

Start with two readers. For a volunteer-approved throughput benchmark compare two and four lanes on comparable issues, recording validated nonempty reads, script-completed empties, elapsed time and weekly usage before and after each run. Check prices and row coverage against blind rereads before increasing concurrency.
