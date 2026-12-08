import json
import os
import re
from typing import Any, Dict, List, Tuple
import requests


def is_gemini_configured() -> bool:
    return bool(os.environ.get("GEMINI_API_KEY", "").strip())


def _strip_json_fences(text: str) -> str:
    cleaned = text.strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    return cleaned.strip()


def _call_gemini_json(prompt: str) -> Tuple[Any, str | None]:
    """
    Call Gemini REST API securely using the server-side GEMINI_API_KEY env var.
    Returns (parsed_json, error_message). Never raises or leaks secrets.
    """
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        return None, "GEMINI_API_KEY is not set; using smart Demo Mode."

    model = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash").strip() or "gemini-2.5-flash"
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"

    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 0.7,
            "responseMimeType": "application/json",
        },
    }

    try:
        resp = requests.post(
            url,
            headers={"Content-Type": "application/json", "x-goog-api-key": api_key},
            json=payload,
            timeout=25,
        )
        if resp.status_code != 200:
            return None, f"Gemini API returned HTTP {resp.status_code}; switched to Demo Mode."

        data = resp.json()
        candidates = data.get("candidates") or []
        if not candidates:
            return None, "Gemini returned no candidates; switched to Demo Mode."

        parts = candidates[0].get("content", {}).get("parts") or []
        raw_text = "".join(part.get("text", "") for part in parts)
        parsed = json.loads(_strip_json_fences(raw_text))
        return parsed, None
    except requests.Timeout:
        return None, "Gemini API timed out; switched to Demo Mode."
    except Exception:
        return None, "Unable to parse Gemini response; switched to Demo Mode."


def _profile_summary(profile: Dict[str, Any]) -> str:
    products = profile.get("products") or []
    product_lines = ", ".join(
        f"{p.get('name', 'Item')} (${float(p.get('price', 0)):.2f})"
        for p in products[:8]
        if p.get("name")
    ) or "General offerings"
    return (
        f"Business Name: {profile.get('business_name', 'Local Business')}\n"
        f"Category: {profile.get('category', 'Small Business')}\n"
        f"Location: {profile.get('location', 'Local Area')}\n"
        f"Description: {profile.get('description', '')}\n"
        f"Products & Prices: {product_lines}\n"
        f"Target Audience: {profile.get('target_audience', 'Local customers')}\n"
        f"Preferred Brand Tone: {profile.get('brand_tone', 'Warm & Cozy')}"
    )


def _first_product(profile: Dict[str, Any], fallback_topic: str) -> Tuple[str, str]:
    products = profile.get("products") or []
    if products:
        first = products[0]
        name = first.get("name") or fallback_topic
        price = f"${float(first.get('price', 0)):.2f}" if first.get("price") not in (None, "") else ""
        return name, price
    return fallback_topic or "Signature Offering", ""


