# Expense Tracker REST API

A small REST API to record and analyse personal expenses, built with **Python, Flask and SQLite**.
It supports full CRUD, filtering, pagination, input validation and a monthly summary,
and is covered by automated tests.

## Features
- Create, read, update (partial) and delete expenses
- Filter by `category` and `month`, with pagination (`page`, `per_page`)
- `/summary` endpoint: total spend and per-category breakdown (optionally for one month)
- Input validation with clear JSON error messages (400 / 404 / 405)
- Parameterised SQL queries (safe against SQL injection) and indexes on `date` and `category`
- 13 unit tests using Flask's test client

## Tech stack
Python 3, Flask, SQLite (`sqlite3`), `unittest`

## Setup
```bash
git clone <your-repo-url>
cd expense-tracker-api
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python app.py                    # runs on http://127.0.0.1:5000
```

## Run tests
```bash
python -m unittest discover -v
```

## API
| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/health` | Health check |
| POST | `/expenses` | Create an expense |
| GET | `/expenses` | List (query: `category`, `month=YYYY-MM`, `page`, `per_page`) |
| GET | `/expenses/<id>` | Get one expense |
| PATCH | `/expenses/<id>` | Update one or more fields |
| DELETE | `/expenses/<id>` | Delete an expense |
| GET | `/summary` | Totals and per-category breakdown (query: `month=YYYY-MM`) |

### Example
```bash
curl -X POST http://127.0.0.1:5000/expenses \
  -H "Content-Type: application/json" \
  -d '{"title":"Lunch","amount":120.5,"category":"Food","date":"2026-11-20"}'

curl "http://127.0.0.1:5000/summary?month=2026-11"
```

## Project structure
```
app.py            # app factory, routes, validation
tests/test_api.py # unit tests
requirements.txt
```

## Possible improvements
- User authentication (JWT)
- Docker image and CI with GitHub Actions
- Deploy on AWS (Lambda + API Gateway, or EC2)
