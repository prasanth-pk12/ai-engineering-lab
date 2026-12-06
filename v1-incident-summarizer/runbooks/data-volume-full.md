# Runbook: Data volume full

## When to use this
Use this runbook when a VM reports a volume full condition: used space at 95% or above, or applications failing with error code ENOSPC, which the logs show as "No space left on device". A full volume causes confusing secondary failures. Databases stop accepting writes, logging stops, package installs fail, and sometimes SSH logins fail because the shell cannot write its history file.

## Confirm which volume
Run `df -h` and find the mount point at 100%. Do not assume it is the root volume. A separate data volume often fills first. Note the mount point, because every later command should be limited to it.

## Find what is using the space
Run `du -xh --max-depth=1 /var | sort -h | tail` and repeat inside the largest directory. The `-x` flag keeps du on one filesystem so it does not wander into other mounts. The usual suspects are application logs that have grown without rotation, a core dump directory, old database write-ahead logs, and temporary files from a failed job. Remember that a deleted file still holds its space while a process keeps it open. Check with `lsof +L1` and restart the holding process if the space does not return.

## Free space safely
Start with the least risky action. Compress or remove rotated logs older than a week. For the systemd journal, run `journalctl --vacuum-size=200M`. Never delete database data files or write-ahead logs by hand, because that can corrupt the database. If the offender is a log that is still being written, truncate it with `: > file` instead of removing it, so the process keeps a valid file handle.

## Free space but still cannot create files
If `df -h` shows free space but writes still fail, you have run out of inodes. Run `df -i` and look for a mount at 100% inode use. This happens when millions of tiny files, such as session files or mail queue entries, fill the table. Find the directory with `find /var -xdev -type f | cut -d/ -f1-4 | sort | uniq -c | sort -n | tail`, then delete the files in that directory.

## After recovery
Confirm that logging and the main service have resumed, and add a log rotation rule or a growth alert at 80% so this does not return.