def generate_marketing_content(
    profile: Dict[str, Any],
    content_type: str,
    platform: str,
    tone: str,
    language: str,
    topic: str,
) -> Dict[str, Any]:
    prompt = f"""
You are an expert small-business marketing copywriter.
Create 3 distinct, high-converting variants for the request below.

Business Context:
{_profile_summary(profile)}

Request:
- Content Type: {content_type}
- Platform: {platform}
- Tone: {tone}
- Language: {language} (Write all copy, titles, CTAs, and hashtags naturally in {language})
- Focus Product / Topic: {topic}

Return STRICT JSON matching this schema:
{{
  "items": [
    {{
      "title": "Short angle label",
      "copy": "Ready-to-publish marketing text",
      "cta": "Clear call to action",
      "hashtags": ["#Tag1", "#Tag2", "#Tag3", "#Tag4", "#Tag5"]
    }}
  ]
}}
"""
    parsed, notice = _call_gemini_json(prompt)
    if isinstance(parsed, dict) and isinstance(parsed.get("items"), list) and parsed["items"]:
        return {"items": parsed["items"][:3], "mode": "gemini", "notice": None}

    biz = profile.get("business_name") or "Our Business"
    loc = profile.get("location") or "your neighborhood"
    prod_name, prod_price = _first_product(profile, topic)
    focus = topic.strip() or prod_name
    slug = re.sub(r"[^a-zA-Z0-9]", "", biz)[:18] or "LocalBrand"
    city_tag = re.sub(r"[^a-zA-Z0-9]", "", loc.split(",")[0])[:14] or "Local"

    lang_templates = {
        "Spanish": [
            (
                "Gancho Sensorial",
                f"En {biz} ({loc}), cada detalle cuenta. Hoy destacamos {focus} — hecho fresco para alegrar tu día. Ven a probar la diferencia local.",
                "Reserva el tuyo hoy o visítanos antes de que se agote.",
            ),
            (
                "Oferta Cercana",
                f"¿Buscas el plan perfecto en {loc}? Disfruta de {focus} en {biz} con un toque {tone.lower()}. ¡Tu momento favorito del día empieza aquí!",
                "Envíanos un mensaje para apartar tu pedido.",
            ),
            (
                "Prueba Social",
                f"Nuestros vecinos en {loc} no dejan de hablar de {focus}. En {biz} cuidamos cada ingrediente para ti.",
                "Pasa hoy por nuestro local o comparte con alguien especial.",
            ),
        ],
        "French": [
            (
                "Accroche Chaleureuse",
                f"Chez {biz} à {loc}, découvrez {focus} préparé avec soin chaque matin. L'authenticité artisanale au cœur de votre quartier.",
                "Commandez dès maintenant ou passez nous voir aujourd'hui.",
            ),
            (
                "Moment Gourmand",
                f"Envie d'une pause inoubliable ? {focus} chez {biz} allie qualité locale et style {tone.lower()}.",
                "Cliquez sur le lien en bio pour réserver.",
            ),
            (
                "Favori Local",
                f"Pourquoi tout {loc} adore {focus} ? Venez goûter le savoir-faire de {biz} dès aujourd'hui.",
                "Partagez ce moment avec vos proches.",
            ),
        ],
        "Hindi": [
            (
                "स्वाद और अपनापन",
                f"{loc} में {biz} लेकर आया है ताज़ा और खास {focus}। हर ऑर्डर में बेहतरीन क्वालिटी और प्यार।",
                "आज ही ऑर्डर करें या हमारे स्टोर पर आएं!",
            ),
            (
                "स्पेशल ऑफर",
                f"अपने दिन को खास बनाएं {biz} के {focus} के साथ। {tone} अंदाज और शानदार अनुभव सिर्फ आपके लिए।",
                "अभी बुक करने के लिए हमें मैसेज करें।",
            ),
            (
                "लोकल पसंदीदा",
                f"{loc} के लोगों की पहली पसंद — {biz} का {focus}! ताज़गी और गुणवत्ता का वादा।",
                "दोस्तों और परिवार के साथ आज ही आज़माएं।",
            ),
        ],
        "German": [
            (
                "Frische-Fokus",
                f"Bei {biz} in {loc} dreht sich heute alles um {focus} — mit Leidenschaft und besten Zutaten für dich gemacht.",
                "Jetzt vorbestellen oder direkt vorbeikommen!",
            ),
            (
                "Lokales Highlight",
                f"Gönn dir eine Pause in {loc}: {focus} von {biz} überzeugt im {tone.lower()}-Stil ab dem ersten Moment.",
                "Schreib uns eine Nachricht für deine Bestellung.",
            ),
            (
                "Kundenliebling",
                f"Warum alle in {loc} über {focus} sprechen? Komm zu {biz} und überzeuge dich selbst.",
                "Teile diesen Tipp mit deinen Freunden!",
            ),
        ],
    }

    if language in lang_templates:
        variants = [
            {
                "title": f"{title} ({content_type})",
                "copy": copy_text,
                "cta": cta_text,
                "hashtags": [f"#{slug}", f"#{city_tag}Local", "#SmallBusiness", f"#{platform.replace(' ', '')}", "#FreshDaily"],
            }
            for title, copy_text, cta_text in lang_templates[language]
        ]
    else:
        price_bit = f" ({prod_price})" if prod_price and focus == prod_name else ""
        tone_intro = {
            "Warm & Cozy": f"Fresh from {biz} in {loc} — slow-crafted comfort you can feel from the very first moment.",
            "Playful & Witty": f"Warning: {focus} from {biz} may cause spontaneous happy dances across {loc}.",
            "Luxury & Minimal": f"Crafted in small batches. Experience {focus}{price_bit} — refined, balanced, unmistakable.",
            "Urgent Promo": f"Limited batch alert in {loc}! Grab {focus}{price_bit} at {biz} before today's run sells out.",
            "Professional": f"Quality you can rely on: discover how {biz} delivers standout {focus} for {loc} customers.",
        }.get(tone, f"Discover {focus}{price_bit} at {biz} in {loc}.")

        if content_type == "Product Description":
            variants = [
                {
                    "title": "Sensory Storefront Description",
                    "copy": f"{focus}{price_bit} — {tone_intro} Made daily with hand-picked ingredients so every detail delivers memorable flavor and texture.",
                    "cta": f"Available daily at {biz}. Order online or pick up warm in-store.",
                    "hashtags": [f"#{slug}", "#Handcrafted", f"#{city_tag}", "#SmallBatch", "#QualityFirst"],
                },
                {
                    "title": "Quick Menu & Checkout Blurb",
                    "copy": f"Meet your new favorite: {focus}. Thoughtfully prepared by {biz} for busy mornings, thoughtful gifts, and effortless gatherings.",
                    "cta": "Add to your cart or pre-order for weekend pickup.",
                    "hashtags": [f"#{slug}", "#MustTry", "#LocalFavorite", f"#{city_tag}Eats", "#ArtisanMade"],
                },
                {
                    "title": "Value & Craft Spotlight",
                    "copy": f"Why settle for ordinary? Our {focus} pairs timeless technique with local freshness right here in {loc}.",
                    "cta": "Tap to reserve yours while today's batch lasts.",
                    "hashtags": ["#LocalCraft", f"#{slug}", "#FreshEveryday", "#SupportLocal", f"#{city_tag}"],
                },
            ]
        elif content_type == "Promotional Ad":
            variants = [
                {
                    "title": "High-Converting Offer Ad",
                    "copy": f"[{platform} Ad] {tone_intro} Treat yourself to {focus}{price_bit} this week and get a bonus perk on combo orders!",
                    "cta": "Claim Offer Now — Show this post at checkout or order via link.",
                    "hashtags": [f"#{slug}", "#LimitedOffer", f"#{city_tag}Deals", "#LocalPromo", "#ShopSmall"],
                },
                {
                    "title": "Problem → Solution Ad",
                    "copy": f"Tired of forgettable grab-and-go options in {loc}? Upgrade your routine with {focus} from {biz} — crafted fresh every day.",
                    "cta": "Book Your Order Today in 30 Seconds.",
                    "hashtags": [f"#{slug}", "#UpgradeYourDay", f"#{city_tag}", "#LocalGem", "#FreshNotFrozen"],
                },
                {
                    "title": "Neighborhood Social Proof Ad",
                    "copy": f"Join hundreds of locals in {loc} making {biz} their go-to spot for {focus}. Small-batch quality, zero shortcuts.",
                    "cta": f"Visit {biz} Today or Pre-Order Online.",
                    "hashtags": ["#NeighborhoodFavorite", f"#{slug}", f"#{city_tag}Life", "#SmallBusinessLove", "#MadeFresh"],
                },
            ]
        else:
            variants = [
                {
                    "title": f"{platform} Storyteller Hook",
                    "copy": f"{tone_intro} Today we're spotlighting {focus}{price_bit} — made to turn an ordinary {loc} afternoon into something special.",
                    "cta": f"Tag someone you'd share {focus} with & drop by {biz} today!",
                    "hashtags": [f"#{slug}", f"#{city_tag}Local", "#SmallBusiness", "#FreshToday", "#CommunityFirst"],
                },
                {
                    "title": "Behind-the-Scenes Angle",
                    "copy": f"Early morning prep hits different when {focus} comes out looking this good. Come smell the magic at {biz} in {loc}!",
                    "cta": "Tap the link in bio to pre-order before the rush.",
                    "hashtags": ["#BehindTheScenes", f"#{slug}", "#MorningRitual", f"#{city_tag}", "#CraftedDaily"],
                },
                {
                    "title": "Quick Engagement Post",
                    "copy": f"Quick poll for {loc}: Are you team morning pickup or afternoon treat? Either way, {focus} at {biz} has your name on it.",
                    "cta": "Comment your pick below and swing by before close!",
                    "hashtags": [f"#{slug}", "#LocalVibes", "#DailyTreat", f"#{city_tag}Community", "#SupportLocal"],
                },
            ]

    return {
        "items": variants,
        "mode": "demo",
        "notice": notice or "Running in Demo Mode with dynamic business-tailored copy.",
    }


