import json
from pathlib import Path
from uuid import uuid4
from concurrent.futures import ThreadPoolExecutor
import pytest
from fastapi.testclient import TestClient
from app.main import create_app
from app.core.config import Settings
from app.services.state import StateService
from app.schemas.alerts import AlertIn
from app.schemas.runs import RunCreate

BASE = Path(__file__).resolve().parents[1] / "examples"
P = "/api/v1/"


def sample(name):
    return json.loads((BASE / f"{name}.json").read_text(encoding="utf-8"))


@pytest.fixture
def env():
    clock = [100.0]
    store = StateService(clock=lambda: clock[0])
    with TestClient(create_app(store)) as client:
        yield client, clock


def new_run(c):
    r = c.post(P+"runs", json={"camera_id": "cam-01", "source_mode": "simulation"})
    assert r.status_code == 201, r.text
    return r.json()["run_id"]


def post_frame(c, rid, frame=None):
    return c.post(P+"telemetry", json={"run_id": rid, "frame": frame or sample("frame")})


def post_alert(c, rid, event=None):
    return c.post(P+"alerts", json={"run_id": rid, "event": event or sample("alert")})


def get(c, path, rid, **kwargs):
    return c.get(P+path, params={"run_id": rid, **kwargs})


def test_initial_state(env):
    c, _ = env
    rid = new_run(c)
    assert get(c,"status",rid).json()["state"] == "waiting"
    assert get(c,"telemetry/latest",rid).status_code == 404
    assert get(c,"metrics",rid).status_code == 404
    assert get(c,"alerts",rid).json() == []
    assert len(c.get(P+"runs").json()) == 1


def test_frame_roundtrip(env):
    c, _ = env
    rid = new_run(c)
    r = post_frame(c,rid)
    assert r.status_code == 200, r.text
    assert r.json()["frame"] == sample("frame")
    assert get(c,"telemetry/latest",rid).json()["telemetry"] == r.json()
    assert get(c,"status",rid).json()["state"] == "receiving"


def test_stale_and_retry_does_not_refresh(env):
    c, clock = env
    rid = new_run(c)
    first = post_frame(c,rid).json()
    clock[0] += 5.0
    assert get(c,"status",rid).json()["state"] == "stale"
    assert get(c,"telemetry/latest",rid).json()["stale"] is True
    assert post_frame(c,rid).json() == first
    assert get(c,"status",rid).json()["state"] == "stale"
    frame = sample("frame"); frame["frame_id"] += 1; frame["timestamp_ms"] += 33
    assert post_frame(c,rid,frame).status_code == 200
    assert get(c,"status",rid).json()["state"] == "receiving"


def test_camera_run_accepts_source_mode_and_goes_stale(env):
    """Fase 3: camera e um SourceMode valido e o estado stale e o cenario real dela."""
    c, clock = env
    r = c.post(P+"runs", json={"camera_id": "celular-01", "source_mode": "camera"})
    assert r.status_code == 201, r.text
    assert r.json()["source_mode"] == "camera"
    rid = r.json()["run_id"]
    assert get(c, "status", rid).json()["state"] == "waiting"
    assert post_frame(c, rid).status_code == 200
    assert get(c, "status", rid).json()["state"] == "receiving"
    clock[0] += 5.0
    status = get(c, "status", rid).json()
    assert status["state"] == "stale"
    assert status["run"]["source_mode"] == "camera"
    assert get(c, "telemetry/latest", rid).json()["stale"] is True


def test_out_of_order_and_conflicting_frames(env):
    c, _ = env
    rid = new_run(c); assert post_frame(c,rid).status_code == 200
    frame = sample("frame"); frame["frame_id"] -= 1
    assert post_frame(c,rid,frame).status_code == 409
    frame = sample("frame"); frame["timestamp_ms"] += 1
    assert post_frame(c,rid,frame).status_code == 409
    frame = sample("frame"); frame["frame_id"] += 1; frame["timestamp_ms"] -= 1
    assert post_frame(c,rid,frame).status_code == 409
    assert get(c,"status",rid).json()["latest_frame_id"] == 30


def test_lost_load(env):
    c, _ = env; rid = new_run(c); f = sample("frame")
    f["vision"]["load"]["status"] = "lost"
    f["vision"]["hook"] = {"point": None, "status": "lost"}
    assert post_frame(c,rid,f).status_code == 422
    f["risk"]["risk"] = {"status":"indeterminate", "level":"none", "person_ids":[], "assessment":"unavailable"}
    f["risk"]["zones"] = [{"level":"red","polygon":[]},{"level":"yellow","polygon":[]}]
    f["risk"]["signals"] = []
    assert post_frame(c,rid,f).status_code == 200
    assert get(c,"telemetry/latest",rid).json()["telemetry"]["frame"]["risk"]["risk"]["level"] == "none"


