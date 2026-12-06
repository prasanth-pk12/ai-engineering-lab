# Runbook: SSH brute-force attempts

## When to use this
Use this runbook when the authentication log shows many failed logins in a short time, when CPU rises with a large number of sshd processes, or when an alert reports a login from an unexpected country. Most internet-facing VMs see constant low-level scanning, so the question is whether the volume is unusual and whether any attempt succeeded.

## Look at the log
On Debian and Ubuntu the log is `/var/log/auth.log`. On Red Hat family systems it is `/var/log/secure`. Count the failures per source address with `grep "Failed password" /var/log/auth.log | awk '{print $(NF-3)}' | sort | uniq -c | sort -nr | head`. One address with thousands of failures is a brute-force attempt. Many addresses with a few failures each is a distributed attempt and is harder to block by address.

## Most important: did anyone get in
Search for "Accepted password" and "Accepted publickey" lines from the same addresses. Run `last -i | head -20` and compare logins against people you expect. A successful login from an address that also had many failures is a compromise until proven otherwise. In that case do not continue with this runbook. Isolate the VM from the network, preserve the logs, and escalate to the security operations team immediately.

## Block and reduce exposure
If no attempt succeeded, block the offending addresses. Install and enable `fail2ban`, which bans an address after repeated failures, and confirm it is running with `fail2ban-client status sshd`. Then reduce the attack surface. Set `PasswordAuthentication no` in `/etc/ssh/sshd_config` so only keys are accepted, disable direct root login, and restrict port 22 in the firewall to your management network or VPN. Reload sshd with `systemctl reload sshd` and keep your current session open while you test a second one.

## Record it
Add the source addresses, the time window and the actions taken to the incident ticket. Even a blocked attempt is useful evidence if the same addresses appear against other VMs.