def generate_campaign_strategy(
    profile: Dict[str, Any],
    title: str,
    objective: str,
    target_audience: str,
    budget: float,
    duration: str,
    platform: str,
) -> Dict[str, Any]:
    prompt = f"""
You are a senior growth strategist for small businesses.
Design a concise, practical marketing execution plan for this campaign.

Business Context:
{_profile_summary(profile)}

Campaign Details:
- Title: {title}
- Objective: {objective}
- Target Audience: {target_audience}
- Budget: ${budget:.2f}
- Duration: {duration}
- Primary Platform: {platform}

Return STRICT JSON:
{{
  "strategies": [
    "Actionable step 1 with timing/tactic",
    "Actionable step 2",
    "Actionable step 3",
    "Actionable step 4"
  ]
}}
"""
    parsed, notice = _call_gemini_json(prompt)
    if isinstance(parsed, dict) and isinstance(parsed.get("strategies"), list) and parsed["strategies"]:
        return {"strategies": [str(s) for s in parsed["strategies"][:5]], "mode": "gemini", "notice": None}

    prod_name, _ = _first_product(profile, "signature items")
    biz = profile.get("business_name") or "your business"
    loc = profile.get("location") or "a 5-mile local radius"
    daily_budget = max(budget / 14.0, 3.0) if budget > 0 else 5.0

    strategies = [
        f"Kick off '{title}' on {platform} with 3 short showcase posts featuring {prod_name} tailored to {target_audience}.",
        f"Allocate ~${daily_budget:.0f}/day in hyper-local {platform} boosting within {loc} during peak decision hours.",
        f"Pair the campaign with a trackable 48-hour launch perk to directly measure '{objective}' conversions.",
        f"Collect customer photos and reviews in week 1, then retarget engagers in the final days of the {duration} run for {biz}.",
    ]
    return {"strategies": strategies, "mode": "demo", "notice": notice}


