"""AI Gadget Recommendation Assistant, Smart Search Parser, Chatbot & Personalized Recs.

Strictly grounded in real PostgreSQL catalog, store policy, and optional server-side LLM API
with deterministic rule-based fallbacks so zero fake products, specs, or policies are ever returned.
"""

from datetime import datetime, timedelta, timezone
from decimal import Decimal
import json
import re

from fastapi import HTTPException, status
import httpx
from sqlalchemy import desc, func, or_
from sqlalchemy.orm import Session, joinedload

from app.config import settings
from app.models.ai_catalog import AIInteractionLog, ProductFAQ, RecentlyViewedProduct
from app.models.category import Category
from app.models.order import Order, OrderItem
from app.models.product import Product
from app.models.shop import Shop
from app.models.shopkeeper import Shopkeeper
from app.models.user import User
from app.models.wishlist import Wishlist, WishlistItem
from app.services.settings_service import get_store_settings
from app.services.shop_service import product_visible_shop_clause
from app.utils.helpers import format_inr

_STOPWORDS = {
    "a", "an", "and", "are", "best", "buy", "compare", "device", "devices", "for", "from",
    "gadget", "gadgets", "give", "good", "help", "i", "in", "is", "it", "me", "my", "need",
    "of", "on", "or", "please", "product", "products", "recommend", "rs", "inr", "show",
    "smart", "suggest", "that", "the", "these", "this", "to", "under", "below", "less",
    "than", "want", "which", "with", "within", "what", "how",
}

_EXPANSION_SYNONYMS = {
    "student": ["study", "education", "educational", "learning", "notes", "desk", "translator"],
    "study": ["student", "education", "educational", "learning", "reading", "tutor"],
    "home": ["smart home", "hub", "security", "wifi", "zigbee", "matter", "door", "sensor", "plug"],
    "voice": ["alexa", "google", "voice control", "mic", "microphone", "assistant", "speaker"],
    "productivity": ["work", "office", "meeting", "desk", "recorder", "dictation", "dock", "note"],
    "audio": ["speaker", "earbuds", "headphones", "anc", "bluetooth", "sound", "spatial"],
    "watch": ["wearable", "smartwatch", "fitness", "health", "ring", "band"],
    "robot": ["robotics", "stem", "arm", "bot", "kit", "sensor", "servo"],
}


def extract_query_intent(raw_query: str) -> dict:
    """Parse natural-language budget, origin preference, and expanded intent terms."""
    text = (raw_query or "").strip()
    lower = text.lower()

    max_budget: Decimal | None = None
    budget_match = re.search(
        r"(?:under|below|less\s+than|within|upto|up\s+to|budget\s*(?:is|of)?)\s*(?:₹|rs\.?|inr)?\s*(\d[\d,]*)",
        lower,
    )
    if budget_match:
        num = budget_match.group(1).replace(",", "")
        if num.isdigit():
            max_budget = Decimal(num)

    min_budget: Decimal | None = None
    min_match = re.search(
        r"(?:above|over|more\s+than|min(?:imum)?)\s*(?:₹|rs\.?|inr)?\s*(\d[\d,]*)",
        lower,
    )
    if min_match:
        num = min_match.group(1).replace(",", "")
        if num.isdigit():
            min_budget = Decimal(num)

    prefer_own = any(
        phrase in lower
        for phrase in ("own brand", "apna market brand", "our brand", "in-house", "apna lab")
    )

    raw_tokens = [
        tok for tok in re.findall(r"[a-z0-9]+", lower)
        if len(tok) >= 2 and tok not in _STOPWORDS and not tok.isdigit()
    ]
    expanded_terms: list[str] = list(dict.fromkeys(raw_tokens))
    for tok in raw_tokens:
        for syn in _EXPANSION_SYNONYMS.get(tok, []):
            if syn not in expanded_terms:
                expanded_terms.append(syn)

    return {
        "raw": text,
        "max_budget": max_budget,
        "min_budget": min_budget,
        "prefer_own_brand": prefer_own,
        "tokens": raw_tokens,
        "expanded_terms": expanded_terms,
    }


