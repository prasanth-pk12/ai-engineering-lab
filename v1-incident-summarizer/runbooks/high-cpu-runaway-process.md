# Runbook: High CPU from a runaway process

## When to use this
Use this runbook when CPU stays above 90% for more than 10 minutes on a VM that normally sits below 40%. A short spike during a deployment or a batch job is expected and is not an incident. A sustained climb with no matching increase in request volume usually means one process is stuck in a loop.

## Confirm the symptom
Open the metrics graph and check that user CPU, not iowait or steal, is the high component. High iowait points to storage trouble and belongs to a different runbook. High steal time means the hypervisor host is oversubscribed, so escalate to the platform team instead of touching the VM.

## Find the culprit
Run `top` sorted by CPU and note the PID at the top. If the process has many threads and you need to know which thread is burning CPU, run `top -H -p <PID>`. Record the thread ID, convert it to hexadecimal, and match it against a thread dump if the process is a Java or .NET service. Check how long the process has been running with `ps -o etime= -p <PID>`. A process that started minutes before the CPU climbed is the likely cause.

## Look at the logs
Search the application log for the same time window. A runaway process often logs the same message thousands of times, or logs nothing at all because it is stuck in a tight loop. Repeated retry messages, regex timeouts and queue consumers that cannot acknowledge messages are common patterns.

## Mitigate
If the process is a scheduled job or a worker that can safely restart, lower its priority first with `renice +10 -p <PID>` so the VM stays reachable. Then stop it gracefully with `kill -TERM <PID>` and wait 30 seconds. Only use `kill -KILL` if the process ignores the first signal, because a forced kill can leave lock files and half-written data behind.

## Do not restart the whole VM yet
A reboot hides the evidence. Capture a thread dump or a `perf top` sample first so the application team can find the root cause.

## Escalate
Escalate to the application team if the culprit is a `java` process spending its time in garbage collection, because that means a memory problem is disguised as a CPU problem. Escalate to the security team if the process is unknown, runs from `/tmp` or `/dev/shm`, or connects to addresses outside your network, since this pattern matches cryptomining.
