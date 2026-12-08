"""A deterministic fake fleet. Nothing here is real: every number is generated from the VM's scenario.

Faulty VMs had an incident that started INCIDENT_START minutes ago and finished ramping RAMP minutes
later. Data is a pure function of (vm, metric, minutes-ago), so the same question gets the same answer.
"""
import random
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

INCIDENT_START = 25  # minutes ago
RAMP = 10            # minutes the metric takes to reach its incident level
STOPPED_AGO = 40     # the stopped VM went down this many minutes ago


@dataclass
class VM:
    id: str
    name: str
    scenario: str   # healthy | cpu_runaway | disk_full | oom | stopped
    state: str      # running | stopped
    region: str
    size: str       # small | medium | large
    ip: str


FLEET: dict[str, VM] = {
    v.id: v
    for v in [
        VM("vm-web-01", "web frontend", "healthy", "running", "eu-west-1", "medium", "10.0.1.11"),
        VM("vm-app-02", "report service", "cpu_runaway", "running", "eu-west-1", "medium", "10.0.1.12"),
        VM("vm-db-01", "orders database", "disk_full", "running", "eu-west-1", "large", "10.0.2.21"),
        VM("vm-batch-03", "nightly ETL", "oom", "running", "eu-west-1", "large", "10.0.3.31"),
        VM("vm-gw-04", "edge gateway", "stopped", "stopped", "eu-west-1", "small", "10.0.0.41"),
    ]
}

SIZES = {"small": (2, 4096), "medium": (4, 16384), "large": (8, 32768)}  # vCPUs, MB of RAM

# (low, high) percent at normal times, and at full incident level.
BASE = {
    "healthy":     {"cpu": (8, 18),  "memory": (40, 46), "swap": (0, 2)},
    "cpu_runaway": {"cpu": (15, 25), "memory": (50, 56), "swap": (0, 2)},
    "disk_full":   {"cpu": (10, 20), "memory": (55, 62), "swap": (0, 3)},
    "oom":         {"cpu": (25, 40), "memory": (55, 62), "swap": (0, 3)},
    "stopped":     {"cpu": (5, 10),  "memory": (30, 35), "swap": (0, 1)},
}
INCIDENT = {
    "cpu_runaway": {"cpu": (96, 99.5), "memory": (55, 60)},
    "oom":         {"cpu": (60, 85), "memory": (96, 99.5), "swap": (90, 100)},
}

DISKS = {
    "healthy":     [("/", 100, 34), ("/data", 500, 21)],
    "cpu_runaway": [("/", 100, 41), ("/data", 200, 30)],
    "disk_full":   [("/", 100, 47), ("/var/lib/postgresql", 500, 100)],
    "oom":         [("/", 100, 52), ("/scratch", 1000, 64)],
    "stopped":     [("/", 50, 28)],
}

PROCESSES = {
    "healthy": [("nginx", 1021, 4.0, 2.1), ("node", 1544, 3.2, 6.5), ("node-exporter", 801, 0.4, 0.3)],
    "cpu_runaway": [
        ("report-worker", 4821, 96.4, 3.1), ("nginx", 1102, 1.2, 1.0), ("node-exporter", 790, 0.3, 0.2),
    ],
    "disk_full": [("postgres", 1203, 8.5, 28.0), ("postgres: walwriter", 1210, 3.0, 1.0)],
    "oom": [("java", 3310, 71.0, 91.4), ("systemd-journald", 412, 0.8, 0.5)],
    "stopped": [],
}


def get_vm(vm_id: str) -> VM:
    return FLEET[vm_id]  # KeyError means "no such VM"; the API turns it into a 404


def now() -> datetime:
    return datetime.now(timezone.utc).replace(second=0, microsecond=0)


def _value(vm: VM, kind: str, ago: int) -> float:
    rng = random.Random(f"{vm.id}:{kind}:{ago}")
    lo, hi = BASE[vm.scenario][kind]
    inc = INCIDENT.get(vm.scenario, {}).get(kind)
    if inc and ago <= INCIDENT_START:
        progress = min(1.0, (INCIDENT_START - ago) / RAMP)
        lo, hi = lo + (inc[0] - lo) * progress, hi + (inc[1] - hi) * progress
    return round(rng.uniform(lo, hi), 1)


