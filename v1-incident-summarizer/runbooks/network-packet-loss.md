# Runbook: Network packet loss and dropped connections

## When to use this
Use this runbook when users report timeouts, when health checks between VMs fail intermittently, or when monitoring shows retransmissions climbing. Packet loss is hard to see because everything still works some of the time, so start by measuring it rather than guessing.

## Measure the loss
Run `mtr -rwc 100 <destination>` from the affected VM. It sends 100 probes and reports the loss at every hop. Loss that begins at one hop and continues to the end is real. Loss that appears at a middle hop but disappears further along is usually a router limiting its replies and can be ignored. Run the same test in the other direction, because the return path can differ.

## Check the local interface
Run `ip -s link show` and look at errors, drops and overruns on the VM's interface. Run `ethtool -S <interface>` for detailed counters. Steadily rising drops on the VM suggest the VM cannot keep up, for example because of a CPU shortage or an undersized virtual NIC. Clean local counters with loss further out point to the network.

## Check the connection tracking table
New connections can be refused even when bandwidth is fine. If the kernel log says "nf_conntrack: table full, dropping packet", the connection tracking table has run out of entries. Confirm with `sysctl net.netfilter.nf_conntrack_count` and compare it against `net.netfilter.nf_conntrack_max`. A VM handling many short connections, such as a proxy or NAT gateway, hits this limit first. Raise the maximum, and look for a client that opens connections without closing them.

## Rule out the common local causes
Check that the firewall has not changed, that the MTU matches along the path because a mismatch drops large packets while small pings succeed, and that DNS resolves quickly. Slow DNS looks exactly like packet loss to an application.

## Escalate
If the loss is on the path beyond the VM, send the mtr output from both directions to the network team, with the time window and the source and destination addresses. Do not restart the VM to fix a network path problem.
