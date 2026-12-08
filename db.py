import json
import os
import sqlite3
from datetime import datetime, timezone
from werkzeug.security import generate_password_hash

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "marketmate.db")


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def get_db() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db() -> None:
    conn = get_db()
    cur = conn.cursor()
    cur.executescript(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            onboarded INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS business_profiles (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL UNIQUE,
            business_name TEXT NOT NULL,
            category TEXT NOT NULL,
            description TEXT NOT NULL,
            products_json TEXT NOT NULL DEFAULT '[]',
            location TEXT NOT NULL DEFAULT '',
            target_audience TEXT NOT NULL DEFAULT '',
            brand_tone TEXT NOT NULL DEFAULT 'Warm & Friendly',
            updated_at TEXT NOT NULL,
            FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS campaigns (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            title TEXT NOT NULL,
            objective TEXT NOT NULL,
            target_audience TEXT NOT NULL,
            budget REAL NOT NULL DEFAULT 0,
            duration TEXT NOT NULL,
            platform TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'Active',
            strategy_json TEXT NOT NULL DEFAULT '[]',
            impressions INTEGER NOT NULL DEFAULT 0,
            clicks INTEGER NOT NULL DEFAULT 0,
            engagement_rate REAL NOT NULL DEFAULT 0,
            conversions INTEGER NOT NULL DEFAULT 0,
            estimated_sales REAL NOT NULL DEFAULT 0,
            is_demo_metrics INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL,
            FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS generated_contents (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            content_type TEXT NOT NULL,
            platform TEXT NOT NULL,
            tone TEXT NOT NULL,
            language TEXT NOT NULL,
            topic TEXT NOT NULL,
            result_json TEXT NOT NULL,
            created_at TEXT NOT NULL,
            FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS coach_messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            role TEXT NOT NULL,
            message TEXT NOT NULL,
            suggestions_json TEXT NOT NULL DEFAULT '{}',
            created_at TEXT NOT NULL,
            FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
        );
        """
    )
    conn.commit()
    conn.close()


DEMO_PRODUCTS = [
    {"name": "Artisan Country Sourdough Loaf", "price": 8.50, "highlight": "24-hour cold-fermented crust"},
    {"name": "Butter Croissant Box (6-pack)", "price": 21.00, "highlight": "French cultured butter layers"},
    {"name": "Cardamom Morning Bun", "price": 5.25, "highlight": "Warm spiced citrus sugar glaze"},
    {"name": "Seasonal Berry Galette", "price": 16.00, "highlight": "Local organic berries & flaky pastry"},
    {"name": "Morning Pastry & Latte Combo", "price": 11.50, "highlight": "Best-selling commuter bundle"},
]

DEMO_CAMPAIGNS = [
    {
        "title": "Weekend Croissant Box Pre-Order",
        "objective": "Increase Weekend Pre-Orders",
        "target_audience": "Families & Weekend Hosts",
        "budget": 180.0,
        "duration": "14 days",
        "platform": "Instagram",
        "status": "Active",
        "strategy": [
            "Post 15-second flaky cross-section Reels every Friday at 8:00 AM.",
            "Offer a $3 early-bird discount for Saturday boxes reserved before Thursday 6 PM.",
            "Run geo-targeted Instagram Stories within a 5-mile radius of the bakery.",
            "Include a QR pre-order card inside every weekday coffee cup sleeve.",
        ],
        "impressions": 14800,
        "clicks": 740,
        "engagement_rate": 5.8,
        "conversions": 86,
        "estimated_sales": 1806.0,
    },
    {
        "title": "Afternoon Study & Pastry Pass",
        "objective": "Boost Weekday Foot Traffic (2–5 PM)",
        "target_audience": "Students & Remote Workers",
        "budget": 95.0,
        "duration": "21 days",
        "platform": "Instagram & Local Flyers",
        "status": "Active",
        "strategy": [
            "Promote a $9.50 Cardamom Bun + Drip Coffee combo between 2 PM and 5 PM.",
            "Partner with two nearby campus study clubs for a 15% student ID perk.",
            "Highlight free fast Wi-Fi and quiet window seating in carousel posts.",
        ],
        "impressions": 9400,
        "clicks": 410,
        "engagement_rate": 4.4,
        "conversions": 64,
        "estimated_sales": 736.0,
    },
    {
        "title": "Office Friday Morning Treat Drop",
        "objective": "Acquire Local B2B Catering Orders",
        "target_audience": "Working Professionals & Team Leads",
        "budget": 220.0,
        "duration": "30 days",
        "platform": "Facebook & Email",
        "status": "Active",
        "strategy": [
            "Target local office managers with a 12-pastry Executive Box ($39) pitch.",
            "Deliver complimentary mini-tasting boxes to 5 nearby clinics and studios.",
            "Add one-click recurring Friday invoice ordering for repeat teams.",
        ],
        "impressions": 11200,
        "clicks": 380,
        "engagement_rate": 3.2,
        "conversions": 28,
        "estimated_sales": 1490.0,
    },
    {
        "title": "Fresh Sourdough SMS Alert Club",
        "objective": "Build Repeat Neighborhood Loyalty",
        "target_audience": "Local Walk-in Customers",
        "budget": 60.0,
        "duration": "30 days",
        "platform": "WhatsApp & In-Store",
        "status": "Paused",
        "strategy": [
            "Send a 4:00 PM 'Warm Loaves Out of the Oven' alert twice weekly.",
            "Reward every 6th loaf with a free cultured butter & sea salt jar.",
        ],
        "impressions": 5600,
        "clicks": 335,
        "engagement_rate": 6.9,
        "conversions": 72,
        "estimated_sales": 612.0,
    },
]


def seed_user_demo_workspace(conn: sqlite3.Connection, user_id: int) -> None:
    now = utc_now()
    conn.execute(
        """
        INSERT INTO business_profiles (
            user_id, business_name, category, description,
            products_json, location, target_audience, brand_tone, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(user_id) DO UPDATE SET
            business_name=excluded.business_name,
            category=excluded.category,
            description=excluded.description,
            products_json=excluded.products_json,
            location=excluded.location,
            target_audience=excluded.target_audience,
            brand_tone=excluded.brand_tone,
            updated_at=excluded.updated_at
        """,
        (
            user_id,
            "Crumb & Crust Artisan Bakery",
            "Artisan Bakery & Café",
            (
                "Neighborhood micro-bakery crafting slow-fermented sourdough, "
                "laminated French pastries, seasonal fruit galettes, and specialty espresso pairings."
            ),
            json.dumps(DEMO_PRODUCTS),
            "Portland, OR",
            "Local families, morning commuters, university students, and weekend brunch lovers",
            "Warm & Cozy",
            now,
        ),
    )

    conn.execute("DELETE FROM campaigns WHERE user_id = ?", (user_id,))
    for camp in DEMO_CAMPAIGNS:
        conn.execute(
            """
            INSERT INTO campaigns (
                user_id, title, objective, target_audience, budget, duration,
                platform, status, strategy_json, impressions, clicks,
                engagement_rate, conversions, estimated_sales, is_demo_metrics, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?)
            """,
            (
                user_id,
                camp["title"],
                camp["objective"],
                camp["target_audience"],
                camp["budget"],
                camp["duration"],
                camp["platform"],
                camp["status"],
                json.dumps(camp["strategy"]),
                camp["impressions"],
                camp["clicks"],
                camp["engagement_rate"],
                camp["conversions"],
                camp["estimated_sales"],
                now,
            ),
        )

    conn.execute("DELETE FROM generated_contents WHERE user_id = ?", (user_id,))
    sample_content = {
        "items": [
            {
                "title": "Golden Morning Layer Hook",
                "copy": (
                    "24 hours of slow fermentation, 27 delicate butter layers, and one unforgettable "
                    "first bite. Swing by Crumb & Crust Artisan Bakery before 10 AM for warm croissants "
                    "straight off the rack!"
                ),
                "cta": "Tap the link in bio to reserve your 6-pack weekend box.",
                "hashtags": ["#PortlandBakery", "#ArtisanCroissant", "#CrumbAndCrust", "#FreshBakedDaily", "#SupportLocalPDX"],
            }
        ]
    }
    conn.execute(
        """
        INSERT INTO generated_contents (
            user_id, content_type, platform, tone, language, topic, result_json, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            user_id,
            "Social Caption",
            "Instagram",
            "Warm & Cozy",
            "English",
            "Butter Croissant Box (6-pack)",
            json.dumps(sample_content),
            now,
        ),
    )

    conn.execute("DELETE FROM coach_messages WHERE user_id = ?", (user_id,))
    welcome_advice = {
        "diagnosis": "Your morning pastry sales are strong, while afternoon foot traffic (2–5 PM) has the biggest upside.",
        "steps": [
            "Bundle Cardamom Morning Buns with afternoon iced lattes at $10.95 to capture campus & remote-work traffic.",
            "Repurpose Friday morning baking Reels into Stories with a 1-tap weekend box pre-order poll.",
            "Introduce a 'Warm Loaf 4 PM' neighborhood alert for commuters heading home.",
        ],
        "quick_copy": "Midday slump? Swap your desk for warm cardamom buns + a fresh pour-over until 5 PM at Crumb & Crust.",
        "metric_to_watch": "Afternoon Combo Redemptions & Story Poll Taps",
    }
    conn.execute(
        """
        INSERT INTO coach_messages (user_id, role, message, suggestions_json, created_at)
        VALUES (?, 'assistant', ?, ?, ?)
        """,
        (
            user_id,
            "Welcome to MarketMate Coach! I've reviewed Crumb & Crust Artisan Bakery's profile and active campaigns. Ask me any marketing challenge below.",
            json.dumps(welcome_advice),
            now,
        ),
    )


def ensure_demo_seed() -> None:
    conn = get_db()
    row = conn.execute("SELECT id FROM users WHERE email = ?", ("demo@marketmate.ai",)).fetchone()
    if row is None:
        now = utc_now()
        cur = conn.execute(
            """
            INSERT INTO users (name, email, password_hash, onboarded, created_at)
            VALUES (?, ?, ?, 1, ?)
            """,
            ("Maya Lin", "demo@marketmate.ai", generate_password_hash("bakery2026"), now),
        )
        demo_user_id = cur.lastrowid
        seed_user_demo_workspace(conn, demo_user_id)
        conn.commit()
    conn.close()
