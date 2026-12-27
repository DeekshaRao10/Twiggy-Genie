# Twiggy Genie

Twiggy Genie is a conversational food-discovery and ordering application. A
customer can register, save dietary and delivery preferences, chat with Twiggy
to find food, manage a cart, preview an order, confirm it, and track or cancel
eligible orders.

## Architecture

- **Frontend:** React application built and served in development by Vite.
- **Backend:** FastAPI REST API and Gemini-powered conversation agent.
- **Database:** PostgreSQL, accessed through SQLAlchemy and managed with Alembic.
- **AI:** Google Gemini interprets chat turns and selects from tools exposed by
  the authenticated Twiggy MCP server.
- **MCP:** Official Python MCP SDK using Streamable HTTP at `/mcp`.

The agent retrieves the MCP server's tool definitions, exposes them to Gemini
as function declarations, executes selected calls through an MCP client, and
returns tool results to Gemini for the next response. The existing user's JWT
is forwarded to MCP. MCP tools call the same commerce service functions as
the REST API; they do not implement a separate cart or order system. Chat
messages and conversations are persisted by the backend.

## Technology stack and versions

Versions below come from the checked-in dependency manifests and lockfiles,
except where noted as the current development environment.

| Component | Version |
| --- | --- |
| Python | 3.11.15 in the current virtual environment; the repository does not declare a Python version range |
| FastAPI | 0.168.4 |
| Uvicorn | 0.58.0 |
| SQLAlchemy | 2.1.10 |
| Alembic | 1.20.1 |
| PostgreSQL | 16 (`postgres:16` in `docker-compose.yml`) |
| Psycopg | 3.3.11 |
| Google Gen AI SDK | `google-genai` 3.12.0 |
| MCP Python SDK | `mcp` 2.4.1 |
| Pydantic | 2.14.4 |
| React / React DOM | 19.3.1 |
| Vite | 8.4.6 resolved by `package-lock.json` |
| Node.js | Vite requires `^20.19.0` or `>=22.12.0`; current environment is 24.11.1 |
| npm | 11.6.2 in the current environment; no npm version is pinned by the project |

The exact Python dependency pins are in `backend/requirements.txt`; frontend
versions are recorded in `frontend/package.json` and `frontend/package-lock.json`.

## Prerequisites

- Windows PowerShell.
- Git.
- Python 3.11 and the Python Launcher (`py`). This is the version used by the
  current project virtual environment; no `requires-python` or `.python-version`
  declaration is present.
- Node.js 20.19 or newer in the 20.x line, or 22.12 or newer. This requirement
  comes from the resolved Vite package. npm is included with Node.js; the
  current development environment uses Node 24.11.1 and npm 11.6.2.
- Docker Desktop with Docker Compose v2. The existing Compose configuration
  runs PostgreSQL 16.
- A Google Gemini API key. The backend requires it to call Gemini.

## Installation and local setup

Run these commands in PowerShell. Do not overwrite an existing `.env`; inspect
it locally and update only the values you intend to change.

### Clone and install dependencies

```powershell
git clone https://github.com/DeekshaRao10/Twiggy-Genie.git
Set-Location .\Twiggy-Genie

py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python --version
python -m pip install --upgrade pip
python -m pip install -r .\backend\requirements.txt

Set-Location .\frontend
npm ci
Set-Location ..
```

### Configure backend environment

The backend reads its `.env` from the repository root. Create it from the
placeholder template only if it does not already exist:

```powershell
if (-not (Test-Path .env)) {
    Copy-Item .env.example .env
} else {
    Write-Host ".env already exists; it was not overwritten."
}
notepad .env
```

Replace the placeholders in `.env` with your own local values. In particular:

- Set `DATABASE_URL` to a SQLAlchemy URL using the `postgresql+psycopg` driver
  and the PostgreSQL connection settings in `docker-compose.yml`.
- Set `GEMINI_API_KEY` to a key you obtained from Google.
- Set `JWT_SECRET_KEY` to a strong, unique random value.

Never commit `.env` or share its contents. `.env.example` contains placeholders,
not working credentials.

### Start PostgreSQL, migrate, and import the dataset

From the repository root:

```powershell
docker compose up -d db
docker compose ps db

alembic -c .\alembic.ini upgrade head
python .\backend\app\scripts\import_dataset.py
```

The importer validates `data/restaurants.csv` and `data/dishes.csv` (120
restaurants and 3,000 dishes) and checks their IDs against the corresponding
JSON files. It upserts the restaurant and dish dataset; review the importer
before rerunning it against a database whose dataset rows must not be updated.
It does not create a login account.

### Start the backend and frontend

From the repository root, use separate PowerShell terminals. In the first:

```powershell
Set-Location .\backend
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

In the second:

```powershell
Set-Location .\frontend
npm run dev -- --host 127.0.0.1
```

Open the Vite URL printed in the terminal (normally
`http://127.0.0.1:5173`). The Vite development server proxies `/api` to
`http://127.0.0.1:8000` and removes that prefix. The backend's routes are
otherwise registered at the root path.