def generate_customer_segments(profile: Dict[str, Any]) -> Dict[str, Any]:
    prompt = f"""
You are a small-business customer segmentation strategist.
Analyze this business and produce 4 rich, practical customer segments covering:
1) Students, 2) Families, 3) Working Professionals, 4) Local Walk-in Customers.

Business Context:
{_profile_summary(profile)}

Return STRICT JSON:
{{
  "segments": [
    {{
      "name": "Students",
      "share_percent": 22,
      "badge": "High Social Sharing",
      "interests": ["Budget-friendly treats", "Study spots", "Aesthetic drinks"],
      "peak_times": "Weekdays 1:00 PM – 5:00 PM",
      "best_channels": ["Instagram Reels", "Campus Flyers", "TikTok"],
      "recommended_product": "Specific product from their catalog",
      "approach": "2-sentence tailored marketing strategy for this business"
    }}
  ]
}}
"""
    parsed, notice = _call_gemini_json(prompt)
    if isinstance(parsed, dict) and isinstance(parsed.get("segments"), list) and parsed["segments"]:
        return {"segments": parsed["segments"][:4], "mode": "gemini", "notice": None}

    products = profile.get("products") or []
    p_names = [p.get("name") for p in products if p.get("name")]
    p1 = p_names[0] if len(p_names) > 0 else "Signature Item"
    p2 = p_names[1] if len(p_names) > 1 else p1
    p3 = p_names[2] if len(p_names) > 2 else p1
    p4 = p_names[4] if len(p_names) > 4 else p2
    biz = profile.get("business_name") or "your business"
    loc = profile.get("location") or "your neighborhood"

    segments = [
        {
            "name": "Students",
            "share_percent": 22,
            "badge": "Afternoon Traffic Booster",
            "interests": ["Affordable combos", "Fast Wi-Fi & seating", "Shareable aesthetics", "Late-afternoon snacks"],
            "peak_times": "Mon–Thu, 1:30 PM – 5:30 PM",
            "best_channels": ["Instagram Stories", "Campus QR Flyers", "TikTok"],
            "recommended_product": p3,
            "approach": f"Position {biz} as {loc}'s go-to afternoon recharge spot with student-ID bundle pricing on {p3} and user-generated photo challenges.",
        },
        {
            "name": "Families",
            "share_percent": 31,
            "badge": "Highest Basket Size",
            "interests": ["Weekend bundles", "Wholesome ingredients", "Easy pre-orders", "Value multipacks"],
            "peak_times": "Sat–Sun, 8:00 AM – 11:30 AM",
            "best_channels": ["Facebook Local Groups", "Instagram Carousels", "Email"],
            "recommended_product": p2,
            "approach": f"Promote hassle-free weekend pre-order packs featuring {p2} so parents can skip lines and bring home a crowd-pleaser.",
        },
        {
            "name": "Working Professionals",
            "share_percent": 26,
            "badge": "High Repeat & B2B Potential",
            "interests": ["Speedy morning pickup", "Office catering trays", "Consistent premium quality"],
            "peak_times": "Mon–Fri, 7:30 AM – 9:30 AM",
            "best_channels": ["Google Maps Updates", "LinkedIn / Local B2B", "SMS Pre-Order"],
            "recommended_product": p4,
            "approach": f"Pitch express morning combos ({p4}) and Friday team treat boxes to offices within 10 minutes of {biz}.",
        },
        {
            "name": "Local Walk-in Customers",
            "share_percent": 21,
            "badge": "Loyal Community Core",
            "interests": ["Fresh daily specials", "Neighborhood warmth", "Punch-card rewards", "Seasonal releases"],
            "peak_times": "Daily, 10:00 AM – 1:00 PM & 4:00 PM",
            "best_channels": ["Sidewalk Chalkboard", "WhatsApp Broadcast", "In-Store Loyalty"],
            "recommended_product": p1,
            "approach": f"Build a 'Fresh Batch Alert' community list around {p1} with a simple loyalty perk after every 5th visit in {loc}.",
        },
    ]
    return {"segments": segments, "mode": "demo", "notice": notice}


