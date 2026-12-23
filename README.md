# 📈 StockMind AI
### Multi-Agent Stock Research Analyst

StockMind AI is an AI-powered multi-agent stock research system that analyzes stocks using fundamental analysis, technical indicators, financial news, and risk assessment.

The system uses a LangGraph-based supervisor to coordinate four specialized research agents and generate a comprehensive stock research report.

## 🚀 Key Features

- Multi-agent stock research and analysis.
- Fundamental analysis of company financials.
- Technical analysis using historical stock prices and indicators.
- Financial news collection and sentiment analysis.
- Risk assessment using statistical risk metrics.
- LangGraph supervisor for agent coordination.
- AI-generated executive summaries and research reports.
- Weighted research scoring system out of 10.
- User registration and login with JWT authentication.
- PostgreSQL database integration.
- Personalized saved stocks and research history.
- PDF and Markdown report downloads.
- Invalid stock symbol validation.
- Agent retry handling and execution monitoring.

## 🏗️ System Architecture

The application follows a multi-agent architecture.

**User Input → FastAPI Backend → LangGraph Supervisor → Four Research Agents → Final Research Report → React Frontend**

### Four Specialized Agents

**1. Fundamental Analysis Agent**

Evaluates company financial health using:
- Market capitalization
- P/E and P/B ratios
- Earnings per share
- Return on Equity
- Profit margins
- Revenue and earnings growth
- Debt-to-equity ratio
- Cash flow and financial position

**2. Technical Analysis Agent**

Analyzes historical stock price movements using:
- SMA and EMA
- RSI
- MACD
- Bollinger Bands
- ADX
- Support and resistance
- Trend analysis
- Historical volatility

**3. News Analysis Agent**

Analyzes financial news using:
- News collection
- Company relevance filtering
- Positive, negative, and neutral sentiment
- News impact assessment
- Article importance scoring
- News source transparency

**4. Risk Analysis Agent**

Evaluates investment-related risks using:
- Annualized volatility
- Maximum drawdown
- Value at Risk (VaR)
- Conditional Value at Risk (CVaR)
- Sharpe ratio
- Downside deviation

## 🧠 LangGraph Supervisor

The supervisor coordinates all four research agents.

Its responsibilities include:
- Executing research agents.
- Handling agent failures and retries.
- Tracking execution time and status.
- Identifying missing data.
- Detecting conflicting findings.
- Calculating the weighted research score.
- Generating the final executive summary.

## 🛠️ Technology Stack

| Component | Technology |
|---|---|
| Frontend | React.js |
| Build Tool | Vite |
| Backend | Python, FastAPI |
| Multi-Agent Framework | LangGraph |
| Database | PostgreSQL |
| Stock Market Data | Yahoo Finance (yfinance) |
| Authentication | JWT |
| HTTP Client | Axios |
| Charts | Recharts |
| PDF Reports | jsPDF |
| Development Tools | VS Code, Git, GitHub |

## 📂 Project Structure

```text
Infosys-Stock-Research/
│
├── backend/
│   └── app/
│       ├── main.py
│       ├── models.py
│       ├── fundamental_agent.py
│       ├── technical_agent.py
│       ├── news_agent.py
│       ├── risk_agent.py
│       ├── supervisor_agent.py
│       └── charts/
│
├── frontend/
│   ├── src/
│   │   └── App.jsx
│   ├── package.json
│   └── package-lock.json
│
└── README.md
```

## ⚙️ Installation and Setup

### Prerequisites

- Python 3.12
- Node.js and npm
- PostgreSQL
- Git

### 1. Clone the Repository

```bash
git clone <YOUR_GITHUB_REPOSITORY_URL>
```

```bash
cd Infosys-Stock-Research
```

### 2. Backend Setup

Open a terminal:

```bash
cd backend
```

Create a virtual environment:

```bash
py -3.12 -m venv venv
```

Activate it on Windows PowerShell:

```powershell
.\venv\Scripts\Activate.ps1
```

Install the backend dependencies:

```bash
pip install -r requirements.txt
```

Configure the required database connection and authentication settings using your project's environment configuration.

Start the backend:

```bash
uvicorn app.main:app --reload
```

Backend API:

`http://127.0.0.1:8000`

API Documentation:

`http://127.0.0.1:8000/docs`

### 3. Frontend Setup

Open another terminal:

```bash
cd frontend
```

Install dependencies:

```bash
npm install
```

Start the frontend:

```bash
npm run dev
```

Frontend:

`http://localhost:5173`

## 📊 Research Report

The final research report includes:

- Company information
- Fundamental analysis
- Technical analysis
- News sentiment
- Risk assessment
- Executive summary
- Research score
- Agent execution status
- Missing data and conflicts
- Research methodology
- Disclaimer

The weighted research score is calculated on a scale of 10 using the four agents' findings.

## 🔐 Security Features

- User registration and authentication.
- JWT-based access control.
- User-specific saved stocks.
- User-specific research history.
- Protected API endpoints.

## 🎯 Project Objective

The main objective of StockMind AI is to simplify stock research by combining multiple specialized analytical agents into one integrated platform.

Instead of examining financial fundamentals, technical indicators, news, and risks separately, users can access a consolidated research report through a single application.

## ⚠️ Disclaimer

StockMind AI is developed for educational and research purposes.

The generated research assessments are based on retrieved financial data and rule-based analytical methods. They are not guaranteed predictions of future stock performance and should not be treated as financial advice.

## 👩‍💻 Development

Developed as part of the Infosys Springboard Virtual Internship project.

**Project:** Multi-Agent Stock Research Analyst  
**Name:** Somarouthu Devi Sathwika  
**Branch:** CSE