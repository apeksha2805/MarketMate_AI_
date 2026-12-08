# MarketMate AI — Smart Marketing Assistant for Small Businesses

A Dribbble-inspired dark SaaS dashboard built with **Python Flask, SQLite, Vanilla JS, Chart.js, and the Google Gemini API** (with an automatic Smart Demo Mode when no API key is configured).

## Features
1. **Login & 3-Step Business Onboarding** — Account sign-up/login plus 1-click access to the pre-seeded **Crumb & Crust Artisan Bakery** demo workspace.
2. **Business Profile Management** — Store business info, brand tone, location, target audience, and product catalog with prices in SQLite.
3. **AI Content Studio** — Generate 3 variants of Instagram/Facebook captions, hashtags, product descriptions, and promotional ads with tone & multi-language selection.
4. **Smart Campaign Planner** — Create campaigns with objectives, budgets, duration, and AI-recommended marketing tactics.
5. **Audience Insights (Customer Segmentation)** — Tailored breakdown for Students, Families, Working Professionals, and Local Walk-in Customers.
6. **Smart Offers** — Margin-safe combo deals, promo codes, and discounts based on your actual products and prices.
7. **Analytics & AI Campaign Improvements** — Interactive Chart.js charts (Clearly labeled Demo Performance Data) paired with an AI campaign audit.
8. **AI Marketing Coach** — Conversational advisor where owners describe real marketing challenges and get step-by-step action plans.

## Setup & Run Instructions

### 1. Create a virtual environment & install dependencies
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 2. (Optional) Configure Gemini API Key
Copy `.env.example` to `.env` and add your free key from Google AI Studio:
```env
GEMINI_API_KEY=your_key_here
FLASK_SECRET_KEY=replace-with-a-random-string
```
> If `GEMINI_API_KEY` is left empty, MarketMate AI automatically runs in **Smart Demo Mode** and generates realistic business-tailored sample outputs.

### 3. Start the Application
```powershell
python app.py
```
Then open **http://127.0.0.1:5000** in your browser.
- Click **"Enter Demo Bakery Workspace"** on the login screen (or sign in with `demo@marketmate.ai` / `bakery2026`).