def generate_smart_offers(
    profile: Dict[str, Any],
    focus_segment: str,
    goal: str,
) -> Dict[str, Any]:
    prompt = f"""
You are a promotional pricing & merchandising expert for small businesses.
Recommend 4 margin-smart offers (discount, coupon code, combo deal, loyalty/time-boxed offer)
using the actual products and prices in the business profile.

Business Context:
{_profile_summary(profile)}

Target Customer Segment: {focus_segment}
Primary Offer Goal: {goal}

Return STRICT JSON:
{{
  "offers": [
    {{
      "title": "Offer headline",
      "offer_type": "Combo Deal | Coupon Code | Percentage Discount | Time-Boxed Perk",
      "coupon_code": "SHORTCODE",
      "discount_value": "e.g. 15% OFF or $3.50 Bundle Savings",
      "featured_products": "Product names from catalog",
      "rationale": "Why this protects margin and converts this segment",
      "promo_copy": "Ready-to-post 2-sentence promotional message"
    }}
  ]
}}
"""
    parsed, notice = _call_gemini_json(prompt)
    if isinstance(parsed, dict) and isinstance(parsed.get("offers"), list) and parsed["offers"]:
        return {"offers": parsed["offers"][:4], "mode": "gemini", "notice": None}

    products = profile.get("products") or []
    p1 = products[0] if len(products) > 0 else {"name": "Signature Loaf", "price": 8.50}
    p2 = products[1] if len(products) > 1 else {"name": "Artisan Box", "price": 18.00}
    p3 = products[2] if len(products) > 2 else {"name": "Morning Treat", "price": 5.25}
    p5 = products[4] if len(products) > 4 else p1

    p1_name, p1_price = p1.get("name", "Signature Item"), float(p1.get("price") or 8.5)
    p2_name, p2_price = p2.get("name", "Bundle Box"), float(p2.get("price") or 18.0)
    p3_name, p3_price = p3.get("name", "Treat"), float(p3.get("price") or 5.0)
    combo_price = max(round((p1_price + p3_price) * 0.85, 2), 4.0)
    biz = profile.get("business_name") or "our shop"

    seg_tag = re.sub(r"[^A-Z]", "", focus_segment.upper())[:5] or "LOCAL"
    offers = [
        {
            "title": f"{focus_segment} Power Pair Combo",
            "offer_type": "Combo Deal",
            "coupon_code": f"{seg_tag}PAIR",
            "discount_value": "Save 15% on Bundle",
            "featured_products": f"{p1_name} + {p3_name} for ${combo_price:.2f}",
            "rationale": "Bundling a high-margin add-on increases average order value without training customers to wait for site-wide markdowns.",
            "promo_copy": f"Made for {focus_segment}: pair {p1_name} with {p3_name} for just ${combo_price:.2f} at {biz}. Mention code {seg_tag}PAIR at the counter!",
        },
        {
            "title": "Pre-Order Early Bird Coupon",
            "offer_type": "Coupon Code",
            "coupon_code": "EARLYBIRD3",
            "discount_value": "$3.00 OFF orders $18+",
            "featured_products": f"{p2_name} (${p2_price:.2f})",
            "rationale": "Minimum spend threshold guarantees healthy order size while locking in predictable prep quantities ahead of peak hours.",
            "promo_copy": f"Skip the weekend line at {biz}! Reserve your {p2_name} ahead of time with code EARLYBIRD3 for $3 off orders $18+.",
        },
        {
            "title": "Slow-Hour Flash Perk (2–5 PM)",
            "offer_type": "Time-Boxed Perk",
            "coupon_code": "AFTERNOON20",
            "discount_value": "20% OFF second item",
            "featured_products": f"{p3_name} & {p5.get('name', p1_name)}",
            "rationale": f"Drives {goal.lower()} specifically during off-peak hours without discounting your busy morning rush.",
            "promo_copy": f"Afternoon cravings sorted! Bring a friend to {biz} between 2–5 PM and get 20% off your second {p3_name} with code AFTERNOON20.",
        },
        {
            "title": "VIP 5th-Visit Bounce-Back Reward",
            "offer_type": "Loyalty Offer",
            "coupon_code": "LOYALFREE",
            "discount_value": "Free Treat on 5th Visit",
            "featured_products": f"Free {p3_name} (${p3_price:.2f} value)",
            "rationale": "Turns first-time promo buyers into habitual weekly customers at a low marginal ingredient cost.",
            "promo_copy": f"Every visit counts at {biz}! Pick up your stamp card today—your 5th visit unlocks a complimentary {p3_name}.",
        },
    ]
    return {"offers": offers, "mode": "demo", "notice": notice}


