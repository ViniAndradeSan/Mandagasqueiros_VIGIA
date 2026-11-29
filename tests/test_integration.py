import json
import threading
from pathlib import Path
from urllib.error import URLError
from fastapi.testclient import TestClient
from app.main import create_app
from integration.publisher import Publisher

BASE = Path(__file__).resolve().parents[1] / 'examples'

def sample(name):
    return json.loads((BASE / (name + '.json')).read_text())

def test_publisher_roundtrip_and_clip(tmp_path, monkeypatch):
    monkeypatch.setenv('VIGIA_EVIDENCE_ROOT', str(tmp_path / 'evidence'))
    with TestClient(create_app()) as client:
        def transport(path, payload):
            response = client.post('/api/v1/' + path, json=payload)
            assert response.status_code < 300, response.text
            return response.json()
        p = Publisher('http://unused', transport=transport)
        event = sample('alert')
        clip = tmp_path / Path(event['clip']).name
        clip.write_bytes(b'example bytes; route test only')
        assert p.alert(event)
        event['person_ids'].append(99)
        assert p.frame(sample('frame'))
        assert p.clip(clip)
        assert p.close(sample('metrics'))
        q = {'run_id': p.run_id}
        alerts = client.get('/api/v1/alerts', params=q).json()
        assert len(alerts) == 1 and alerts[0]['event']['person_ids'] == [3]
        assert client.get('/api/v1/status', params=q).json()['state'] == 'finished'
        assert client.get('/api/v1/telemetry/latest', params=q).json()['telemetry']['frame']['frame_id'] == 30
        response = client.get('/api/v1/alerts/'+alerts[0]['event_id']+'/clip', params=q)
        assert response.status_code == 200 and response.content == clip.read_bytes()
        assert client.get('/').status_code == 200


def test_publisher_retries_without_duplicate():
    with TestClient(create_app()) as client:
        failures = []
        def transport(path, payload):
            response = client.post('/api/v1/' + path, json=payload)
            assert response.status_code < 300, response.text
            if path == 'alerts' and not failures:
                failures.append(True)
                raise URLError('lost response after commit')
            return response.json()
        p = Publisher('http://unused', transport=transport)
        p.alert(sample('alert'))
        assert p.close()
        assert p.delivered_alerts == 1
        assert len(client.get('/api/v1/alerts', params={'run_id':p.run_id}).json()) == 1


def test_publisher_queue_bounded_and_nonblocking():
    gate = threading.Event()
    def transport(path, payload):
        if path == 'runs':
            gate.wait(2)
            return {'run_id':'a8152bb4-ad76-4abc-b5a6-d5dc8551ec8f'}
        return {}
    p = Publisher('http://unused', transport=transport, max_pending=1)
    try:
        assert p.alert(sample('alert'))
        assert not p.alert(sample('alert'))
        for i in range(20):
            f = sample('frame'); f['frame_id'] = i
            assert p.frame(f)
        assert p.dropped_frames == 19
    finally:
        gate.set()
        assert not p.close()
    assert p.delivered_alerts == 1


def test_api_unavailable_does_not_raise():
    def transport(path, payload):
        raise URLError('offline')
    p = Publisher('http://unused', transport=transport)
    p.frame(sample('frame'))
    assert not p.close()
    assert p.errors >= 1


def test_clip_unavailable_and_isolation(tmp_path, monkeypatch):
    monkeypatch.setenv('VIGIA_EVIDENCE_ROOT', str(tmp_path))
    with TestClient(create_app()) as c:
        rid=c.post('/api/v1/runs',json={'camera_id':'c','source_mode':'video'}).json()['run_id']
        event=c.post('/api/v1/alerts',json={'run_id':rid,'event':sample('alert')}).json()
        url='/api/v1/alerts/'+event['event_id']+'/clip'
        assert c.get(url,params={'run_id':rid}).status_code==404
        another=c.post('/api/v1/runs',json={'camera_id':'c','source_mode':'video'}).json()['run_id']
        assert c.get(url,params={'run_id':another}).status_code==404
