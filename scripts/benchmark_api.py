"""Mede round-trip HTTP de alertas simulados; não mede inferência ou vibração."""
import argparse
import json
import statistics
import time
from pathlib import Path
import httpx


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--url', default='http://127.0.0.1:8000')
    parser.add_argument('--count', type=int, default=30, choices=range(1, 501), metavar='1..500')
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    sample = json.loads((Path(__file__).resolve().parents[1] / 'examples' / 'alert.json').read_text())
    with httpx.Client(base_url=args.url.rstrip('/')+'/api/v1/', timeout=5) as c:
        run = c.post('runs', json={'camera_id':'benchmark', 'source_mode':'simulation'})
        run.raise_for_status(); rid=run.json()['run_id']
        times=[]
        try:
            for i in range(args.count):
                event={**sample,'frame_id':i,'timestamp_ms':i*33,'clip':None}
                t=time.perf_counter_ns()
                response=c.post('alerts',json={'run_id':rid,'event':event})
                elapsed=(time.perf_counter_ns()-t)/1e6
                response.raise_for_status(); assert response.status_code==201
                times.append(elapsed)
        finally:
            c.post(f'runs/{rid}/finish').raise_for_status()
    ordered=sorted(times)
    import math
    result={'run_id':rid,'samples':len(times),'measurement':'HTTP POST alert round-trip, simulated payload; includes client serialization, server handling and response','median_ms':round(statistics.median(times),3),'p95_ms':round(ordered[math.ceil(.95*len(times))-1],3),'min_ms':round(min(times),3),'max_ms':round(max(times),3)}
    text=json.dumps(result,indent=2)
    print(text)
    if args.output: args.output.write_text(text+'\n',encoding='utf-8')

if __name__=='__main__': main()
