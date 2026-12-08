from fastapi.testclient import TestClient

from mock_cloud.server import app

client = TestClient(app)


def test_lists_five_vms():
    vms = client.get("/vms").json()
    assert {v["id"] for v in vms} == {"vm-web-01", "vm-app-02", "vm-db-01", "vm-batch-03", "vm-gw-04"}


def test_unknown_vm_is_404_with_known_ids():
    r = client.get("/vms/vm-nope-99")
    assert r.status_code == 404
    assert r.json()["detail"]["error"] == "vm_not_found"
    assert "vm-web-01" in r.json()["detail"]["known_ids"]


def test_cpu_runaway_vm_is_pinned_and_healthy_vm_is_not():
    hot = client.get("/vms/vm-app-02/metrics/cpu?minutes=15").json()
    calm = client.get("/vms/vm-web-01/metrics/cpu?minutes=15").json()
    assert hot["latest_percent"] > 90 and calm["latest_percent"] < 25
    assert hot["top_processes_by_cpu"][0]["name"] == "report-worker"


def test_oom_vm_has_full_memory_and_swap():
    m = client.get("/vms/vm-batch-03/metrics/memory").json()
    assert m["latest_used_percent"] > 95 and m["swap_used_percent"] > 85


def test_disk_full_shows_in_status_alerts():
    s = client.get("/vms/vm-db-01").json()
    assert any("100%" in a for a in s["active_alerts"])


def test_metrics_are_deterministic_for_the_same_minute():
    a = client.get("/vms/vm-app-02/metrics/cpu?minutes=10").json()["series"]
    b = client.get("/vms/vm-app-02/metrics/cpu?minutes=10").json()["series"]
    assert [p["percent"] for p in a] == [p["percent"] for p in b]


def test_stopped_vm_has_no_metrics_but_has_logs():
    assert client.get("/vms/vm-gw-04/metrics/cpu").status_code == 409
    logs = client.get("/vms/vm-gw-04/logs?lines=5").json()["lines"]
    assert logs and any("Shutdown" in line for line in client.get("/vms/vm-gw-04/logs?lines=200").json()["lines"])


def test_log_level_filter_and_line_limit():
    lines = client.get("/vms/vm-db-01/logs?lines=10&level=ERROR").json()["lines"]
    assert 0 < len(lines) <= 10 and all(" ERROR " in line for line in lines)


def test_faults_can_be_set_and_cleared():
    client.post("/admin/faults", json={"mode": "error"})
    assert client.get("/vms").status_code == 500
    client.delete("/admin/faults")
    assert client.get("/vms").status_code == 200