def analyze_campaign_improvements(
    profile: Dict[str, Any],
    campaigns: List[Dict[str, Any]],
) -> Dict[str, Any]:
    camp_summary = [
        {
            "title": c.get("title"),
            "platform": c.get("platform"),
            "budget": c.get("budget"),
            "impressions": c.get("impressions"),
            "clicks": c.get("clicks"),
            "ctr_percent": round((c.get("clicks", 0) / max(c.get("impressions", 1), 1)) * 100, 2),
            "engagement_rate": c.get("engagement_rate"),
            "conversions": c.get("conversions"),
            "estimated_sales": c.get("estimated_sales"),
            "status": c.get("status"),
        }
        for c in campaigns[:8]
    ]

    prompt = f"""
You are a performance marketing analyst optimizing campaigns for a small business.
Analyze the campaign metrics below and recommend 4 practical, high-impact improvements.

Business Context:
{_profile_summary(profile)}

Campaign Performance Data:
{json.dumps(camp_summary, indent=2)}

Return STRICT JSON:
{{
  "overall_score": 78,
  "headline_summary": "1-sentence executive takeaway",
  "improvements": [
    {{
      "campaign_title": "Campaign name or Portfolio-wide",
      "priority": "High | Medium",
      "issue_detected": "Specific metric gap observed",
      "recommendation": "Practical action to increase engagement and sales",
      "expected_impact": "e.g. +25% CTR / +18% conversions"
    }}
  ]
}}
"""
    parsed, notice = _call_gemini_json(prompt)
    if isinstance(parsed, dict) and isinstance(parsed.get("improvements"), list) and parsed["improvements"]:
        return {
            "overall_score": parsed.get("overall_score", 80),
            "headline_summary": parsed.get("headline_summary", "Strong local engagement with room to lift click-to-order conversions."),
            "improvements": parsed["improvements"][:4],
            "mode": "gemini",
            "notice": None,
        }

    # Dynamic deterministic analysis based on actual SQLite campaign numbers
    sorted_by_ctr = sorted(
        campaigns,
        key=lambda c: (c.get("clicks", 0) / max(c.get("impressions", 1), 1)),
    )
    lowest_ctr_camp = sorted_by_ctr[0] if sorted_by_ctr else None
    highest_sales_camp = max(campaigns, key=lambda c: c.get("estimated_sales", 0), default=None)
    paused_camps = [c for c in campaigns if c.get("status") == "Paused"]

    improvements = []
    if lowest_ctr_camp:
        ctr = (lowest_ctr_camp.get("clicks", 0) / max(lowest_ctr_camp.get("impressions", 1), 1)) * 100
        improvements.append({
            "campaign_title": lowest_ctr_camp["title"],
            "priority": "High",
            "issue_detected": f"Click-through rate is {ctr:.1f}% on {lowest_ctr_camp['platform']}, lagging behind top performers.",
            "recommendation": "Replace static product copy with a 3-second problem/craving hook in the first line and add a direct pre-order button.",
            "expected_impact": "+30% CTR & more landing clicks",
        })
    if highest_sales_camp:
        roas = highest_sales_camp.get("estimated_sales", 0) / max(highest_sales_camp.get("budget", 1), 1)
        improvements.append({
            "campaign_title": highest_sales_camp["title"],
            "priority": "High",
            "issue_detected": f"Delivering strong {roas:.1f}x estimated return on ${highest_sales_camp.get('budget', 0):.0f} spend.",
            "recommendation": "Shift 20% of budget from underperforming broad ads into lookalike/neighborhood retargeting for this winning offer.",
            "expected_impact": "+22% estimated weekly revenue",
        })
    if paused_camps:
        improvements.append({
            "campaign_title": paused_camps[0]["title"],
            "priority": "Medium",
            "issue_detected": f"High-engagement channel ({paused_camps[0].get('engagement_rate', 5)}%) is currently paused.",
            "recommendation": "Reactivate with an automated twice-weekly fresh-drop alert tied to a low-cost bonus item.",
            "expected_impact": "+15–20 repeat weekly orders",
        })
    improvements.append({
        "campaign_title": "Portfolio-Wide Landing & Offer Flow",
        "priority": "Medium",
        "issue_detected": "Traffic from social posts needs a frictionless bridge to checkout or store visit.",
        "recommendation": "Pin a seasonal combo deal + Google Maps directions link at the top of your social bio and include promo codes in every caption.",
        "expected_impact": "+18% click-to-sale conversion",
    })

    return {
        "overall_score": 81,
        "headline_summary": "Your community engagement is strong; tightening hooks on lower-CTR campaigns and scaling your top ROI offer will unlock immediate sales.",
        "improvements": improvements[:4],
        "mode": "demo",
        "notice": notice,
    }


