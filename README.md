# Cloud-Based Inventory Management

- **Course:** Cloud Computing (`M23BCS505B`), V Semester B.E. CSE (AI)
- **Student:** DURGA PRASAD (`4MH24CA015`)
- **Guide:** Dr. Raghavendra K., Assistant Professor, Dept. of CSE (AI), MIT Mysore
- **Academic Year:** 2026–27

## Overview

A zero-dependency, database-backed web application designed for deployment on an Ubuntu VM in OpenStack DevStack (or via Docker). It uses Python 3's standard library (`http.server`, `sqlite3`, `json`) and a responsive HTML5/CSS3/JavaScript dashboard to track stock levels, prevent negative inventory, trigger low-stock alerts, and persist all changes in SQLite (`data/inventory.db`).

## Project Structure

```text
cloud_inventory_4MH24CA015/
├── app.py                  # Python 3 REST API & static HTTP server
├── static/
│   └── index.html          # Single-page inventory dashboard
├── test_persistence.py     # Automated functional & restart-persistence test suite
├── run_ubuntu.sh           # Executable Ubuntu VM launch script
├── Dockerfile              # Container image definition
├── docker-compose.yml      # Docker Compose config with persistent ./data volume
└── README.md               # Setup and usage instructions
```

## Quick Start (Ubuntu VM / Local)

```bash
unzip cloud_inventory_4MH24CA015.zip && cd cloud_inventory_4MH24CA015
chmod +x run_ubuntu.sh
./run_ubuntu.sh
```

Or run directly with Python 3:

```bash
python3 app.py
```

Open `http://<VM_IP>:5000` (or `http://localhost:5000` locally) in your browser.

## Optional Docker Deployment

```bash
docker compose up -d --build
```

## Run Automated Verification Tests

```bash
python3 test_persistence.py
```

## REST API Endpoints

| Method & Path | Purpose |
| :--- | :--- |
| `GET /` | Serves `static/index.html` dashboard |
| `GET /api/health` | Cloud health check returning database path |
| `GET /api/products` | Lists all products, KPI summary, low-stock alerts, and recent logs |
| `POST /api/products` | Creates a new product record in SQLite (`201 Created` / `409 Conflict`) |
| `POST /api/products/<id>/stock` | Adds or removes stock; rejects negative stock (`200 OK` / `400 Bad Request`) |
| `POST /api/products/<id>/threshold` | Updates minimum stock threshold (`200 OK` / `400 Bad Request`) |