def _check_daily_ai_limit(db: Session, *, user: User | None, limit_per_day: int) -> None:
    if user is None:
        return
    since = datetime.now(timezone.utc) - timedelta(hours=24)
    count = (
        db.query(func.count(AIInteractionLog.id))
        .filter(AIInteractionLog.user_id == user.id, AIInteractionLog.created_at >= since)
        .scalar()
        or 0
    )
    if count >= limit_per_day:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Daily AI usage limit ({limit_per_day} requests) reached. Please try again later.",
        )


def _log_ai_event(
    db: Session,
    *,
    user: User | None,
    feature: str,
    query_text: str,
    used_llm: bool,
    status_val: str,
    error_message: str | None = None,
) -> None:
    db.add(
        AIInteractionLog(
            user_id=user.id if user else None,
            feature=feature,
            query_text=(query_text or "")[:400],
            used_llm=used_llm,
            status=status_val,
            error_message=(error_message or "")[:400] or None,
        )
    )
    db.commit()


def _serialize_candidate(product: Product, reason: str = "") -> dict:
    return {
        "id": product.id,
        "name": product.name,
        "slug": product.slug,
        "brand_name": product.display_brand_name or "Standard",
        "product_origin": product.product_origin,
        "category_name": product.category.name if product.category else "",
        "price": format_inr(product.discounted_price),
        "original_price": format_inr(product.original_price),
        "discount_percentage": product.discount_percentage,
        "in_stock": product.is_in_stock,
        "stock_quantity": product.stock_quantity,
        "warranty_months": product.warranty_months,
        "ai_capabilities": product.ai_capabilities,
        "connectivity": product.connectivity,
        "primary_image_url": product.primary_image_url,
        "url": f"/products/{product.id}",
        "reason": reason,
    }


def _score_product_match(product: Product, intent: dict, category_id: int | None = None) -> tuple[int, list[str]]:
    score = 0
    matched_notes: list[str] = []

    if category_id is not None and product.category_id != category_id:
        return -1, []
    if intent["max_budget"] is not None and product.discounted_price > intent["max_budget"]:
        return -1, []
    if intent["min_budget"] is not None and product.discounted_price < intent["min_budget"]:
        return -1, []

    if intent["prefer_own_brand"] and product.is_own_brand:
        score += 12
        matched_notes.append("Apna Market Own-Brand AI series")

    spec_text = " ".join(f"{s.spec_key} {s.spec_value}" for s in (product.specifications or []))
    searchable = " ".join(
        filter(
            None,
            [
                product.name,
                product.short_description,
                product.description,
                product.product_type,
                product.ai_capabilities,
                product.use_cases,
                product.connectivity,
                product.compatibility,
                product.display_brand_name,
                product.category.name if product.category else None,
                spec_text,
            ],
        )
    ).lower()

    token_hits = 0
    for term in intent["expanded_terms"]:
        if term in product.name.lower():
            score += 10
            token_hits += 1
        elif term in (product.ai_capabilities or "").lower() or term in (product.use_cases or "").lower():
            score += 8
            token_hits += 1
        elif term in searchable:
            score += 4
            token_hits += 1

    if intent["expanded_terms"] and token_hits == 0:
        # Low base score so broad queries can still fill budget/featured results if needed
        score += 1 if product.is_featured else 0
    elif token_hits > 0:
        matched_notes.append(f"Matches your query criteria ({format_inr(product.discounted_price)})")

    if product.is_own_brand:
        score += 2
    if product.is_featured:
        score += 2
    if product.is_best_seller:
        score += 2
    if product.stock_quantity > 0:
        score += 3
    return score, matched_notes


