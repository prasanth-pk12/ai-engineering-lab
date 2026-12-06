# Runbook: Service in a crash loop

## When to use this
Use this runbook when a service keeps restarting, flaps between active and failed, or has stopped and will not start again. A crash loop is different from a single crash. The service starts, fails within seconds, and the service manager starts it again, repeating until it gives up.

## Read the current state
Run `systemctl status <service>` and read three things: whether the state is active, activating or failed, how long it has been running since the last start, and the exit code of the last failure. Exit code 1 usually means the application reported an error. Exit code 137 means the process was killed, often by the out-of-memory killer. Exit code 203 means the executable could not be run at all, usually a bad path or a missing permission.

## Read the logs for the last start
Run `journalctl -u <service> -b --no-pager | tail -100`. The first error after "Started" is more important than the last one, because later messages are often a consequence. Common causes are a configuration file that changed, a dependency such as the database that is not reachable, a port that another process already holds, and a missing environment variable after a deployment.

## Check what changed
Ask what happened just before the first failure. Look at recent deployments, configuration changes, certificate expiry and disk space. Crash loops that begin right after a deployment are almost always fixed by rolling back, so rollback is the fastest mitigation when it is available.

## Why the service stopped trying
Systemd will not restart a service forever. If it fails more times than `StartLimitBurst` allows inside the `StartLimitIntervalSec` window, it stops retrying and the unit shows a failed state with "start request repeated too quickly". Raising those limits only hides the problem. Fix the cause, then run `systemctl reset-failed <service>` and start it once.

## Verify
After the fix, watch the restart counter with `systemctl show <service> -p NRestarts` and confirm it stops increasing for at least 15 minutes. Do not close the incident on the first successful start.
