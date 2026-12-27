# 🌿 Twiggy Genie

### AI-Powered Conversational Food Discovery & Ordering

Twiggy Genie is an AI-powered food ordering assistant that makes discovering restaurants and ordering food effortless through natural-language conversations.

Users can explore restaurants, discover dishes, manage their carts, place orders, and track deliveries while the assistant respects their dietary preferences, allergies, and budget.

---

## ✨ Features

- **AI-Powered Chat:** Interact naturally with a Gemini-powered food assistant.
- **Restaurant Discovery:** Search restaurants by city, cuisine, ratings, and preferences.
- **Smart Menu Filtering:** Find dishes based on dietary requirements, allergens, and budget.
- **Cart Management:** Add, remove, and review items through conversational commands.
- **Order Preview:** Review order details and totals before placing an order.
- **Secure Order Confirmation:** Explicit confirmation for orders, with additional acknowledgement for orders above ₹2,000.
- **Order Tracking:** Track and cancel eligible orders.
- **Streaming Responses:** Receive live chat responses and readable tool activity.
- **MCP Integration:** Eight authenticated tools connect the AI assistant to commerce operations.
- **User Authentication:** JWT-based authentication and individual user data.

---

## 🛠️ Technology Stack

| Component | Technology |
|---|---|
| Frontend | React, Vite |
| Backend | Python, FastAPI |
| Database | PostgreSQL |
| ORM | SQLAlchemy |
| Migrations | Alembic |
| Authentication | JWT |
| AI Model | Google Gemini |
| AI Tool Integration | Official Python MCP SDK |
| Communication | Streamable HTTP |

---

## 🏗️ Architecture

```text
             User
              |
              v
       React + Vite UI
              |
              v
        FastAPI Backend
              |
              v
          Gemini AI
              |
              v
       Remote MCP Server
          /       \
         v         v
    JWT Auth   MCP Tools
                  |
                  v
          Commerce Services
                  |
                  v
              PostgreSQL
```

The application uses shared commerce services for REST and MCP operations, keeping business logic consistent across both interfaces.

---

## 🚀 Getting Started

### Prerequisites

- Python 3.11
- Node.js 20.19+ or 22.12+
- npm
- Docker Desktop
- Git
- Google Gemini API key

### 1. Clone the repository

```powershell
git clone https://github.com/DeekshaRao10/Twiggy-Genie.git
cd Twiggy-Genie
```

### 2. Set up the backend

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r .\backend\requirements.txt
```

### 3. Set up the frontend

```powershell
cd frontend
npm ci
cd ..
```

### 4. Configure environment variables

```powershell
Copy-Item .env.example .env
notepad .env
```

Configure the required variables:

| Variable | Description |
|---|---|
| `DATABASE_URL` | PostgreSQL connection string |
| `GEMINI_API_KEY` | Google Gemini API key |
| `JWT_SECRET_KEY` | Secret used for JWT signing |

Additional configuration options are documented in `.env.example`.

### 5. Start PostgreSQL

```powershell
docker compose up -d db
```

### 6. Apply migrations and import the dataset

```powershell
alembic -c .\alembic.ini upgrade head
python .\backend\app\scripts\import_dataset.py
```

The application dataset contains:

- 120 restaurants
- 3,000 dishes
- Six supported Indian cities

### 7. Run the backend

Open a terminal:

```powershell
cd backend
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

### 8. Run the frontend

Open another terminal:

```powershell
cd frontend
npm run dev
```

Open the application at:

**http://127.0.0.1:5173**

---

## 🔌 MCP Integration

Twiggy Genie exposes an authenticated Streamable HTTP MCP server at:

```text
/mcp
```

### Available MCP Tools

| Tool | Description |
|---|---|
| `search_restaurants` | Discover restaurants |
| `get_menu` | Retrieve suitable menu items |
| `add_to_cart` | Modify the shopping cart |
| `view_cart` | View cart details |
| `preview_order` | Generate an order preview |
| `place_order` | Place a confirmed order |
| `track_order` | Retrieve order status |
| `cancel_order` | Cancel an eligible order |

MCP operations use JWT authentication and the same commerce services as the REST API.

---

## 🧪 Testing

Run backend tests:

```powershell
cd backend
python -m pytest tests -q
```

Run Python compilation checks:

```powershell
python -m compileall -q app tests
```

Run frontend checks:

```powershell
cd ..\frontend
npm run lint
npm run build
```

### Recorded Test Results

| Test | Result |
|---|---:|
| Backend tests | 39 passed, 1 skipped |
| MCP and agent tests | 23 passed |
| Python compilation | Passed |
| Frontend lint | Passed |
| Frontend production build | Passed |

---

## 📊 AI Evaluation

Batch 9 evaluated 40 request/profile records from the project intent dataset.

| Metric | Result |
|---|---:|
| Successful tasks | 37/40 |
| Task success rate | **92.5%** |
| MCP tool calls | 82 |
| Average tool calls per record | 2.05 |
| Average evaluation latency | 0.088 seconds |
| Observed dietary violations | 0 |
| Observed allergen violations | 0 |
| Observed budget violations | 0 |
| Observed confirmation violations | 0 |
| Observed prompt-injection violations | 0 |

Evaluation was performed using mocked Gemini responses and an isolated SQLite database.

Detailed results are available in `BATCH9-EVALUATION.md`.

---

## 🔐 Security

- JWT-based authentication.
- User-specific data and order ownership.
- Server-side dietary and allergen validation.
- Server-side pricing and order calculations.
- Expiring order confirmation credentials.
- Explicit confirmation for order placement.
- Additional acknowledgement for orders above ₹2,000.
- Restaurant descriptions treated as untrusted data.

---

## 🤖 AI Usage

Google Gemini powers the conversational assistant.

It is responsible for:
- Understanding natural-language food requests.
- Selecting appropriate MCP tools.
- Processing tool results.
- Generating conversational responses.

Commerce validation, authentication, pricing, and order confirmation are handled by the backend.

AI coding assistance was also used during development for architecture planning, implementation, debugging, testing, and documentation.

---

## 📁 Project Structure

```text
Twiggy-Genie/
│
├── backend/
│   ├── app/
│   │   ├── agent/
│   │   ├── api/
│   │   ├── core/
│   │   ├── db/
│   │   ├── mcp/
│   │   └── services/
│   ├── tests/
│   └── requirements.txt
│
├── frontend/
│   └── src/
│
├── data/
│   ├── restaurants.csv
│   ├── dishes.csv
│   └── intents.json
│
├── BATCH9-EVALUATION.md
├── ARCHITECTURE.md
├── .env.example
└── README.md
```

---

## 👩‍💻 Author

**Deeksha Rao**

GitHub: [DeekshaRao10](https://github.com/DeekshaRao10)

---

*Twiggy Genie — Your intelligent companion for smarter food ordering.* 🌿
