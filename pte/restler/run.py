from http.client import HTTPConnection
import json
from pathlib import Path
import socket
import subprocess
import tempfile
from uuid import uuid4


FRONTEND = "frontend"
FAVORITES = "/api/v1/favorites"
RESTLER = ["dotnet", "/RESTler/restler/Restler.dll"]


def request(method, path, payload=None, token=None):
    headers = {"Content-Type": "application/json"}
    if token is not None:
        headers["Authorization"] = f"Bearer {token}"

    connection = HTTPConnection(FRONTEND, 80, timeout=15)
    try:
        body = json.dumps(payload) if payload is not None else None
        connection.request(method, path, body, headers)
        response = connection.getresponse()
        return response.status, response.read()
    finally:
        connection.close()


def register():
    run_id = uuid4().hex
    status, body = request("POST", "/api/v1/auth/register", {
        "email": f"pte-restler-{run_id}@example.test",
        "password": f"pte-{run_id}",
    })
    if status != 200:
        raise RuntimeError(f"Test account registration returned HTTP {status}")

    token = json.loads(body).get("token")
    if not isinstance(token, str) or not token:
        raise RuntimeError("Test account registration did not return a JWT")
    return token


def check_validation(token):
    city = {"name": "Plzen", "lat": 49.7384, "lon": 13.3736}
    cases = [
        ("missing displayName", "POST", FAVORITES, city, 400),
        ("latitude above range", "POST", FAVORITES, {**city, "lat": 91, "displayName": "Plzen"}, 400),
        ("unknown favorite", "PATCH", f"{FAVORITES}/{uuid4()}", {"displayName": "Home"}, 404),
    ]
    results = []
    for name, method, path, payload, expected in cases:
        status, _ = request(method, path, payload, token)
        results.append({"case": name, "method": method, "path": path, "expected": expected, "actual": status})
        print(f"{name}: HTTP {status} (expected {expected})", flush=True)

    Path("validation.json").write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    return all(result["actual"] == result["expected"] for result in results)


def test_grammar(compiled, target_ip, token, *, all_combinations=False):
    settings = json.loads((compiled / "engine_settings.json").read_text(encoding="utf-8-sig"))
    if all_combinations:
        settings["max_combinations"] = 20

    with tempfile.TemporaryDirectory(prefix="weather-restler-auth-") as directory:
        token_file = Path(directory) / "token.txt"
        token_file.write_text(f"{{'weather': {{}}}}\nAuthorization: Bearer {token}\n", encoding="utf-8")

        settings["authentication"] = {"token": {
            "location": str(token_file),
            "token_refresh_interval": 300,
        }}
        settings_file = Path(directory) / "settings.json"
        settings_file.write_text(json.dumps(settings), encoding="utf-8")
        command = [
            *RESTLER, "test",
            "--grammar_file", str(compiled / "grammar.py"),
            "--dictionary_file", str(compiled / "dict.json"),
            "--settings", str(settings_file),
            "--target_ip", target_ip,
            "--target_port", "80",
            "--host", FRONTEND,
            "--no_ssl",
        ]
        if all_combinations:
            command.append("--test_all_combinations")
        subprocess.run(command, check=True, timeout=300)


def main():
    target_ip = socket.gethostbyname(FRONTEND)
    spec = Path(__file__).resolve().with_name("openapi.json")
    subprocess.run([*RESTLER, "compile", "--api_spec", str(spec)], check=True, timeout=180)

    token = register()
    validation_passed = check_validation(token)
    test_grammar(Path("Compile").resolve(), target_ip, token)

    print("See Test/ for RESTler coverage and validation.json for the control requests.")
    if not validation_passed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