def test_red_before_critical(env):
    c, _ = env; rid = new_run(c); f = sample("frame")
    f["risk"]["risk"].update(status="monitoring", person_ids=[])
    assert post_frame(c,rid,f).status_code == 200
    assert get(c,"alerts",rid).json() == []


@pytest.mark.parametrize("case", ["negative_frame", "bad_box", "bad_id", "bad_enum", "extra_field", "bad_polygon", "tracking_no_point", "missing_zone", "invalid_intrusion"])
def test_invalid_frames(env,case):
    c, _ = env; rid = new_run(c); f = sample("frame")
    if case == "negative_frame": f["frame_id"] = -1
    elif case == "bad_box": f["vision"]["load"]["bbox"] = [200,100,100,200]
    elif case == "bad_id": f["vision"]["people"][0]["id"] = -2
    elif case == "bad_enum": f["risk"]["risk"]["level"] = "blue"
    elif case == "extra_field": f["typo"] = 1
    elif case == "bad_polygon": f["risk"]["zones"][0]["polygon"] = [[[1,2],[3,4]]]
    elif case == "tracking_no_point": f["vision"]["hook"]["point"] = None
    elif case == "missing_zone": f["risk"]["zones"].pop()
    elif case == "invalid_intrusion": f["risk"]["risk"]["person_ids"] = []
    assert post_frame(c,rid,f).status_code == 422
    assert get(c,"status",rid).json()["state"] == "waiting"


def test_alert_retry_conflict_and_isolation(env):
    c,_ = env; a,b = new_run(c),new_run(c)
    first = post_alert(c,a); assert first.status_code == 201, first.text
    repeat = post_alert(c,a); assert repeat.status_code == 200
    assert first.json() == repeat.json()
    eid = first.json()["event_id"]
    assert get(c,f"alerts/{eid}",a).status_code == 200
    assert get(c,f"alerts/{eid}",b).status_code == 404
    assert get(c,"alerts",b).json() == []
    event = sample("alert"); event["swing_radius_m"] += 1
    assert post_alert(c,a,event).status_code == 409
    assert get(c,"status",a).json()["alerts_count"] == 1
    assert post_alert(c,b).json()["event_id"] != eid


def test_alert_path_is_not_public_path(env):
    c,_ = env; rid = new_run(c); event = sample("alert")
    event["clip"] = r"C:\Users\name\saida\clipes\alerta.mp4"
    r = post_alert(c,rid,event)
    assert r.status_code == 201
    assert r.json()["event"]["clip"] == "alerta.mp4"


def test_alert_pagination(env):
    c,_ = env; rid = new_run(c)
    for i in range(3):
        e = sample("alert"); e["frame_id"] += i
        assert post_alert(c,rid,e).status_code == 201
    assert get(c,"alerts",rid,offset=1,limit=1).json()[0]["event"]["frame_id"] == 31
    assert get(c,"alerts",rid,limit=101).status_code == 422


def test_metrics_and_finish(env):
    c,_ = env; rid = new_run(c); post_frame(c,rid)
    data = sample("metrics"); data["fps_medio"] = None
    assert c.post(P+"metrics",json={"run_id":rid,"metrics":data}).status_code == 200
    assert get(c,"metrics",rid).json()["metrics"]["fps_medio"] is None
    data["pct_aproximado"] = 101
    assert c.post(P+"metrics",json={"run_id":rid,"metrics":data}).status_code == 422
    finish = c.post(P+f"runs/{rid}/finish")
    assert finish.status_code == 200
    assert c.post(P+f"runs/{rid}/finish").json() == finish.json()
    assert get(c,"status",rid).json()["state"] == "finished"
    assert get(c,"telemetry/latest",rid).json()["stale"] is True
    assert post_frame(c,rid).status_code == 409
    assert post_alert(c,rid).status_code == 409


def test_unknown_run(env):
    c,_ = env; rid = str(uuid4())
    assert get(c,"status",rid).status_code == 404
    assert post_frame(c,rid).status_code == 404


def test_capacity():
    with TestClient(create_app(StateService(Settings(max_runs=1,max_alerts_per_run=1)))) as c:
        rid = new_run(c)
        assert c.post(P+"runs",json={"camera_id":"cam-02","source_mode":"video"}).status_code == 503
        assert post_alert(c,rid).status_code == 201
        e = sample("alert"); e["frame_id"] += 1
        assert post_alert(c,rid,e).status_code == 503
        assert get(c,"status",rid).json()["alerts_count"] == 1


def test_concurrent_alert_retry():
    store = StateService()
    run = store.create_run(RunCreate(camera_id="cam",source_mode="simulation"))
    payload = AlertIn(run_id=run.run_id,event=sample("alert"))
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(lambda _: store.ingest_alert(payload),range(24)))
    assert sum(created for _,created in results) == 1
    assert len({record.event_id for record,_ in results}) == 1


def test_run_state_not_shared_between_apps():
    with TestClient(create_app()) as a, TestClient(create_app()) as b:
        rid = new_run(a)
        assert get(b,"status",rid).status_code == 404