def _call_configured_llm(system_prompt: str, user_prompt: str) -> str | None:
    """Invoke optional configured server-side LLM API cleanly, returning None if unconfigured."""
    if not settings.is_ai_configured:
        return None
    provider = (settings.AI_PROVIDER or "openai_compatible").strip().lower()
    api_key = settings.AI_API_KEY.strip()
    timeout = max(3, int(settings.AI_TIMEOUT_SECONDS or 12))

    if provider == "gemini":
        model_name = settings.AI_MODEL.strip() or "gemini-2.0-flash"
        base = (settings.AI_BASE_URL or "https://generativelanguage.googleapis.com/v1beta").rstrip("/")
        url = f"{base}/models/{model_name}:generateContent"
        payload = {
            "system_instruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": {"temperature": 0.2, "maxOutputTokens": 450},
        }
        with httpx.Client(timeout=timeout) as client:
            resp = client.post(url, headers={"x-goog-api-key": api_key}, json=payload)
            resp.raise_for_status()
            data = resp.json()
            candidates = data.get("candidates") or []
            if candidates:
                parts = (candidates[0].get("content") or {}).get("parts") or []
                return "".join(str(p.get("text") or "") for p in parts).strip() or None
        return None

    # OpenAI-compatible chat completions
    base = (settings.AI_BASE_URL or "https://api.openai.com/v1").rstrip("/")
    url = f"{base}/chat/completions"
    payload = {
        "model": settings.AI_MODEL.strip() or "gpt-4o-mini",
        "temperature": 0.2,
        "max_tokens": 450,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    }
    with httpx.Client(timeout=timeout) as client:
        resp = client.post(
            url,
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            json=payload,
        )
        resp.raise_for_status()
        data = resp.json()
        choices = data.get("choices") or []
        if choices:
            return str((choices[0].get("message") or {}).get("content") or "").strip() or None
    return None


def _active_catalog_query(db: Session):
    return (
        db.query(Product)
        .join(Category, Product.category_id == Category.id)
        .outerjoin(Shop, Product.shop_id == Shop.id)
        .options(
            joinedload(Product.images),
            joinedload(Product.category),
            joinedload(Product.brand),
            joinedload(Product.specifications),
            joinedload(Product.shop).joinedload(Shop.category),
            joinedload(Product.shop).joinedload(Shop.shopkeeper).joinedload(Shopkeeper.user),
        )
        .filter(
            Product.is_active.is_(True),
            Product.is_deleted.is_(False),
            Category.is_active.is_(True),
            Category.is_deleted.is_(False),
            product_visible_shop_clause(),
        )
    )


