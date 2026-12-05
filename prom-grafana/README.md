# 🚀 Universal Auto-Monitoring Platform — Prometheus + Grafana Core (`v4.1.0`)

A focused, safe **Prometheus + Grafana** auto-monitoring hub:
1. **Automate**: runs `prom/prometheus:v3.5.0` + `grafana/grafana:12.2.0` via `docker-compose.yml`.
2. **Detect**: identifies languages, frameworks, databases, and app ports (with `.monitoring.yml` overrides and confidence scoring).
3. **Inject (Opt-in)**: safely attaches unified `app_http_*` metrics to Flask, FastAPI, or Express (`--inject`) with AST validation and marker-only `--revert` (zero fake series).
4. **Create & Verify**: registers Prometheus File-SD targets (`targets/*.json`), alert rules (`projects/rules/*.yml`), provisioned Grafana dashboards (`$project` & `$environment`), and verifies real `/metrics` readiness.

## Quick Copy-Paste (From Project Root)

```bash
cp -n prom-grafana/.env.example prom-grafana/.env 2>/dev/null || true
docker compose -f prom-grafana/docker-compose.yml up -d
python3 prom-grafana/monitoring_cli.py project scan
python3 prom-grafana/monitoring_cli.py project apply --auto --allow-pending --overwrite --reload
python3 prom-grafana/monitoring_cli.py project verify
```

To opt-in to safe source injection on Flask/FastAPI/Express, add `--inject` (and `--rebuild-app` for Docker Compose apps) to `project apply`.
