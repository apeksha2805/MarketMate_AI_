import json
import os
import secrets
import uuid
from functools import wraps
from typing import Any, Dict, List

from dotenv import load_dotenv
from flask import (
    Flask,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash

import ai_service
import db

load_dotenv()

app = Flask(__name__)
app.secret_key = os.environ.get("FLASK_SECRET_KEY") or secrets.token_hex(32)
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
)

db.init_db()
db.ensure_demo_seed()


def login_required_page(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not session.get("user_id"):
            return redirect(url_for("login_page"))
        return fn(*args, **kwargs)

    return wrapper


def login_required_api(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not session.get("user_id"):
            return jsonify({"error": "Authentication required."}), 401
        return fn(*args, **kwargs)

    return wrapper


def _current_user(conn) -> Dict[str, Any] | None:
    uid = session.get("user_id")
    if not uid:
        return None
    row = conn.execute(
        "SELECT id, name, email, onboarded, created_at FROM users WHERE id = ?",
        (uid,),
    ).fetchone()
    return dict(row) if row else None


def _get_profile(conn, user_id: int) -> Dict[str, Any]:
    row = conn.execute(
        "SELECT * FROM business_profiles WHERE user_id = ?", (user_id,)
    ).fetchone()
    if not row:
        return {
            "business_name": "",
            "category": "",
            "description": "",
            "products": [],
            "location": "",
            "target_audience": "",
            "brand_tone": "Warm & Cozy",
            "updated_at": "",
        }
    data = dict(row)
    try:
        data["products"] = json.loads(data.pop("products_json") or "[]")
    except Exception:
        data["products"] = []
    return data


def _get_campaigns(conn, user_id: int) -> List[Dict[str, Any]]:
    rows = conn.execute(
        "SELECT * FROM campaigns WHERE user_id = ? ORDER BY id DESC", (user_id,)
    ).fetchall()
    result = []
    for r in rows:
        item = dict(r)
        try:
            item["strategy"] = json.loads(item.pop("strategy_json") or "[]")
        except Exception:
            item["strategy"] = []
        result.append(item)
    return result


def _validate_products(raw_products: Any) -> List[Dict[str, Any]]:
    if not isinstance(raw_products, list):
        return []
    cleaned = []
    for p in raw_products[:25]:
        if not isinstance(p, dict):
            continue
        name = str(p.get("name", "")).strip()[:120]
        if not name:
            continue
        try:
            price = round(max(float(p.get("price", 0) or 0), 0.0), 2)
        except (TypeError, ValueError):
            price = 0.0
        highlight = str(p.get("highlight", "")).strip()[:160]
        image_url = str(p.get("image_url", "")).strip()[:300]
        if image_url and not image_url.startswith("/static/"):
            image_url = ""
        item = {"name": name, "price": price, "highlight": highlight}
        if image_url:
            item["image_url"] = image_url
        cleaned.append(item)
    return cleaned


def _build_demo_timeseries(campaigns: List[Dict[str, Any]]) -> Dict[str, Any]:
    labels = [
        "Day 1", "Day 2", "Day 3", "Day 4", "Day 5", "Day 6", "Day 7",
        "Day 8", "Day 9", "Day 10", "Day 11", "Day 12", "Day 13", "Day 14",
    ]
    weights = [0.052, 0.058, 0.061, 0.064, 0.072, 0.088, 0.084, 0.062, 0.066, 0.071, 0.075, 0.081, 0.086, 0.080]
    total_imp = sum(c.get("impressions", 0) for c in campaigns) or 12000
    total_clicks = sum(c.get("clicks", 0) for c in campaigns) or 540
    total_sales = sum(c.get("estimated_sales", 0) for c in campaigns) or 1400.0

    impressions_series = [round(total_imp * w) for w in weights]
    clicks_series = [round(total_clicks * w) for w in weights]
    sales_series = [round(total_sales * w, 2) for w in weights]
    return {
        "labels": labels,
        "impressions": impressions_series,
        "clicks": clicks_series,
        "sales": sales_series,
    }


# ---------------------------------------------------------------------------
# Page Routes
# ---------------------------------------------------------------------------

@app.route("/login")
def login_page():
    if session.get("user_id"):
        return redirect(url_for("dashboard_page"))
    return render_template("login.html")


@app.route("/onboarding")
@login_required_page
def onboarding_page():
    conn = db.get_db()
    user = _current_user(conn)
    profile = _get_profile(conn, user["id"]) if user else {}
    conn.close()
    if not user:
        session.clear()
        return redirect(url_for("login_page"))
    return render_template("onboarding.html", user=user, profile=profile)


@app.route("/")
@login_required_page
def dashboard_page():
    conn = db.get_db()
    user = _current_user(conn)
    conn.close()
    if not user:
        session.clear()
        return redirect(url_for("login_page"))
    if not user["onboarded"]:
        return redirect(url_for("onboarding_page"))
    return render_template("dashboard.html", user=user)


# ---------------------------------------------------------------------------
# Auth APIs
# ---------------------------------------------------------------------------

@app.route("/api/auth/login", methods=["POST"])
def api_login():
    data = request.get_json(silent=True) or {}
    email = str(data.get("email", "")).strip().lower()
    password = str(data.get("password", ""))

    if not email or not password:
        return jsonify({"error": "Please enter both email and password."}), 400

    conn = db.get_db()
    row = conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
    conn.close()
    if not row or not check_password_hash(row["password_hash"], password):
        return jsonify({"error": "Invalid email or password."}), 401

    session["user_id"] = row["id"]
    redirect_to = url_for("dashboard_page") if row["onboarded"] else url_for("onboarding_page")
    return jsonify({"ok": True, "redirect": redirect_to})


@app.route("/api/auth/register", methods=["POST"])
def api_register():
    data = request.get_json(silent=True) or {}
    name = str(data.get("name", "")).strip()[:80]
    email = str(data.get("email", "")).strip().lower()[:120]
    password = str(data.get("password", ""))

    if len(name) < 2:
        return jsonify({"error": "Please enter your full name (at least 2 characters)."}), 400
    if "@" not in email or "." not in email:
        return jsonify({"error": "Please enter a valid email address."}), 400
    if len(password) < 6:
        return jsonify({"error": "Password must be at least 6 characters long."}), 400

    conn = db.get_db()
    existing = conn.execute("SELECT id FROM users WHERE email = ?", (email,)).fetchone()
    if existing:
        conn.close()
        return jsonify({"error": "An account with that email already exists."}), 409

    now = db.utc_now()
    cur = conn.execute(
        "INSERT INTO users (name, email, password_hash, onboarded, created_at) VALUES (?, ?, ?, 0, ?)",
        (name, email, generate_password_hash(password), now),
    )
    user_id = cur.lastrowid
    conn.commit()
    conn.close()

    session["user_id"] = user_id
    return jsonify({"ok": True, "redirect": url_for("onboarding_page")}), 201


@app.route("/api/auth/demo", methods=["POST"])
def api_demo_login():
    db.ensure_demo_seed()
    conn = db.get_db()
    row = conn.execute("SELECT id FROM users WHERE email = ?", ("demo@marketmate.ai",)).fetchone()
    conn.close()
    if not row:
        return jsonify({"error": "Demo workspace unavailable."}), 500
    session["user_id"] = row["id"]
    return jsonify({"ok": True, "redirect": url_for("dashboard_page")})


@app.route("/api/auth/logout", methods=["POST"])
def api_logout():
    session.clear()
    return jsonify({"ok": True, "redirect": url_for("login_page")})


# ---------------------------------------------------------------------------
# Onboarding & Bootstrap
# ---------------------------------------------------------------------------

@app.route("/api/onboarding", methods=["POST"])
@login_required_api
def api_onboarding():
    data = request.get_json(silent=True) or {}
    business_name = str(data.get("business_name", "")).strip()[:120]
    category = str(data.get("category", "")).strip()[:80]
    description = str(data.get("description", "")).strip()[:800]
    location = str(data.get("location", "")).strip()[:120]
    target_audience = str(data.get("target_audience", "")).strip()[:240]
    brand_tone = str(data.get("brand_tone", "Warm & Cozy")).strip()[:60]
    products = _validate_products(data.get("products"))

    if not business_name or not category:
        return jsonify({"error": "Business name and category are required."}), 400

    uid = session["user_id"]
    now = db.utc_now()
    conn = db.get_db()
    conn.execute(
        """
        INSERT INTO business_profiles (
            user_id, business_name, category, description, products_json,
            location, target_audience, brand_tone, updated_at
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
            uid,
            business_name,
            category,
            description or f"{business_name} is a local {category} serving {location or 'our community'}.",
            json.dumps(products),
            location,
            target_audience or "Local customers and families",
            brand_tone,
            now,
        ),
    )
    conn.execute("UPDATE users SET onboarded = 1 WHERE id = ?", (uid,))

    # Seed a starter welcome coach message & campaign if user has none yet
    camp_count = conn.execute("SELECT COUNT(*) FROM campaigns WHERE user_id = ?", (uid,)).fetchone()[0]
    if camp_count == 0:
        starter_strategy = ai_service.generate_campaign_strategy(
            {
                "business_name": business_name,
                "category": category,
                "location": location,
                "products": products,
                "target_audience": target_audience,
                "brand_tone": brand_tone,
            },
            f"{business_name} Launch Spotlight",
            "Increase Local Awareness & First Orders",
            target_audience or "Local Customers",
            100.0,
            "14 days",
            "Instagram",
        )["strategies"]
        conn.execute(
            """
            INSERT INTO campaigns (
                user_id, title, objective, target_audience, budget, duration,
                platform, status, strategy_json, impressions, clicks,
                engagement_rate, conversions, estimated_sales, is_demo_metrics, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, 'Active', ?, 4200, 195, 4.6, 24, 540.0, 1, ?)
            """,
            (
                uid,
                f"{business_name} Launch Spotlight",
                "Increase Local Awareness & First Orders",
                target_audience or "Local Customers",
                100.0,
                "14 days",
                "Instagram",
                json.dumps(starter_strategy),
                now,
            ),
        )
    conn.commit()
    conn.close()
    return jsonify({"ok": True, "redirect": url_for("dashboard_page")})


@app.route("/api/bootstrap", methods=["GET"])
@login_required_api
def api_bootstrap():
    conn = db.get_db()
    uid = session["user_id"]
    user = _current_user(conn)
    profile = _get_profile(conn, uid)
    campaigns = _get_campaigns(conn, uid)

    content_rows = conn.execute(
        "SELECT * FROM generated_contents WHERE user_id = ? ORDER BY id DESC LIMIT 12",
        (uid,),
    ).fetchall()
    contents = []
    for r in content_rows:
        item = dict(r)
        try:
            item["result"] = json.loads(item.pop("result_json") or "{}")
        except Exception:
            item["result"] = {"items": []}
        contents.append(item)

    coach_rows = conn.execute(
        "SELECT * FROM coach_messages WHERE user_id = ? ORDER BY id ASC LIMIT 30",
        (uid,),
    ).fetchall()
    coach_messages = []
    for r in coach_rows:
        msg = dict(r)
        try:
            msg["suggestions"] = json.loads(msg.pop("suggestions_json") or "{}")
        except Exception:
            msg["suggestions"] = {}
        coach_messages.append(msg)

    conn.close()

    segments_data = ai_service.generate_customer_segments(profile)
    gemini_ready = ai_service.is_gemini_configured()

    return jsonify(
        {
            "user": user,
            "profile": profile,
            "campaigns": campaigns,
            "contents": contents,
            "coach_messages": coach_messages,
            "segments": segments_data["segments"],
            "timeseries": _build_demo_timeseries(campaigns),
            "ai_status": {
                "gemini_configured": gemini_ready,
                "mode": "gemini" if gemini_ready else "demo",
                "label": "Gemini AI Connected" if gemini_ready else "Smart Demo Mode (No API Key)",
            },
        }
    )


# ---------------------------------------------------------------------------
# Feature 1: Business Profile
# ---------------------------------------------------------------------------

@app.route("/api/profile", methods=["PUT"])
@login_required_api
def api_update_profile():
    data = request.get_json(silent=True) or {}
    business_name = str(data.get("business_name", "")).strip()[:120]
    category = str(data.get("category", "")).strip()[:80]
    description = str(data.get("description", "")).strip()[:1000]
    location = str(data.get("location", "")).strip()[:120]
    target_audience = str(data.get("target_audience", "")).strip()[:300]
    brand_tone = str(data.get("brand_tone", "Warm & Cozy")).strip()[:60]
    products = _validate_products(data.get("products"))

    if not business_name or not category:
        return jsonify({"error": "Business name and category cannot be empty."}), 400

    uid = session["user_id"]
    now = db.utc_now()
    conn = db.get_db()
    conn.execute(
        """
        INSERT INTO business_profiles (
            user_id, business_name, category, description, products_json,
            location, target_audience, brand_tone, updated_at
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
            uid,
            business_name,
            category,
            description,
            json.dumps(products),
            location,
            target_audience,
            brand_tone,
            now,
        ),
    )
    conn.commit()
    profile = _get_profile(conn, uid)
    conn.close()
    return jsonify({"ok": True, "profile": profile})


ALLOWED_IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".gif"}
MAX_IMAGE_UPLOAD_BYTES = 5 * 1024 * 1024


@app.route("/api/products/upload-image", methods=["POST"])
@login_required_api
def api_upload_product_image():
    file = request.files.get("image")
    if not file or not file.filename:
        return jsonify({"error": "Please select an image file to upload."}), 400

    ext = os.path.splitext(file.filename)[1].lower()
    if ext not in ALLOWED_IMAGE_EXTENSIONS:
        return jsonify({"error": "Unsupported image format. Use PNG, JPG, WEBP, or GIF."}), 400

    data = file.read(MAX_IMAGE_UPLOAD_BYTES + 1)
    if len(data) > MAX_IMAGE_UPLOAD_BYTES:
        return jsonify({"error": "Image file is too large (max 5 MB)."}), 400

    upload_dir = os.path.join(app.root_path, "static", "uploads", "products")
    os.makedirs(upload_dir, exist_ok=True)
    filename = f"{uuid.uuid4().hex}{ext}"
    save_path = os.path.join(upload_dir, filename)
    with open(save_path, "wb") as f:
        f.write(data)

    return jsonify({"ok": True, "image_url": f"/static/uploads/products/{filename}"})


# ---------------------------------------------------------------------------
# Feature 2: AI Content Studio
# ---------------------------------------------------------------------------

@app.route("/api/content/generate", methods=["POST"])
@login_required_api
def api_generate_content():
    data = request.get_json(silent=True) or {}
    content_type = str(data.get("content_type", "Social Caption")).strip()[:60]
    platform = str(data.get("platform", "Instagram")).strip()[:60]
    tone = str(data.get("tone", "Warm & Cozy")).strip()[:60]
    language = str(data.get("language", "English")).strip()[:40]
    topic = str(data.get("topic", "")).strip()[:180]
    save_to_history = bool(data.get("save", True))

    if not topic:
        return jsonify({"error": "Please enter a product or campaign topic to generate content."}), 400

    uid = session["user_id"]
    conn = db.get_db()
    profile = _get_profile(conn, uid)
    generated = ai_service.generate_marketing_content(
        profile=profile,
        content_type=content_type,
        platform=platform,
        tone=tone,
        language=language,
        topic=topic,
    )

    saved_record = None
    if save_to_history:
        now = db.utc_now()
        cur = conn.execute(
            """
            INSERT INTO generated_contents (
                user_id, content_type, platform, tone, language, topic, result_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                uid,
                content_type,
                platform,
                tone,
                language,
                topic,
                json.dumps({"items": generated["items"]}),
                now,
            ),
        )
        conn.commit()
        saved_record = {
            "id": cur.lastrowid,
            "content_type": content_type,
            "platform": platform,
            "tone": tone,
            "language": language,
            "topic": topic,
            "result": {"items": generated["items"]},
            "created_at": now,
        }
    conn.close()

    return jsonify(
        {
            "ok": True,
            "items": generated["items"],
            "mode": generated["mode"],
            "notice": generated.get("notice"),
            "saved": saved_record,
        }
    )


@app.route("/api/content/<int:content_id>", methods=["DELETE"])
@login_required_api
def api_delete_content(content_id: int):
    uid = session["user_id"]
    conn = db.get_db()
    conn.execute(
        "DELETE FROM generated_contents WHERE id = ? AND user_id = ?",
        (content_id, uid),
    )
    conn.commit()
    conn.close()
    return jsonify({"ok": True})


# ---------------------------------------------------------------------------
# Feature 3: Campaign Planner
# ---------------------------------------------------------------------------

@app.route("/api/campaigns", methods=["GET", "POST"])
@login_required_api
def api_campaigns():
    uid = session["user_id"]
    conn = db.get_db()

    if request.method == "GET":
        campaigns = _get_campaigns(conn, uid)
        conn.close()
        return jsonify({"campaigns": campaigns})

    data = request.get_json(silent=True) or {}
    title = str(data.get("title", "")).strip()[:140]
    objective = str(data.get("objective", "")).strip()[:120]
    target_audience = str(data.get("target_audience", "")).strip()[:160]
    duration = str(data.get("duration", "14 days")).strip()[:60]
    platform = str(data.get("platform", "Instagram")).strip()[:60]
    status = str(data.get("status", "Active")).strip()[:30]
    if status not in ("Active", "Draft", "Paused", "Completed"):
        status = "Active"

    try:
        budget = round(max(float(data.get("budget", 100) or 0), 0.0), 2)
    except (TypeError, ValueError):
        conn.close()
        return jsonify({"error": "Budget must be a valid number."}), 400

    if not title or not objective or not target_audience:
        conn.close()
        return jsonify({"error": "Title, objective, and target audience are required."}), 400

    profile = _get_profile(conn, uid)
    strategy_res = ai_service.generate_campaign_strategy(
        profile=profile,
        title=title,
        objective=objective,
        target_audience=target_audience,
        budget=budget,
        duration=duration,
        platform=platform,
    )

    # Generate realistic baseline demo projections proportional to budget
    base_imp = max(int(budget * 52), 1800)
    base_clicks = max(int(base_imp * 0.044), 65)
    base_conv = max(int(base_clicks * 0.11), 8)
    base_sales = round(max(budget * 4.2, 240.0), 2)
    eng_rate = round(min(3.4 + (budget / 250.0), 6.8), 1)
    now = db.utc_now()

    cur = conn.execute(
        """
        INSERT INTO campaigns (
            user_id, title, objective, target_audience, budget, duration,
            platform, status, strategy_json, impressions, clicks,
            engagement_rate, conversions, estimated_sales, is_demo_metrics, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?)
        """,
        (
            uid,
            title,
            objective,
            target_audience,
            budget,
            duration,
            platform,
            status,
            json.dumps(strategy_res["strategies"]),
            base_imp,
            base_clicks,
            eng_rate,
            base_conv,
            base_sales,
            now,
        ),
    )
    conn.commit()
    new_id = cur.lastrowid
    campaigns = _get_campaigns(conn, uid)
    conn.close()

    created = next((c for c in campaigns if c["id"] == new_id), None)
    return jsonify(
        {
            "ok": True,
            "campaign": created,
            "campaigns": campaigns,
            "timeseries": _build_demo_timeseries(campaigns),
            "mode": strategy_res["mode"],
            "notice": strategy_res.get("notice"),
        }
    ), 201


@app.route("/api/campaigns/<int:campaign_id>", methods=["PATCH", "DELETE"])
@login_required_api
def api_campaign_item(campaign_id: int):
    uid = session["user_id"]
    conn = db.get_db()
    existing = conn.execute(
        "SELECT id FROM campaigns WHERE id = ? AND user_id = ?", (campaign_id, uid)
    ).fetchone()
    if not existing:
        conn.close()
        return jsonify({"error": "Campaign not found."}), 404

    if request.method == "DELETE":
        conn.execute("DELETE FROM campaigns WHERE id = ? AND user_id = ?", (campaign_id, uid))
        conn.commit()
        campaigns = _get_campaigns(conn, uid)
        conn.close()
        return jsonify({"ok": True, "campaigns": campaigns, "timeseries": _build_demo_timeseries(campaigns)})

    data = request.get_json(silent=True) or {}
    status = str(data.get("status", "")).strip()
    if status not in ("Active", "Draft", "Paused", "Completed"):
        conn.close()
        return jsonify({"error": "Invalid campaign status."}), 400

    conn.execute(
        "UPDATE campaigns SET status = ? WHERE id = ? AND user_id = ?",
        (status, campaign_id, uid),
    )
    conn.commit()
    campaigns = _get_campaigns(conn, uid)
    conn.close()
    return jsonify({"ok": True, "campaigns": campaigns})


# ---------------------------------------------------------------------------
# Feature 4: Customer Segmentation
# ---------------------------------------------------------------------------

@app.route("/api/segments/analyze", methods=["POST"])
@login_required_api
def api_analyze_segments():
    uid = session["user_id"]
    conn = db.get_db()
    profile = _get_profile(conn, uid)
    conn.close()
    res = ai_service.generate_customer_segments(profile)
    return jsonify({"ok": True, **res})


# ---------------------------------------------------------------------------
# Feature 5: Smart Offers
# ---------------------------------------------------------------------------

@app.route("/api/offers/recommend", methods=["POST"])
@login_required_api
def api_recommend_offers():
    data = request.get_json(silent=True) or {}
    focus_segment = str(data.get("segment", "Local Walk-in Customers")).strip()[:80]
    goal = str(data.get("goal", "Increase Repeat Sales & Average Order Value")).strip()[:120]

    uid = session["user_id"]
    conn = db.get_db()
    profile = _get_profile(conn, uid)
    conn.close()
    res = ai_service.generate_smart_offers(profile, focus_segment, goal)
    return jsonify({"ok": True, **res})


# ---------------------------------------------------------------------------
# Feature 7: AI Campaign Improvements
# ---------------------------------------------------------------------------

@app.route("/api/analytics/improve", methods=["POST"])
@login_required_api
def api_improve_campaigns():
    uid = session["user_id"]
    conn = db.get_db()
    profile = _get_profile(conn, uid)
    campaigns = _get_campaigns(conn, uid)
    conn.close()

    if not campaigns:
        return jsonify({"error": "Create at least one campaign before running AI optimization."}), 400

    res = ai_service.analyze_campaign_improvements(profile, campaigns)
    return jsonify({"ok": True, **res})


# ---------------------------------------------------------------------------
# Extra Wow Feature: AI Marketing Coach
# ---------------------------------------------------------------------------

@app.route("/api/coach/ask", methods=["POST"])
@login_required_api
def api_coach_ask():
    data = request.get_json(silent=True) or {}
    question = str(data.get("question", "")).strip()[:600]
    if len(question) < 4:
        return jsonify({"error": "Please describe your marketing challenge in a few words."}), 400

    uid = session["user_id"]
    conn = db.get_db()
    profile = _get_profile(conn, uid)
    campaigns = _get_campaigns(conn, uid)

    now = db.utc_now()
    conn.execute(
        "INSERT INTO coach_messages (user_id, role, message, suggestions_json, created_at) VALUES (?, 'user', ?, '{}', ?)",
        (uid, question, now),
    )

    advice = ai_service.ask_marketing_coach(profile, campaigns, question)
    suggestions_payload = {
        "diagnosis": advice.get("diagnosis", ""),
        "steps": advice.get("steps", []),
        "quick_copy": advice.get("quick_copy", ""),
        "metric_to_watch": advice.get("metric_to_watch", ""),
        "mode": advice.get("mode", "demo"),
    }
    conn.execute(
        "INSERT INTO coach_messages (user_id, role, message, suggestions_json, created_at) VALUES (?, 'assistant', ?, ?, ?)",
        (uid, advice["reply"], json.dumps(suggestions_payload), db.utc_now()),
    )
    conn.commit()
    conn.close()

    return jsonify(
        {
            "ok": True,
            "reply": advice["reply"],
            "suggestions": suggestions_payload,
            "mode": advice["mode"],
            "notice": advice.get("notice"),
        }
    )


# ---------------------------------------------------------------------------
# Settings & Export
# ---------------------------------------------------------------------------

@app.route("/api/settings/reset-demo", methods=["POST"])
@login_required_api
def api_reset_demo():
    uid = session["user_id"]
    conn = db.get_db()
    db.seed_user_demo_workspace(conn, uid)
    conn.execute("UPDATE users SET onboarded = 1 WHERE id = ?", (uid,))
    conn.commit()
    conn.close()
    return jsonify({"ok": True})


@app.route("/api/export", methods=["GET"])
@login_required_api
def api_export():
    uid = session["user_id"]
    conn = db.get_db()
    profile = _get_profile(conn, uid)
    campaigns = _get_campaigns(conn, uid)
    conn.close()
    return jsonify({"exported_at": db.utc_now(), "profile": profile, "campaigns": campaigns})


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    debug = os.environ.get("FLASK_DEBUG", "0") == "1"
    app.run(host="127.0.0.1", port=port, debug=debug)