def recommend_products_assistant(
    db: Session,
    *,
    query: str,
    user: User | None = None,
    max_budget: Decimal | None = None,
    category_id: int | None = None,
    prefer_own_brand: bool = False,
    in_stock_only: bool = True,
) -> dict:
    """AI Gadget Recommendation Assistant grounded strictly in real database inventory."""
    store = get_store_settings(db)
    if not store.ai_assistant_enabled:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="AI Recommendation Assistant is currently disabled by Administrator.",
        )
    _check_daily_ai_limit(db, user=user, limit_per_day=int(store.ai_daily_limit_per_user))

    intent = extract_query_intent(query)
    if max_budget is not None:
        intent["max_budget"] = max_budget
    if prefer_own_brand:
        intent["prefer_own_brand"] = True

    q_base = _active_catalog_query(db)
    if in_stock_only:
        q_base = q_base.filter(Product.stock_quantity > 0)
    if intent["max_budget"] is not None:
        q_base = q_base.filter(Product.discounted_price <= intent["max_budget"])
    if category_id is not None:
        q_base = q_base.filter(Product.category_id == category_id)

    all_products = q_base.all()
    scored: list[tuple[int, Product, list[str]]] = []
    for p in all_products:
        sc, notes = _score_product_match(p, intent, category_id=category_id)
        if sc >= 0:
            scored.append((sc, p, notes))

    scored.sort(key=lambda row: (row[0], row[1].is_featured, -float(row[1].discounted_price)), reverse=True)
    if intent["expanded_terms"]:
        # Prefer actual keyword hits first; fall back to top scored within budget only if none matched
        strict_hits = [r for r in scored if r[0] >= 4]
        chosen = (strict_hits or scored)[:4]
    else:
        chosen = scored[:4]

    recommendations: list[dict] = []
    for _, prod, notes in chosen:
        detail_parts: list[str] = []
        if notes:
            detail_parts.append(notes[0])
        if prod.ai_capabilities:
            detail_parts.append(f"AI: {prod.ai_capabilities[:120]}")
        elif prod.short_description:
            detail_parts.append(prod.short_description[:120])
        if prod.connectivity:
            detail_parts.append(f"Connectivity: {prod.connectivity}")
        detail_parts.append(f"{prod.warranty_months}-month warranty")
        recommendations.append(_serialize_candidate(prod, reason=" · ".join(detail_parts)))

    used_llm = False
    llm_error: str | None = None
    summary = (
        f"Found {len(recommendations)} real catalog match(es) tailored to your request."
        if recommendations
        else "No active in-stock products matched those exact constraints. Try adjusting your budget or category."
    )

    if recommendations and settings.is_ai_configured:
        try:
            catalog_context = json.dumps(
                [
                    {
                        "id": r["id"],
                        "name": r["name"],
                        "brand": r["brand_name"],
                        "origin": r["product_origin"],
                        "price": r["price"],
                        "ai_capabilities": r["ai_capabilities"],
                        "warranty_months": r["warranty_months"],
                    }
                    for r in recommendations
                ],
                ensure_ascii=False,
            )
            llm_reply = _call_configured_llm(
                "You are Apna Market's AI hardware advisor. ONLY mention products from the JSON list. Never invent prices, specs, or models. Reply in 2 concise sentences.",
                f"Customer query: {query}\nVerified products: {catalog_context}",
            )
            if llm_reply:
                summary = llm_reply
                used_llm = True
        except Exception as exc:
            llm_error = str(exc)[:300]

    _log_ai_event(
        db,
        user=user,
        feature="recommendation",
        query_text=query,
        used_llm=used_llm,
        status_val="ok" if (used_llm or not llm_error) else "fallback",
        error_message=llm_error,
    )

    compare_ids = [str(r["id"]) for r in recommendations[:4]]
    compare_url = f"/compare?ids={','.join(compare_ids)}" if len(compare_ids) >= 2 else None
    return {
        "query": query,
        "used_llm": used_llm,
        "summary": summary,
        "recommendations": recommendations,
        "compare_url": compare_url,
    }