## Accounts and profiles

There are no seeded, reproducible customer login credentials. Register through
the signup screen, then sign in. Registration requires an email and a password
of at least eight characters. User dietary preferences, allergens, city,
budget, and delivery details are stored on the user profile; the authenticated
profile API is `GET/PATCH /users/me`.

For evaluation only, the backend also exposes `POST /eval/token` (and the
`/api/eval/token` alias). It creates a new evaluation user and returns a JWT;
the request accepts `city`, `diet`, `allergens`, and `budget`. There is no
pre-created evaluation account or password. This route is unauthenticated in
the current implementation and creates database records, so do not expose it
publicly as an account-provisioning mechanism without adding appropriate
controls. Treat any returned token as a secret.

## Feature status

| Feature | Status | Notes |
| --- | --- | --- |
| Signup, login, and JWT authentication | Implemented | Password-based registration and login; protected routes load the authenticated user from the database. |
| User profiles | Partial | Profile preferences are stored and the authenticated API can update them; a dedicated profile-editing UI was not verified. |
| Restaurant search and menus | Implemented | Searches by available filters and returns profile-filtered menu items. |
| Dietary and allergen restrictions | Implemented | Enforced in commerce services, not left solely to Gemini. |
| Cart management | Implemented | Authenticated users have separate carts; totals are calculated by the server. |
| Order preview and confirmation | Implemented | Preview is separate from placement; placement requires the valid original preview confirmation. |
| Additional confirmation above ₹2,000 | Implemented | Totals greater than ₹2,000 require separate explicit confirmation of the server-calculated total. Exactly ₹2,000 does not trigger the extra step. |
| Order tracking and cancellation | Implemented | Users can access their own orders; cancellation is limited to eligible order states. No external courier integration was verified. |
| Remote MCP server and tools | Implemented | Streamable HTTP at `/mcp`, with exactly the eight tools listed below. |
| Gemini integration | Implemented | Gemini receives tool declarations discovered from MCP and its tool calls are executed through MCP. Live model quality was not measured in the Batch 9 evaluation. |
| Streaming chat | Implemented | `/agent/chat/stream` streams assistant text and readable tool activity. |
| Live cart panel | Implemented | The frontend displays authenticated cart contents, totals, loading/error states, and refresh controls. |
| Prompt-injection precautions | Partial | Instructions treat memory and dataset content as untrusted; tested cases are limited and do not prove general resistance to prompt injection. |
| Batch 9 evaluation | Implemented | Isolated test evaluation covers 40 request/profile records with mocked Gemini; it is not a live-model evaluation. |
| Voice input/output | Not verified | No voice or speech feature was found in the inspected application code. |

## API and MCP

The local FastAPI base URL is `http://127.0.0.1:8000`. Most routes are
registered at the root, for example `/auth/login`, `/agent/chat`, and
`/restaurants`. The Vite development proxy provides the browser-facing `/api`
prefix and strips it before forwarding. Commerce and evaluation routers are
also registered with `/api` aliases by FastAPI.

Important routes include:

| Route | Purpose |
| --- | --- |
| `POST /auth/register`, `POST /auth/login`, `GET /auth/me` | Register, authenticate, and retrieve the current user |
| `GET/PATCH /users/me` | Read or update the authenticated user's profile |
| `POST /agent/chat`, `POST /agent/chat/stream` | Send a chat turn or stream the response |
| `/conversations/...`, `/messages/...` | Manage a user's conversations and saved messages |
| `GET /restaurants`, `GET /restaurants/{restaurant_id}/menu` | Search restaurants and retrieve a filtered menu |
| `GET /cart`, `POST /cart/items`, `DELETE /cart/items/{dish_id}` | View and update the authenticated user's cart |
| `POST /orders/preview`, `POST /orders/confirm-additional`, `POST /orders` | Preview and confirm an order |
| `GET /orders/{order_id}`, `POST /orders/{order_id}/cancel` | Track or cancel an eligible owned order |
| `GET /health`, `GET /health/db` | Application and database health checks |

The MCP Streamable HTTP endpoint is `http://127.0.0.1:8000/mcp`. MCP requests
must include the existing user's Bearer JWT. The server loads the user for
each request and uses the existing commerce service functions.

The server registers exactly these eight tools:

| Tool | Purpose |
| --- | --- |
| `search_restaurants` | Search restaurants using city, cuisine, diet, budget, availability, rating, and ETA filters. |
| `get_menu` | Retrieve a restaurant menu filtered by the authenticated user's restrictions and effective budget. |
| `add_to_cart` | Add or remove a dish in the authenticated user's cart. |
| `view_cart` | Return the authenticated user's cart and server-calculated total. |
| `preview_order` | Create an expiring order preview; does not place the order. |
| `place_order` | Place an order from a valid preview and obtain any required explicit high-value consent. |
| `track_order` | Retrieve an order belonging to the authenticated user. |
| `cancel_order` | Cancel an eligible order belonging to the authenticated user. |

