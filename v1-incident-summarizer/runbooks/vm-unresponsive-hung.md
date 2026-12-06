# Runbook: Unresponsive or hung VM

## When to use this
Use this runbook when a VM does not answer ping or SSH, when its metrics stop arriving, or when it answers but every command takes minutes. Work out which of these you have before acting, because the right response is different for each.

## Check from outside first
Look at the VM's state in the cloud console. Compare the last time metrics arrived with now. If the metrics agent stopped but the VM still answers on the network, the agent is the problem, not the VM. If the VM does not answer anything, check the hypervisor host: ask the platform team whether other VMs on the same host are affected, because a failing host looks exactly like a hung VM.

## Capture the console before you restart
Before any restart, capture the hypervisor console output and a screenshot of the console if one is available. A hung VM often prints the reason on its console, such as "soft lockup" or "blocked for more than 120 seconds". A restart wipes that evidence. This is the single most important step in this runbook, and it takes under a minute.

## Read the signs
A kernel message about a soft lockup points to a CPU stuck in kernel code, often caused by a driver or a very busy storage device. Messages about tasks blocked for more than 120 seconds point to storage that is not responding. High steal time in the last metrics before the VM went quiet points to an oversubscribed host. Memory exhaustion with a full swap can also make a VM seem hung because every action waits on swap.

## Restart in the right order
Try a soft reboot through the console first. If it does not respond within five minutes, request a hard reset. A hard reset can leave the filesystem needing a check, so expect a longer boot and watch the console. Confirm afterwards that services started, the metrics agent reconnected, and the data volumes mounted.

## After recovery
Attach the captured console output to the ticket. If the same VM hangs twice in a week, move it to a different host and ask for a hardware review.