def series(vm: VM, kind: str, minutes: int) -> list[dict]:
    t = now()
    return [
        {"ts": (t - timedelta(minutes=ago)).strftime("%Y-%m-%dT%H:%MZ"), "percent": _value(vm, kind, ago)}
        for ago in range(minutes - 1, -1, -1)  # oldest first
    ]


def cpu_report(vm: VM, minutes: int) -> dict:
    points = series(vm, "cpu", minutes)
    latest = points[-1]["percent"]
    cores, _ = SIZES[vm.size]
    busy = vm.scenario in ("cpu_runaway", "oom") and latest > 55
    return {
        "vm_id": vm.id,
        "window_minutes": minutes,
        "latest_percent": latest,
        "average_percent": round(sum(p["percent"] for p in points) / len(points), 1),
        "cpu_breakdown_percent": {
            "user": round(latest * (0.92 if vm.scenario == "cpu_runaway" else 0.7), 1),
            "system": round(latest * 0.06, 1),
            "iowait": round(latest * (0.2 if vm.scenario == "oom" else 0.02), 1),
            "steal": 0.0,
        },
        "load_average_1m": round(cores * latest / 100 * (1.1 if busy else 1.0), 2),
        "vcpus": cores,
        "top_processes_by_cpu": [
            {"name": n, "pid": pid, "cpu_percent": c, "memory_percent": m}
            for n, pid, c, m in sorted(PROCESSES[vm.scenario], key=lambda p: -p[2])
        ],
        "series": points,
    }


def memory_report(vm: VM, minutes: int) -> dict:
    points = series(vm, "memory", minutes)
    swap = _value(vm, "swap", 0)
    _, total_mb = SIZES[vm.size]
    latest = points[-1]["percent"]
    return {
        "vm_id": vm.id,
        "window_minutes": minutes,
        "total_mb": total_mb,
        "latest_used_percent": latest,
        "latest_used_mb": round(total_mb * latest / 100),
        "swap_used_percent": swap,
        "top_processes_by_memory": [
            {"name": n, "pid": pid, "memory_percent": m, "cpu_percent": c}
            for n, pid, c, m in sorted(PROCESSES[vm.scenario], key=lambda p: -p[3])
        ],
        "series": points,
    }


def status_report(vm: VM) -> dict:
    t = now()
    running = vm.state == "running"
    cpu = _value(vm, "cpu", 0) if running else None
    mem = _value(vm, "memory", 0) if running else None
    disks = [{"mount": m, "size_gb": s, "used_percent": u} for m, s, u in DISKS[vm.scenario]]
    alerts = []
    if not running:
        alerts.append(f"VM stopped {STOPPED_AGO} minutes ago")
    if cpu is not None and cpu > 90:
        alerts.append(f"CPU {cpu}% for more than 10 minutes")
    if mem is not None and mem > 90:
        alerts.append(f"memory {mem}% used")
    alerts += [f"disk {d['mount']} at {d['used_percent']}%" for d in disks if d["used_percent"] >= 95]
    return {
        "id": vm.id, "name": vm.name, "state": vm.state, "region": vm.region, "size": vm.size,
        "ip": vm.ip, "vcpus": SIZES[vm.size][0], "memory_mb": SIZES[vm.size][1],
        "stopped_since": (t - timedelta(minutes=STOPPED_AGO)).isoformat() if not running else None,
        "cpu_percent_now": cpu, "memory_percent_now": mem,
        "disks": disks, "active_alerts": alerts,
    }


# --- logs -----------------------------------------------------------------------------------------

