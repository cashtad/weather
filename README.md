# Weather Dashboard

A full-stack weather application for the **Distributed Systems** course (*Distribuované systémy*). Search for a city, see current and forecast weather, and save favorite locations after signing in.

**Stack:** Java 17 / Spring Boot 4, PostgreSQL 16, Vite 8 / JavaScript, Nginx, Docker Compose, and Kubernetes (Minikube). Weather data comes from OpenWeather.

```text
Browser → Nginx (frontend and /api proxy) → Spring Boot API → PostgreSQL
                                                  └──────────→ OpenWeather
```

The project supports two local deployment methods: Docker Compose (first submission) and Minikube (second submission). Both run the same application with **separate databases**.

## Requirements

- **Docker Compose:** Docker Desktop with Linux containers (or Docker Engine with Compose).
- **Minikube:** Docker Desktop, [Minikube](https://minikube.sigs.k8s.io/docs/start/), and `kubectl`.
- A valid OpenWeather API key with access to One Call 3.0.

Run the commands below from the repository root in **Windows PowerShell**.

## Configuration

Copy `.env.example` to `.env` if `.env` does not already exist:

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

Set `DB_NAME`, `DB_USER`, `DB_PASS`, `JWT_SECRET`, and `OPENWEATHER_API_KEY`. The JWT secret must be a Base64-encoded value of at least 32 random bytes. Compose reads `DB_NAME` and `DB_USER` from `.env`. Minikube uses `weather` for both from `k8s/configmap.yaml`. **Never commit `.env`.** Keep the same database credentials when restarting an existing database.

## Option A — Docker Compose

```powershell
docker compose up --build -d
docker compose ps
```

Wait until all three containers are healthy, then open **http://localhost:8080** (or the port set by `FRONTEND_PORT`). To stop the application without removing its database volume:

```powershell
docker compose down
```

## Option B — Kubernetes / Minikube

### First-time deployment

**1. Start Minikube and load the application images:**

```powershell
minikube start --driver=docker
docker build -t weather-backend:dev .
docker build -t weather-frontend:dev ./frontend
minikube image load weather-backend:dev
minikube image load weather-frontend:dev
```

**2. Create the namespace and credentials:**

```powershell
kubectl --context=minikube apply -f k8s/namespace.yaml
kubectl --context=minikube -n weather-dashboard create secret generic weather-secrets --from-env-file=.env
```

This **first-run** command imports `.env` into a Kubernetes Secret. Use plain, unquoted `KEY=value` entries with literal values. The manifests use `DB_PASS`, `JWT_SECRET`, and `OPENWEATHER_API_KEY`. Reuse `weather-secrets` if it already exists and keep `DB_PASS` consistent with the initialized database. See [Kubernetes setup notes](docs/kubernetes-setup.md) for details.

**3. Deploy the database, backend, and frontend in order:**

```powershell
kubectl --context=minikube -n weather-dashboard apply -f k8s/configmap.yaml -f k8s/postgres-service.yaml -f k8s/postgres-headless-service.yaml -f k8s/postgres-statefulset.yaml
kubectl --context=minikube -n weather-dashboard rollout status statefulset/postgres --timeout=240s

kubectl --context=minikube -n weather-dashboard apply -f k8s/backend-service.yaml -f k8s/backend-deployment.yaml
kubectl --context=minikube -n weather-dashboard rollout status deployment/backend --timeout=240s

kubectl --context=minikube -n weather-dashboard apply -f k8s/frontend-nginx-configmap.yaml -f k8s/frontend-service.yaml -f k8s/frontend-deployment.yaml
kubectl --context=minikube -n weather-dashboard rollout status deployment/frontend --timeout=120s
```

**4. Check the deployment and open the website:**

```powershell
kubectl --context=minikube -n weather-dashboard get pods,pvc
kubectl --context=minikube -n weather-dashboard port-forward --address 127.0.0.1 service/frontend 8081:80
```

Open **http://localhost:8081**. The frontend, backend, and PostgreSQL Pods should each be `1/1 Ready`; the database PVC should be `Bound`.

**Keep the port-forward terminal open** while using the site. `Ctrl+C` closes only the forwarding connection, not the Kubernetes Pods.

### Using an already deployed cluster

You do **not** need to rebuild images or recreate Secrets every time:

```powershell
minikube start --driver=docker
kubectl --context=minikube -n weather-dashboard get pods
kubectl --context=minikube -n weather-dashboard port-forward --address 127.0.0.1 service/frontend 8081:80
```

To stop the local cluster, use `minikube stop`. Avoid `minikube delete`: it can remove the cluster's local database storage.

## Verify the application

1. Search for **Prague** and check current, hourly, and weekly weather.
2. Register and sign in; save Prague to **Saved places**.
3. Refresh the page, select and remove the favorite, then sign out.
4. Check the Kubernetes workloads with `kubectl --context=minikube -n weather-dashboard get pods,pvc,services`.

A quick API check through the frontend (while port-forward is active):

```powershell
curl.exe -i http://localhost:8081/healthz
curl.exe -i 'http://localhost:8081/api/v1/geo/search?name=Prague'
curl.exe -i http://localhost:8081/api/v1/user/me
```

Expected statuses: **204** (Nginx health), **200** (city search), **401** (protected endpoint without JWT).

## What was verified in Kubernetes?

- Scaling the backend from 1 to 3 Pods; traffic reached all three through one Service.
- Rolling restart: 90/90 expected HTTP responses in the observed sample.
- Automatic replacement after deleting a backend Pod (ready again in about 16 seconds).
- PostgreSQL outage: backend liveness stayed healthy, readiness became unhealthy, and both recovered after the database returned.
- Persistent PostgreSQL data stored in a PVC across Pod recreation.

These are **single-node Minikube** experiments, not a guarantee of high availability. See [Kubernetes setup and test notes](docs/kubernetes-setup.md).

**Next course milestone:** deployment to Kubernetes on AWS (not yet implemented).
