# Energy Data API

[![CI](https://github.com/Rhythm02-byte/energy-api/actions/workflows/ci.yml/badge.svg)](https://github.com/Rhythm02-byte/energy-api/actions/workflows/ci.yml)

A REST API that receives and serves energy-meter readings from smart-home devices.

## Status

Slice 3: health check, create and list readings stored in PostgreSQL, bearer-token authentication, validation tests.

Slice 4: Docker image and Docker Compose with PostgreSQL. Slice 5: live dashboard at / (dark mode, Tailwind, Chart.js). GitHub Actions CI runs the tests and builds the image on every push.

## Set up PostgreSQL

Create two databases, one for running the app and one for tests:

```bash
createdb energy_dev
createdb energy_test
```

The app reads `DATABASE_URL` (default `postgresql://localhost/energy_dev`).
Tests read `TEST_DATABASE_URL` (default `postgresql://localhost/energy_test`) and empty the table before each test, so never point it at real data.

## Run with Docker

Starts PostgreSQL and the API together:

```bash
API_TOKEN=change-me docker compose up --build
```

The API is at http://127.0.0.1:8000, with the dashboard at the same address. The database data persists in the `pgdata` volume.
Stop with `docker compose down`, or `docker compose down -v` to also delete the data.

## Authentication

The readings endpoints need `Authorization: Bearer <token>`. The server reads the token from `API_TOKEN`. If `API_TOKEN` is not set, every readings request is refused.
`/health` and `/grid` stay open.

Tests set their own token, so you don't need one to run them.

## Run locally

```bash
python3 -m venv .venv
./.venv/bin/pip install -r requirements.txt
API_TOKEN=change-me ./.venv/bin/uvicorn app.main:app --reload
```

The table is created on startup if it does not exist.

Interactive docs: http://127.0.0.1:8000/docs

## Test

```bash
./.venv/bin/python -m pytest -q
```

## Simulate a smart meter

`scripts/simulate_meter.py` sends realistic readings for two devices (`home-main` and `fridge`), like a real smart meter. It first replays the last few hours quickly so the dashboard fills up, then sends one reading per device every 15 minutes. Values follow a winter day in a 2-3 person flat: low at night, with the peak in the evening.

```bash
# Against the local server
API_TOKEN=change-me python3 scripts/simulate_meter.py

# Against the deployed site
API_TOKEN=<your token> python3 scripts/simulate_meter.py --url https://energy-api.vercel.app
```

Options: `--hours 6` (how much history to replay), `--delay 1` (seconds between replayed readings), `--once` (stop after the replay). Stop with Ctrl+C. It needs only the standard library.

## Endpoints

| Method | Path | Description |
| --- | --- | --- |
| GET | `/` | Live dashboard (HTML). Enter your token in the page |
| GET | `/health` | Health check |
| GET | `/grid` | Germany's live power mix from [Energy-Charts](https://api.energy-charts.info/) (Fraunhofer ISE): renewable share, demand, and generation by source. Public API, no key; cached for 5 minutes |
| POST | `/readings` | Store a reading (`device_id`, `kwh` ≥ 0, `timestamp`). Token required |
| GET | `/readings` | List all stored readings. Token required |

## How this was built

Built with Claude Code as an AI pair programmer. I planned the slices, chose the stack, reviewed the code, and ran the tests and the server myself.