NORMAL = {
    "healthy": [
        ("INFO", "nginx[1021]", "GET /api/orders 200 12ms"),
        ("INFO", "nginx[1021]", "GET /health 200 1ms"),
        ("INFO", "nginx[1021]", "GET /static/app.js 304 2ms"),
        ("INFO", "node[1544]", "cache refreshed in 41ms"),
    ],
    "cpu_runaway": [
        ("INFO", "nginx[1102]", "POST /api/reports/export 202 9ms"),
        ("INFO", "report-worker[4821]", "job 9921 finished in 640ms"),
        ("INFO", "report-worker[4821]", "queue depth 3"),
    ],
    "disk_full": [
        ("INFO", "postgres[1203]", "checkpoint complete: wrote 412 buffers"),
        ("INFO", "postgres[1203]", "connection authorized: user=orders_app"),
        ("INFO", "postgres[1210]", "autovacuum: processed table public.orders"),
    ],
    "oom": [
        ("INFO", "batch-etl[3310]", "stage 3 of 7 complete, 1.2M rows"),
        ("INFO", "batch-etl[3310]", "heap usage 61% (4.9G/8G)"),
        ("INFO", "cron[612]", "(etl) CMD (/opt/etl/run.sh)"),
    ],
    "stopped": [
        ("INFO", "nginx[801]", "GET /health 200 1ms"),
        ("INFO", "nginx[801]", "upstream backend healthy"),
    ],
}
INCIDENT_LOGS = {
    "cpu_runaway": [
        ("WARN", "report-worker[4821]", "slow regex on record 18827, took 5210ms"),
        ("WARN", "report-worker[4821]", "slow regex on record 18911, took 6040ms"),
        ("ERROR", "nginx[1102]", "upstream timed out (110) while reading response, path=/api/reports/export"),
        ("WARN", "report-worker[4821]", "worker pool saturated: 8/8 busy"),
    ],
    "disk_full": [
        ("ERROR", "postgres[1203]", 'PANIC: could not write to file "pg_wal/xlogtemp.4412": No space left on device'),
        ("ERROR", "postgres[1203]", "could not extend file: No space left on device"),
        ("WARN", "df-monitor[640]", "/var/lib/postgresql at 100% (0 bytes free)"),
        ("ERROR", "logrotate[2210]", "error writing /var/log/postgresql/postgresql.log: No space left on device"),
    ],
    "oom": [
        ("WARN", "batch-etl[3310]", "heap usage 96% (7.7G/8G)"),
        ("ERROR", "batch-etl[3310]", "java.lang.OutOfMemoryError: GC overhead limit exceeded"),
        ("ERROR", "kernel", "Out of memory: Killed process 3310 (java) total-vm:9437184kB, anon-rss:7340032kB"),
        ("WARN", "systemd[1]", "batch-etl.service: A process of this unit has been killed by the OOM killer."),
    ],
}
LAST_LOGS_BEFORE_STOP = [
    ("INFO", "systemd[1]", "Stopping nginx - high performance web server..."),
    ("INFO", "systemd[1]", "Stopped nginx - high performance web server."),
    ("INFO", "systemd[1]", "Reached target Shutdown."),
]


def _log_line(ts: datetime, level: str, source: str, message: str) -> str:
    return f"{ts.strftime('%Y-%m-%dT%H:%M:%SZ')} {level} {source} {message}"


def _pool(vm: VM, since_minutes: int) -> list[tuple[str, str]]:
    """Every log line for the last `since_minutes`, oldest first, as (level, line)."""
    t = now()
    out = []
    for ago in range(since_minutes - 1, -1, -1):
        if vm.scenario == "stopped" and ago < STOPPED_AGO:
            continue  # nothing is logged after the VM went down
        rng = random.Random(f"{vm.id}:log:{ago}")
        in_incident = vm.scenario in INCIDENT_LOGS and ago <= INCIDENT_START
        for _ in range(rng.randint(1, 3)):
            table = INCIDENT_LOGS[vm.scenario] if in_incident and rng.random() < 0.6 else NORMAL[vm.scenario]
            level, source, message = rng.choice(table)
            ts = t - timedelta(minutes=ago) + timedelta(seconds=rng.randint(0, 59))
            out.append((level, _log_line(ts, level, source, message)))
        if vm.scenario == "stopped" and ago == STOPPED_AGO:
            for level, source, message in LAST_LOGS_BEFORE_STOP:
                out.append((level, _log_line(t - timedelta(minutes=ago), level, source, message)))
    return out


def log_lines(vm: VM, lines: int, level: str | None, since_minutes: int) -> list[str]:
    pool = _pool(vm, since_minutes)
    if level:
        pool = [p for p in pool if p[0] == level.upper()]
    return [line for _, line in pool[-lines:]]


def huge_log_stream(vm: VM, total_lines: int = 400_000):
    """A fault: ~50 MB of JSON, produced lazily so the server never holds it in memory."""
    yield f'{{"vm_id":"{vm.id}","lines":['
    t = now()
    for i in range(total_lines):
        sep = "" if i == 0 else ","
        ts = (t - timedelta(seconds=total_lines - i)).strftime("%Y-%m-%dT%H:%M:%SZ")
        yield f'{sep}"{ts} INFO app[{1000 + i % 50}] request {i} handled in {i % 97}ms path=/api/v1/items/{i}"'
    yield "]}"