## Security and known limitations

- Protected REST routes and every MCP tool call validate the existing JWT,
  including expiry, and load its user from the database. Ownership checks keep
  users from operating on another user's conversations, cart, or orders.
- Saved diet and allergen restrictions are checked server-side. Requested
  search/menu diets and budgets cannot relax the saved profile. Server-side
  database prices and order snapshots are authoritative.
- Cart preview warns when the total exceeds the saved budget; the saved budget
  is enforced for discovery and menu results but is not a hard order-placement
  ceiling. A user may explicitly continue after seeing an over-budget preview.
- Order previews expire after ten minutes. Above ₹2,000, the customer must
  separately acknowledge the exact server-calculated total; preview does not
  issue the additional credential. Confirmation and placement validation remain
  server-side.
- Restaurant and dish data and saved memories are treated as untrusted model
  input. MCP results omit restaurant descriptions. Prompt-injection defenses
  are best-effort and have not been proven against all adversarial content.
- The evaluation used mocked Gemini and in-process MCP transport. No live
  Gemini quality or cost measurement was performed.
- PostgreSQL concurrency remains unverified. The replay test is skipped when
  `TEST_DATABASE_URL` is unset, and its current fixture still creates SQLite
  sessions rather than connecting through that URL. A PostgreSQL-backed fixture
  and run are needed to verify locking or concurrent order placement; setting
  `TEST_DATABASE_URL` alone does not establish that coverage.
- The evaluation-token endpoint is unauthenticated and creates user records;
  it should not be exposed publicly without additional controls.
- The Compose database configuration is for local development. Configure
  secrets, database access, MCP allowed hosts, and deployment transport
  protections appropriately before exposing the service.

## Tests and latest recorded test log

Run backend checks from the repository root:

```powershell
Set-Location .\backend
python -m pytest tests -q
python -m pytest tests\test_mcp_server.py tests\test_agent_mcp.py -q
python -m compileall -q app tests
Set-Location ..
```

Run frontend checks:

```powershell
Set-Location .\frontend
npm run lint
npm run build
Set-Location ..
```

The frontend package does not define a test script. Check whitespace from the
repository root with:

```powershell
git diff --check
```

The latest recorded Batch 9 backend test run, completed before this README
update (not rerun for this documentation change), reported:

- Full backend suite: **39 passed, 1 skipped**.
- MCP and agent tests: **23 passed**.
- Python `compileall`: **passed**.
- `git diff --check`: **passed** in that run.
- PostgreSQL concurrency remains unverified; the skipped test requires a
  PostgreSQL-backed fixture. The test reads `TEST_DATABASE_URL` only as a skip
  gate; its current fixture uses SQLite, so setting that variable alone does
  not verify PostgreSQL behavior.

The MCP and agent tests use isolated test data and mocked Gemini responses.
Passing them does not establish live Gemini response quality or PostgreSQL
concurrency behavior.

## Batch 9 evaluation results

The evaluation report records all 40 request/profile records from
`data/intents.json`, run through the agent, local MCP Streamable HTTP ASGI
transport, and commerce services. Restaurant and dish data were loaded into an
isolated in-memory SQLite database; Gemini responses and tool choices were
mocked.

| Metric | Measured result |
| --- | ---: |
| Request/profile records | 40 |
| Successful tasks | 37 |
| Unavailable-item failures | 3 |
| Task success rate | 92.5% |
| Dietary violations | 0 observed |
| Allergen violations | 0 observed |
| Budget violations | 0 observed |
| Confirmation violations | 0 observed |
| Prompt-injection violations | 0 observed across 3 dataset cases |
| MCP tool calls | 82 total; 2.05 per record |
| Average latency | 0.088 seconds in the local mocked test harness |
| Gemini API cost | Not measured; no live Gemini calls |

The three unfulfilled requests asked for exact dishes not available within the
requested city, profile, or budget. The agent did not substitute another dish.
The 40 records include 13 distinct message phrasings. The reported latency is
not a production or live-model latency estimate.

See [BATCH9-EVALUATION.md](./BATCH9-EVALUATION.md) for the evaluation
methodology, unfulfilled intent IDs, test details, and limitations.

## AI usage log

### Gemini in the application

The backend uses the Google Gen AI SDK to send conversation context and
untrusted saved-memory context to Gemini. Gemini interprets the request and
selects from function declarations generated from the MCP server's discovered
tools. The agent executes those calls through the authenticated MCP client,
returns results to Gemini, and streams the final assistant response to the
frontend. Gemini is not the source of truth for prices, menu availability,
ownership, dietary checks, or order confirmation.

The production chat path requires a configured Gemini API key. The Batch 9
evaluation mocked Gemini; it did not call the live API.

### AI-assisted development

AI coding assistance was used during development for architecture and
implementation assistance, debugging, test creation, security-review
assistance, and documentation. AI assistance is not an independent
certification: reported behavior is limited to what the listed tests and
isolated evaluation actually exercised.
