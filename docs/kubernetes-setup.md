# Minikube — setup and test notes

This is a short reference for the second Distributed Systems submission. **Start with the [main README](../README.md)** for the commands that actually run the application. This document explains the Kubernetes resources, common problems, and the experiments already performed.

## What runs in Minikube?

| Resource | Purpose |
| --- | --- |
| `deployment/frontend` + `service/frontend` | Nginx serves the website and proxies `/api/` requests. |
| `deployment/backend` + `service/backend` | Spring Boot REST API with JWT and OpenWeather integration. |
| `statefulset/postgres` + `service/postgres` | One PostgreSQL 16 instance for users, favorites, and weather cache. |
| `service/postgres-headless` | Stable PostgreSQL StatefulSet Pod DNS. |
| `pvc/data-postgres-0` | Persistent database storage (2 GiB). |
| `configmap/weather-config` | Non-sensitive database configuration. |
| `configmap/frontend-nginx-config` | Nginx configuration for Kubernetes DNS. |
| `secret/weather-secrets` | Database password, JWT signing key, and OpenWeather API key. |

All application resources live in the `weather-dashboard` namespace. Only the frontend is accessed from the Windows host, using a **manual port-forward**. The backend and database have internal `ClusterIP` Services.

## First setup versus daily use

For a **new cluster**, follow the README in order: start Minikube, build and load the two images, create the namespace and Secret, then apply PostgreSQL, backend, and frontend manifests.

For an **existing cluster**, only start Minikube and run the frontend port-forward. There is no need to re-create the database, Secret, or Docker images on every start.

```powershell
minikube start --driver=docker
kubectl --context=minikube -n weather-dashboard get pods,pvc
kubectl --context=minikube -n weather-dashboard port-forward --address 127.0.0.1 service/frontend 8081:80
```

Open http://localhost:8081. The terminal must remain open. `Ctrl+C` closes the forwarding connection only.

## Credentials and database safety

For a **fresh local cluster**, the README uses `kubectl create secret generic weather-secrets --from-env-file=.env`. That command reads `KEY=value` entries literally: unlike Docker Compose, it does not expand `${VARIABLE}` references. It imports the entire `.env` file, including non-sensitive entries, into the Secret for convenience. This is a **local course-project shortcut**, not a production secret-management design. Check `.env` formatting before using it. Never commit `.env` or a generated Secret manifest.

The PostgreSQL image uses `DB_PASS` when **initializing an empty volume**. Changing the Secret alone does not change the password already stored in PostgreSQL. Reuse the same database credentials on subsequent starts. If your Secret already exists, do not overwrite it; verify its presence with:

```powershell
kubectl --context=minikube -n weather-dashboard describe secret weather-secrets
```

The database claim is `data-postgres-0`. Its retention policy is `Retain` when the StatefulSet is scaled down or deleted. **Do not delete the PVC**: Minikube's `standard` StorageClass uses an underlying PV reclaim policy of `Delete`. A PVC is not a backup.

A fresh database is initialized automatically by PostgreSQL; Spring Boot then applies Flyway migrations V1 and V2. Do not execute migrations manually.

## Useful checks

```powershell
kubectl --context=minikube get nodes
kubectl --context=minikube -n weather-dashboard get deployments,statefulsets,pods,services,pvc
kubectl --context=minikube -n weather-dashboard rollout status deployment/backend
kubectl --context=minikube -n weather-dashboard logs deployment/backend --tail=80
```

For direct backend health checks, temporarily open a second port-forward in another terminal:

```powershell
kubectl --context=minikube -n weather-dashboard port-forward service/backend 18080:8080
```

Then use `curl.exe http://localhost:18080/actuator/health/liveness` or `/actuator/health/readiness`. Stop the temporary port-forward when finished.

## Kubernetes experiments already completed

| Experiment | Observation | Meaning |
| --- | --- | --- |
| Scale backend 1 → 3 | All three Ready; 30/30 separate connections returned 200; traffic reached every Pod (8 / 14 / 8). | Service routes traffic to the available replicas. |
| Rolling restart (3 replicas) | 90/90 requests returned the expected 401; no errors in the observed sample. | Readiness and RollingUpdate supported uninterrupted responses in this test. |
| Delete sole backend Pod | Replacement ready after about 16 seconds; temporary 502/504 responses. | ReplicaSet restores desired state, but one replica is not highly available. |
| Temporarily stop PostgreSQL | Backend liveness 200, readiness 503; no ready backend endpoints. Nginx still served static files. | Liveness and readiness measure different conditions. |
| Restore PostgreSQL | Original PVC reused; database and backend became Ready without restarting backend. | Data and dependency recovery were verified. |

All tests took place on **one Minikube node**. They do not prove resilience to a node or machine failure.

To demonstrate manual backend scaling without modifying the YAML permanently:

```powershell
kubectl --context=minikube -n weather-dashboard scale deployment/backend --replicas=3
kubectl --context=minikube -n weather-dashboard rollout status deployment/backend
kubectl --context=minikube -n weather-dashboard get pods
kubectl --context=minikube -n weather-dashboard scale deployment/backend --replicas=1
```

**Always restore one replica when done.** Do not repeat database-outage tests as part of routine startup; those experiments intentionally interrupt the application.

## Troubleshooting

| Symptom | Check |
| --- | --- |
| Site stopped opening | Start (or restart) the frontend `port-forward` command. Pods may still be healthy. |
| Minikube not responding | Check Docker Desktop, `minikube status`, and `kubectl --context=minikube get nodes`. |
| `ImagePullBackOff` | Rebuild/load the image with `minikube image load` and check `minikube image ls`. |
| `CreateContainerConfigError` | Verify ConfigMaps and required Secret keys in `weather-dashboard`. |
| PostgreSQL PVC `Pending` | Check `kubectl get storageclass` and `kubectl -n weather-dashboard describe pvc data-postgres-0`. |
| Backend not Ready | Check PostgreSQL Pod and backend logs; readiness depends on database availability. |
| Weather data unavailable | Verify the OpenWeather key, subscription, and outbound connectivity. |

## Final state of the verified deployment

The frontend and backend Deployments each have one replica; PostgreSQL is a one-replica StatefulSet. All three are expected to be `Ready`, and `data-postgres-0` is expected to be `Bound`. Docker Compose is a separate deployment with its own PostgreSQL volume.

AWS deployment belongs to the **third** course submission and is not covered here.
