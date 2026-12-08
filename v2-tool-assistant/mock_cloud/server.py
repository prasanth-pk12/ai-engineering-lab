"""Mock cloud API: a stand-in for the cloud provider that owns your VMs.

The assistant never imports this module. It only talks to it over HTTP, exactly as it would talk
to a real provider. /admin/faults lets the break-it scripts make it slow, broken or enormous.
"""
import asyncio

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from mock_cloud import data

app = FastAPI(title="Mock cloud API", description="Fake VMs for the v2 tool-calling lab.")

FAULTS = {"mode": "none", "delay_s": 0.0}  # mode: none | slow | error | huge_logs


class FaultRequest(BaseModel):
    mode: str = "none"
    delay_s: float = 0.0


@app.get("/health")
def health():
    return {"status": "ok"}


async def _apply_faults():
    """Run on every data request, so a fault hits all the tools the same way."""
    if FAULTS["mode"] == "slow":
        await asyncio.sleep(FAULTS["delay_s"])
    elif FAULTS["mode"] == "error":
        raise HTTPException(500, {"error": "internal_error", "message": "mock cloud is failing on purpose"})


def _vm(vm_id: str) -> data.VM:
    try:
        return data.get_vm(vm_id)
    except KeyError:
        raise HTTPException(
            404,
            {"error": "vm_not_found", "message": f"No VM with id '{vm_id}'", "known_ids": sorted(data.FLEET)},
        )


def _running_vm(vm_id: str) -> data.VM:
    vm = _vm(vm_id)
    if vm.state != "running":
        raise HTTPException(
            409, {"error": "vm_stopped", "message": f"{vm_id} is stopped, so it reports no metrics"}
        )
    return vm


@app.get("/vms")
async def list_vms():
    await _apply_faults()
    return [{"id": v.id, "name": v.name, "state": v.state, "region": v.region} for v in data.FLEET.values()]


@app.get("/vms/{vm_id}")
async def vm_status(vm_id: str):
    await _apply_faults()
    return data.status_report(_vm(vm_id))


@app.get("/vms/{vm_id}/metrics/cpu")
async def cpu_metrics(vm_id: str, minutes: int = Query(15, ge=1, le=180)):
    await _apply_faults()
    return data.cpu_report(_running_vm(vm_id), minutes)


@app.get("/vms/{vm_id}/metrics/memory")
async def memory_metrics(vm_id: str, minutes: int = Query(15, ge=1, le=180)):
    await _apply_faults()
    return data.memory_report(_running_vm(vm_id), minutes)


@app.get("/vms/{vm_id}/logs")
async def logs(
    vm_id: str,
    lines: int = Query(50, ge=1, le=1000),
    level: str | None = Query(None, pattern="^(?i:INFO|WARN|ERROR)$"),
    since_minutes: int = Query(60, ge=1, le=180),
):
    await _apply_faults()
    vm = _vm(vm_id)  # a stopped VM still has logs
    if FAULTS["mode"] == "huge_logs":
        return StreamingResponse(data.huge_log_stream(vm), media_type="application/json")
    selected = data.log_lines(vm, lines, level, since_minutes)
    return {"vm_id": vm.id, "returned": len(selected), "lines": selected}


@app.get("/admin/faults")
def get_faults():
    return FAULTS


@app.post("/admin/faults")
def set_faults(req: FaultRequest):
    if req.mode not in ("none", "slow", "error", "huge_logs"):
        raise HTTPException(422, "mode must be none, slow, error or huge_logs")
    FAULTS.update(mode=req.mode, delay_s=req.delay_s)
    return FAULTS


@app.delete("/admin/faults")
def clear_faults():
    FAULTS.update(mode="none", delay_s=0.0)
    return FAULTS
