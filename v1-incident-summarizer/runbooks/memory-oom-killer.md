# Runbook: Memory exhaustion and the OOM killer

## When to use this
Use this runbook when memory use stays above 95%, swap is full, or a service disappears without a normal shutdown message. When Linux runs out of memory, the kernel's out-of-memory killer picks a process and ends it with signal 9. The service manager then reports that the main process was killed, with no application-level error.

## Confirm the kernel killed it
The application usually logs nothing, because it never got the chance. Look in the kernel log instead. Run `dmesg -T | grep -i "out of memory"` or `journalctl -k | grep -i oom`. A line such as "Out of memory: Killed process 4121 (java)" gives you the victim, its PID, and how much memory it held. Note the time, because it tells you how long memory had been full.

## Work out who used the memory
The victim is not always the culprit. The killer chooses the process with the highest score, which may be a large but healthy database while a small leaking worker keeps growing. Run `ps aux --sort=-%mem | head` and compare the top entries with the kernel log. Check whether memory grew steadily over hours, which suggests a leak, or jumped suddenly, which suggests one large request or job.

## Check swap and limits
If swap was full before the kill, the VM was under pressure for a long time. Check `free -m` and `vmstat 1 5`. Containers may have a lower memory limit than the VM itself, so read the cgroup limit as well. A container killed at its own limit leaves "oom-kill" in the kernel log with a cgroup path.

## Mitigate
Restart the killed service so it comes back with a clean heap, and confirm that it stays up for at least 15 minutes. If the service keeps being killed, reduce its load or move traffic away before restarting. To protect a critical process such as the database, lower its likelihood of being chosen by setting `oom_score_adj` to a negative value, for example -500.

## Longer term
Review `vm.overcommit_memory`. The default setting lets the system promise more memory than exists, which is what makes the killer necessary. Raise a ticket to size the VM correctly or fix the leak. Do not simply add swap, because swap trades a fast failure for a slow and confusing one.