def ask_marketing_coach(
    profile: Dict[str, Any],
    campaigns: List[Dict[str, Any]],
    question: str,
) -> Dict[str, Any]:
    prompt = f"""
You are MarketMate AI Marketing Coach — a practical, encouraging, senior marketing mentor for small business owners.
Give specific, realistic advice grounded in their actual business, products, prices, and current campaigns.

Business Context:
{_profile_summary(profile)}

Active/Recent Campaigns:
{json.dumps([{"title": c.get("title"), "platform": c.get("platform"), "status": c.get("status")} for c in campaigns[:5]])}

Owner's Question / Problem:
{question}

Return STRICT JSON:
{{
  "reply": "2-sentence empathetic, clear overview answer",
  "diagnosis": "Root cause or key opportunity in 1 sentence",
  "steps": [
    "Concrete action step 1",
    "Concrete action step 2",
    "Concrete action step 3"
  ],
  "quick_copy": "A ready-to-use social caption, SMS, or sign text they can deploy today",
  "metric_to_watch": "One simple metric to track over the next 7 days"
}}
"""
    parsed, notice = _call_gemini_json(prompt)
    if isinstance(parsed, dict) and parsed.get("reply") and isinstance(parsed.get("steps"), list):
        return {
            "reply": parsed["reply"],
            "diagnosis": parsed.get("diagnosis", ""),
            "steps": [str(s) for s in parsed["steps"][:4]],
            "quick_copy": parsed.get("quick_copy", ""),
            "metric_to_watch": parsed.get("metric_to_watch", "Weekly conversions & foot traffic"),
            "mode": "gemini",
            "notice": None,
        }

    biz = profile.get("business_name") or "your business"
    loc = profile.get("location") or "your area"
    prod_name, prod_price = _first_product(profile, "your best-selling item")
    q_lower = question.lower()

    if any(k in q_lower for k in ["slow", "quiet", "tuesday", "afternoon", "traffic", "foot"]):
        diagnosis = f"Off-peak hours need a dedicated 'reason to visit right now' rather than general brand awareness."
        steps = [
            f"Launch a 2–5 PM 'Midday Recharge' bundle pairing {prod_name} with a low-cost add-on exclusively on Tuesdays–Thursdays.",
            f"Place an A-frame chalkboard outside {biz} highlighting the time-limited perk for passersby in {loc}.",
            "Post a 10-second behind-the-scenes Story at 1:30 PM showing fresh items ready for afternoon pickup.",
        ]
        quick_copy = f"Quiet afternoon? Not at {biz}! Swing by between 2–5 PM today for our {prod_name} midday special — fresh out and waiting in {loc}."
        metric = "2–5 PM Daily POS Orders & Bundle Redemptions"
    elif any(k in q_lower for k in ["instagram", "social", "engagement", "views", "followers", "reach"]):
        diagnosis = "Static product photos get scrolled past quickly; short human-led hooks and local polls drive 2–3x more saves and shares."
        steps = [
            f"Film 3 vertical 12-second clips this week showing hands-on prep or texture of {prod_name}.",
            f"Geo-tag {loc} in every post and collaborate with 2 neighboring non-competing local shops for a joint giveaway.",
            "End every caption with a simple A/B question so followers comment within the first hour.",
        ]
        quick_copy = f"Watch how we craft {prod_name} at {biz} — crisp on the outside, unforgettable inside. Question: morning coffee or afternoon treat? Tell us below!"
        metric = "Reel Saves, Shares & Link-in-Bio Clicks"
    elif any(k in q_lower for k in ["budget", "compete", "chain", "sales", "discount", "price"]):
        diagnosis = "Small businesses beat large chains with speed, local personality, and smart bundling—not steep price wars."
        steps = [
            f"Protect margins by replacing flat discounts with value-add bundles around {prod_name}{(' (' + prod_price + ')') if prod_price else ''}.",
            f"Start a 5-visit neighborhood punch card or WhatsApp VIP drop list for repeat {loc} locals.",
            "Follow up with every weekend or catering buyer with a 10% bounce-back coupon valid Mon–Wed.",
        ]
        quick_copy = f"Skip the chain routine—taste small-batch craft made right here in {loc}. Grab our {prod_name} combo at {biz} and get your VIP stamp today!"
        metric = "Repeat Customer Rate & Average Order Value ($)"
    else:
        diagnosis = f"Focus your next 7 days on one signature offer ({prod_name}) and one primary local channel to build momentum."
        steps = [
            f"Spotlight {prod_name} as your hero offer across your storefront, Google Business Profile, and Instagram bio.",
            f"Offer a time-boxed 72-hour perk tailored to your top local segment in {loc}.",
            "Track coupon redemptions for 7 days, then double down on the message that drove the most replies.",
        ]
        quick_copy = f"Something special is happening at {biz} in {loc}! Stop in this week for {prod_name} and ask for our neighborhood perk at checkout."
        metric = "Weekly Promo Redemptions & Estimated Revenue"

    return {
        "reply": f"Here is a practical 7-day game plan for {biz} based on your profile and current campaigns.",
        "diagnosis": diagnosis,
        "steps": steps,
        "quick_copy": quick_copy,
        "metric_to_watch": metric,
        "mode": "demo",
        "notice": notice,
    }
