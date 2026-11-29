"""Publica uma sessão fictícia via HTTP real; nunca inicia câmera ou YOLO."""
import argparse
import json
from pathlib import Path
import httpx

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


def load(name: str):
    return json.loads((EXAMPLES / f"{name}.json").read_text(encoding="utf-8"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    parser.add_argument("--keep-open", action="store_true", help="não encerra a sessão; permite observar stale após 5 s")
    args = parser.parse_args()
    with httpx.Client(base_url=args.url.rstrip("/") + "/api/v1/", timeout=5.0) as client:
        def request(method, path, **kwargs):
            response = client.request(method, path, **kwargs)
            print(f"{method} {path}: {response.status_code}")
            if response.is_error:
                print(response.text)
            response.raise_for_status()
            return response.json()

        run = request("POST", "runs", json={"camera_id": "demo-01", "source_mode": "simulation"})
        run_id = run["run_id"]
        print("RUN_ID:", run_id)
        frame = load("frame")
        request("POST", "telemetry", json={"run_id": run_id, "frame": frame})
        alert = {"run_id": run_id, "event": load("alert")}
        first = request("POST", "alerts", json=alert)
        repeat = request("POST", "alerts", json=alert)
        assert first["event_id"] == repeat["event_id"]
        request("POST", "metrics", json={"run_id": run_id, "metrics": load("metrics")})
        params = {"run_id": run_id}
        print(json.dumps(request("GET", "status", params=params), indent=2))
        request("GET", "telemetry/latest", params=params)
        request("GET", "alerts", params=params)
        request("GET", "metrics", params=params)
        if not args.keep_open:
            request("POST", f"runs/{run_id}/finish")
            print("Sessão fictícia concluída; consultas continuam disponíveis.")
        else:
            print("Sessão fictícia mantida aberta; sem novos frames, ficará stale.")


if __name__ == "__main__":
    main()