def handle_ai_chatbot(
    db: Session,
    *,
    message: str,
    user: User | None = None,
    product_id: int | None = None,
    order_number: str | None = None,
) -> dict:
    """Grounded AI customer support chatbot with auth guard on private orders and fallback replies."""
    store = get_store_settings(db)
    if not store.ai_chatbot_enabled:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="AI Customer Support Chatbot is currently disabled by Administrator.",
        )
    _check_daily_ai_limit(db, user=user, limit_per_day=int(store.ai_daily_limit_per_user))

    lower = message.strip().lower()
    requires_login_for_order = False
    policy_facts: list[str] = []
    related_products: list[dict] = []

    asks_private_order = bool(order_number) or any(
        w in lower
        for w in ("my order", "order status", "where is my", "track my order", "tracking", "am-")
    )
    if asks_private_order and user is None:
        requires_login_for_order = True
        policy_facts.append(
            "Private order tracking requires customer authentication. Please sign in and check My Orders (/my-orders), or open a support ticket."
        )
    elif asks_private_order and user is not None:
        o_num = order_number
        if not o_num:
            m_ord = re.search(r"(am-[a-z0-9-]+)", message, flags=re.IGNORECASE)
            if m_ord:
                o_num = m_ord.group(1).upper()
        q_ord = db.query(Order).filter(Order.user_id == user.id)
        if o_num:
            ord_obj = q_ord.filter(Order.order_number == o_num).first()
        else:
            ord_obj = q_ord.order_by(Order.created_at.desc()).first()
        if ord_obj:
            policy_facts.append(
                f"Your order {ord_obj.order_number} is currently '{ord_obj.order_status}' "
                f"(payment status: {ord_obj.payment_status}, total: {format_inr(ord_obj.total_amount)})."
            )
        else:
            policy_facts.append(
                "No matching order was found in your account. You can view all your orders on My Orders or open a Customer Support ticket."
            )

    if any(k in lower for k in ("ship", "delivery", "charge", "minimum")):
        policy_facts.append(
            f"Shipping Policy: Minimum order amount is {format_inr(store.minimum_order_amount)}. "
            f"Shipping tiers: {format_inr(store.shipping_tier1_min)}–{format_inr(store.shipping_tier1_max)} = {format_inr(store.shipping_tier1_charge)}, "
            f"above–{format_inr(store.shipping_tier2_max)} = {format_inr(store.shipping_tier2_charge)}, "
            f"above–{format_inr(store.shipping_tier3_max)} = {format_inr(store.shipping_tier3_charge)}, "
            f"above {format_inr(store.shipping_tier4_min)} = {format_inr(store.shipping_tier4_charge)}."
        )

    if any(k in lower for k in ("return", "refund", "cancel")):
        policy_facts.append(
            f"Returns & Cancellations: Returnable items can be requested within {store.return_window_days} day(s) of delivery from My Orders; "
            f"non-returnable items are marked clearly on product pages. Orders can be cancelled before entering Processing."
        )

    if any(k in lower for k in ("warranty", "register", "serial", "claim")):
        policy_facts.append(
            "Warranty & Registration: Eligible delivered gadgets carry the duration listed on their product page and can be registered on the Warranty portal (/warranty) with your serial number."
        )

    if product_id is not None:
        prod = (
            _active_catalog_query(db)
            .filter(Product.id == product_id)
            .first()
        )
        if prod:
            related_products.append(
                _serialize_candidate(
                    prod,
                    reason=f"{prod.warranty_months}-month warranty · {(prod.ai_capabilities or prod.short_description or '')[:100]}",
                )
            )
            if prod.setup_guide:
                policy_facts.append(f"Setup Guide for {prod.name}: {prod.setup_guide[:300]}")
            if prod.compatibility or prod.connectivity:
                policy_facts.append(
                    f"Specs for {prod.name}: Connectivity={prod.connectivity or 'N/A'}, Compatibility={prod.compatibility or 'N/A'}, Return Policy={prod.return_policy.replace('_', ' ')}."
                )

    faq_hits = (
        db.query(ProductFAQ)
        .filter(ProductFAQ.is_active.is_(True))
        .order_by(ProductFAQ.display_order.asc())
        .limit(30)
        .all()
    )
    intent = extract_query_intent(message)
    for faq in faq_hits:
        hay = f"{faq.question} {faq.answer}".lower()
        if any(t in hay for t in intent["tokens"]):
            policy_facts.append(f"FAQ ({faq.question}): {faq.answer[:240]}")
            if len(policy_facts) >= 5:
                break

    if not policy_facts and not related_products:
        # Check catalog matches for product questions
        candidates = _active_catalog_query(db).limit(30).all()
        matched = []
        for p in candidates:
            sc, _ = _score_product_match(p, intent)
            if sc >= 4:
                matched.append((sc, p))
        matched.sort(key=lambda x: x[0], reverse=True)
        for _, p in matched[:3]:
            related_products.append(
                _serialize_candidate(
                    p,
                    reason=f"{p.price if hasattr(p, 'price') else format_inr(p.discounted_price)} · {p.warranty_months}-mo warranty",
                )
            )
        if related_products:
            policy_facts.append(
                f"Found verified product details for {', '.join(r['name'] for r in related_products)}."
            )

    if not policy_facts:
        policy_facts.append(
            "I can help with product specifications, setup guides, shipping tiers, returns, warranty registration, or general order policies. For unresolved account/order issues, please open a Customer Support ticket."
        )

    reply_text = "\n\n".join(policy_facts)
    used_llm = False
    llm_error: str | None = None
    if settings.is_ai_configured and not requires_login_for_order:
        try:
            llm_out = _call_configured_llm(
                "You are Apna Market Support Assistant. Use ONLY the verified policy & product facts supplied below. Never fabricate policies or private order info.",
                f"User message: {message}\nVerified context:\n{reply_text}",
            )
            if llm_out:
                reply_text = llm_out
                used_llm = True
        except Exception as exc:
            llm_error = str(exc)[:300]

    _log_ai_event(
        db,
        user=user,
        feature="chatbot",
        query_text=message,
        used_llm=used_llm,
        status_val="ok" if (used_llm or not llm_error) else "fallback",
        error_message=llm_error,
    )

    return {
        "used_llm": used_llm,
        "reply": reply_text,
        "related_products": related_products,
        "escalate_support_url": "/support",
        "requires_login_for_order": requires_login_for_order,
    }


