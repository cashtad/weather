from http.client import HTTPConnection, HTTPException
import json
from pathlib import Path
import socket
import subprocess
import tempfile
import time
from urllib.parse import urlencode
from uuid import UUID

from run import FAVORITES, FRONTEND, RESTLER, register, request, test_grammar


ITEM = FAVORITES + "/{id}"
CITY = {"name": "Plzen", "lat": 49.7384, "lon": 13.3736, "displayName": "Plzen"}
QUOTED_LATITUDE = {**CITY, "lat": "49.7384"}
RENAME = {"displayName": "Home"}
BLANK_NAME = {"displayName": " "}

# The first payload for each operation is valid, including when used as a sequence prefix.
CASES = {
    ("POST", FAVORITES): [
        ("regular coordinates", CITY, 200),
        ("latitude at -90", {**CITY, "lat": -90}, 200),
        ("latitude at 90", {**CITY, "lat": 90}, 200),
        ("latitude below -90", {**CITY, "lat": -90.01}, 400),
        ("latitude above 90", {**CITY, "lat": 90.01}, 400),
        ("longitude at -180", {**CITY, "lon": -180}, 200),
        ("longitude at 180", {**CITY, "lon": 180}, 200),
        ("longitude below -180", {**CITY, "lon": -180.01}, 400),
        ("longitude above 180", {**CITY, "lon": 180.01}, 400),
        ("missing displayName", {"name": "Plzen", "lat": 49.7384, "lon": 13.3736}, 400),
        ("latitude supplied as a string", QUOTED_LATITUDE, 400),
    ],
    ("PATCH", ITEM): [
        ("regular rename", RENAME, 200),
        ("displayName of length 255", {"displayName": "a" * 255}, 200),
        ("displayName of length 256", {"displayName": "a" * 256}, 400),
        ("blank displayName", BLANK_NAME, 400),
        ("missing displayName", {}, 400),
    ],
}


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")


def compile_grammar():
    source = Path(__file__).resolve().with_name("openapi.json")
    with tempfile.TemporaryDirectory(prefix="weather-restler-compile-") as temporary:
        subprocess.run([*RESTLER, "compile", "--api_spec", str(source)], cwd=temporary, check=True, timeout=180)
        dictionary = json.loads((Path(temporary) / "Compile/dict.json").read_text(encoding="utf-8-sig"))

    payloads = dictionary.setdefault("restler_custom_payload", {})
    for (method, endpoint), cases in CASES.items():
        payloads[f"{endpoint}/{method.lower()}/__body__"] = [json.dumps(body) for _, body, _ in cases]

    spec = json.loads(source.read_text(encoding="utf-8"))
    delete_dependency = next(
        annotation for annotation in spec["x-restler-global-annotations"] if annotation["consumer_method"] == "DELETE"
    )
    delete_dependency.update(producer_endpoint=ITEM, producer_method="PATCH")

    compiled = Path("Compile").resolve()
    spec_path = Path("openapi-extended.json").resolve()
    dictionary_path = Path("case-dictionary.json").resolve()
    config_path = Path("compiler-config.json").resolve()
    write_json(spec_path, spec)
    write_json(dictionary_path, dictionary)
    write_json(config_path, {
        "SwaggerSpecFilePath": [str(spec_path)],
        "CustomDictionaryFilePath": str(dictionary_path),
        "GrammarOutputDirectoryPath": str(compiled),
        "UseBodyExamples": False,
        "ResolveBodyDependencies": True,
        "UseRefreshableToken": True,
    })
    subprocess.run([*RESTLER, "compile", str(config_path)], check=True, timeout=180)
    return compiled


def read_coverage():
    coverage_file = next(Path("Test").rglob("speccov.json"), None)
    coverage = json.loads(coverage_file.read_text(encoding="utf-8-sig")) if coverage_file else {}
    observations = []
    sequences = set()
    for entry in coverage.values():
        sample = entry.get("sample_request") or {}
        status = sample.get("response_status_code") or entry.get("status_code")
        if not status:
            continue
        try:
            body = json.loads(sample.get("request_body") or "null")
        except json.JSONDecodeError:
            body = None
        observations.append((entry["verb"], entry["endpoint"], body, int(status)))
        if int(status) == 200:
            prefix = [coverage[item["id"]]["verb"] for item in (entry.get("matching_prefix") or []) if item.get("id") in coverage]
            sequences.add(tuple(prefix + [entry["verb"]]))

    cases = []
    for (method, endpoint), expected_cases in CASES.items():
        for name, body, expected in expected_cases:
            observed = sorted({status for verb, route, data, status in observations if (verb, route, data) == (method, endpoint, body)})
            cases.append({"operation": method, "case": name, "expected": expected, "observed": observed})

    return {
        "coverage_file": str(coverage_file) if coverage_file else None,
        "successful_sequences": sorted(sequences),
        "create_rename_delete_covered": ("POST", "PATCH", "DELETE") in sequences,
        "observed_5xx": sorted({status for _, _, _, status in observations if 500 <= status < 600}),
        "cases": cases,
    }


