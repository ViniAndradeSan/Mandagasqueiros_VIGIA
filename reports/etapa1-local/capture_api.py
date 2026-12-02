"""Capture local API evidence before its in-memory state is discarded."""
import json
import hashlib
from pathlib import Path
from urllib.request import urlopen

out = Path(__file__).resolve().parent
base = 'http://127.0.0.1:8000'
def get(route):
    with urlopen(base + route, timeout=10) as response:
        return json.load(response)

evidence = {'health': get('/api/v1/health'), 'runs': []}
for run in get('/api/v1/runs'):
    q = '?run_id=' + run['run_id']
    detail = {'run': run}
    for endpoint in ('status', 'telemetry/latest', 'alerts', 'metrics'):
        try:
            detail[endpoint] = get('/api/v1/' + endpoint + q)
        except Exception as exc:
            detail[endpoint] = str(exc)
    detail['clip_checks'] = []
    if isinstance(detail.get('alerts'), list):
        for event in detail['alerts']:
            route = '/api/v1/alerts/' + event['event_id'] + '/clip' + q
            try:
                with urlopen(base + route, timeout=10) as response:
                    clip = response.read()
                    detail['clip_checks'].append({'event_id': event['event_id'],
                        'bytes': len(clip), 'sha256': hashlib.sha256(clip).hexdigest()})
            except Exception as exc:
                detail['clip_checks'].append({'event_id': event['event_id'], 'error': str(exc)})
    evidence['runs'].append(detail)
(out / 'api-evidence.json').write_text(json.dumps(evidence, indent=2), encoding='utf-8')
(out / 'openapi.json').write_text(json.dumps(get('/openapi.json'), indent=2), encoding='utf-8')
print('API evidence saved:', out)