def get_personalized_recommendations(
    db: Session,
    *,
    user: User | None = None,
    limit: int = 8,
) -> list[Product]:
    """Derive personalized gadget recommendations strictly from real viewed, wishlist & order categories."""
    preferred_category_ids: list[int] = []
    excluded_product_ids: set[int] = set()

    if user is not None:
        recent_rows = (
            db.query(RecentlyViewedProduct)
            .options(joinedload(RecentlyViewedProduct.product))
            .filter(RecentlyViewedProduct.user_id == user.id)
            .order_by(desc(RecentlyViewedProduct.viewed_at))
            .limit(8)
            .all()
        )
        for rv in recent_rows:
            if rv.product:
                excluded_product_ids.add(rv.product_id)
                if rv.product.category_id not in preferred_category_ids:
                    preferred_category_ids.append(rv.product.category_id)

        wishlist = (
            db.query(Wishlist)
            .options(joinedload(Wishlist.items).joinedload(WishlistItem.product))
            .filter(Wishlist.user_id == user.id)
            .first()
        )
        if wishlist:
            for wi in wishlist.items:
                if wi.product and wi.product.category_id not in preferred_category_ids:
                    preferred_category_ids.append(wi.product.category_id)

        ordered_items = (
            db.query(OrderItem)
            .join(Order, OrderItem.order_id == Order.id)
            .options(joinedload(OrderItem.product))
            .filter(Order.user_id == user.id)
            .order_by(Order.created_at.desc())
            .limit(10)
            .all()
        )
        for oi in ordered_items:
            excluded_product_ids.add(oi.product_id)
            if oi.product and oi.product.category_id not in preferred_category_ids:
                preferred_category_ids.append(oi.product.category_id)

    q = _active_catalog_query(db).filter(Product.stock_quantity > 0)
    if preferred_category_ids:
        matched = (
            q.filter(Product.category_id.in_(preferred_category_ids))
            .order_by(Product.is_best_seller.desc(), Product.is_featured.desc(), Product.id.desc())
            .limit(limit + len(excluded_product_ids))
            .all()
        )
        # Keep non-recently-viewed first if enough candidates exist
        prioritized = [p for p in matched if p.id not in excluded_product_ids]
        if len(prioritized) >= limit:
            return prioritized[:limit]
        seen = {p.id for p in prioritized}
        for p in matched:
            if p.id not in seen:
                prioritized.append(p)
                seen.add(p.id)
            if len(prioritized) >= limit:
                return prioritized
        return prioritized

    return (
        q.filter(
            or_(
                Product.is_featured.is_(True),
                Product.is_best_seller.is_(True),
                Product.is_new_arrival.is_(True),
                Product.product_origin == "own_brand",
                Product.brand_id.is_not(None),
                Product.ai_capabilities.is_not(None),
                Product.product_type.is_not(None),
            )
        )
        .order_by(Product.is_best_seller.desc(), Product.is_featured.desc(), Product.id.desc())
        .limit(limit)
        .all()
    )