def list_favorites(token):
    status, body = request("GET", FAVORITES, token=token)
    if status != 200:
        raise RuntimeError(f"Listing test favorites returned HTTP {status}")
    favorites = json.loads(body)
    if not isinstance(favorites, list):
        raise RuntimeError("Favorites response is not an array")
    return favorites


def check_lifecycle(token, checks):
    status, body = request("POST", FAVORITES, CITY, token)
    checks["create"] = status
    if status != 200:
        return
    favorite_id = str(UUID(json.loads(body)["id"]))
    path = f"{FAVORITES}/{favorite_id}"
    checks["visible_after_create"] = any(item["id"] == favorite_id for item in list_favorites(token))
    checks["reject_blank_rename"] = request("PATCH", path, BLANK_NAME, token)[0]
    checks["original_name_preserved"] = any(
        item["id"] == favorite_id and item["displayName"] == CITY["displayName"] for item in list_favorites(token)
    )
    checks["rename"] = request("PATCH", path, RENAME, token)[0]
    checks["new_name_persisted"] = any(
        item["id"] == favorite_id and item["displayName"] == RENAME["displayName"] for item in list_favorites(token)
    )
    checks["delete"] = request("DELETE", path, token=token)[0]
    checks["absent_after_delete"] = all(item["id"] != favorite_id for item in list_favorites(token))


def collect_monitoring(start, end):
    counter = 'http_server_requests_seconds_count{job="weather-backend",uri!~"/actuator.*"'
    requests = f"sum(rate({counter}}}[20s]))"
    queries = {
        "requests_per_second": requests,
        "http_4xx_per_second": f'sum(rate({counter},status=~"4.."}}[20s])) or 0 * {requests}',
        "http_5xx_per_second": f'sum(rate({counter},status=~"5.."}}[20s])) or 0 * {requests}',
        "p95_seconds": 'histogram_quantile(0.95,sum by (le) (rate(http_server_requests_seconds_bucket{job="weather-backend",uri!~"/actuator.*"}[20s])))',
        "cpu_fraction": 'process_cpu_usage{job="weather-backend"}',
        "jvm_used_bytes": 'sum by (area) (jvm_memory_used_bytes{job="weather-backend"})',
        "scrape_up": 'up{job="weather-backend"}',
    }
    time.sleep(max(0, end - time.time()))
    samples = {}
    connection = HTTPConnection("prometheus", 9090, timeout=5)
    try:
        for name, query in queries.items():
            arguments = urlencode({"query": query, "start": start, "end": end, "step": 5})
            connection.request("GET", "/api/v1/query_range?" + arguments)
            response = connection.getresponse()
            result = json.loads(response.read())
            samples[name] = result.get("data", {}).get("result", []) if response.status == 200 else {"http_status": response.status}
    finally:
        connection.close()
    write_json(Path("monitoring.json"), samples)


def main():
    target_ip = socket.gethostbyname(FRONTEND)
    compiled = compile_grammar()
    token = register()
    if list_favorites(token):
        raise RuntimeError("Expected a new test account with an empty favorites list")

    started = time.time()
    report = {"restler_started_unix": started}
    try:
        test_grammar(compiled, target_ip, token, all_combinations=True)
    except subprocess.SubprocessError as error:
        report["restler_process_error"] = str(error)
    report["restler_ended_unix"] = time.time()

    lifecycle = report["lifecycle"] = {}
    try:
        report["remaining_after_restler"] = len(list_favorites(token))
        report["restler"] = read_coverage()
        for case in report["restler"]["cases"]:
            if case["case"] == "latitude supplied as a string" and 200 in case["observed"]:
                report["quoted_latitude_repeat"] = request("POST", FAVORITES, QUOTED_LATITUDE, token)[0]
        check_lifecycle(token, lifecycle)
    except (HTTPException, OSError, RuntimeError, ValueError, KeyError, TypeError) as error:
        report["analysis_error"] = str(error)

    try:
        remaining = list_favorites(token)
        if remaining:
            report["cleanup_statuses"] = [
                request("DELETE", f"{FAVORITES}/{UUID(item['id'])}", token=token)[0] for item in remaining
            ]
        report["remaining_test_favorites"] = len(list_favorites(token))
    except (HTTPException, OSError, RuntimeError, ValueError, KeyError, TypeError) as error:
        report["cleanup_error"] = str(error)

    report["checks_ended_unix"] = time.time()
    start, end = int(started) - 30, int(report["checks_ended_unix"]) + 11
    report["grafana_url"] = f"http://localhost:3000/d/pte-weather/pte-weather-dashboard?from={start * 1000}&to={end * 1000}"
    write_json(Path("report.json"), report)

    try:
        collect_monitoring(start, end)
    except (HTTPException, OSError, ValueError) as error:
        write_json(Path("monitoring.json"), {"collection_error": str(error)})

    cases = report.get("restler", {}).get("cases", [])
    print(f"RESTler payloads observed: {sum(bool(case['observed']) for case in cases)}/{sum(map(len, CASES.values()))}")
    print(f"Remaining test favorites: {report.get('remaining_test_favorites', 'unknown')}")
    print(report["grafana_url"])
    print("Results: report.json, monitoring.json and Test/")


if __name__ == "__main__":
    main()
