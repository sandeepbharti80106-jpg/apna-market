"""Idempotent AI & Smart Gadgets catalog seeder for Apna Market (preserves all existing records)."""

from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
import sys

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.models.ai_catalog import ProductFAQ, ProductLaunch, ProductSpecification
from app.models.brand import Brand
from app.models.category import Category
from app.models.product import Product
from app.models.shop import Shop
from app.utils.helpers import slugify

AI_CATEGORIES_SEED = [
    ("AI Gadgets", "Edge AI companions, voice hubs & neural assistants", 10),
    ("Smart Home Devices", "Smart switches, sensors, hubs & climate automation", 11),
    ("AI Wearables", "Smart health rings, HUD glasses & neural wrist bands", 12),
    ("AI Robotics", "Programmable desk bots & home automation rovers", 13),
    ("AI Accessories", "GaN smart chargers, NFC docks & magnetic hubs", 14),
    ("AI Educational Devices", "Interactive STEM robotics & classroom AI kits", 15),
    ("Smart Audio Devices", "Adaptive ANC earbuds & spatial voice speakers", 16),
    ("AI Productivity Gadgets", "Offline AI voice note recorders & e-ink tablets", 17),
    ("Our Own AI Products", "Apna Market first-party engineered smart hardware", 18),
    ("Other Brands", "Certified partner AI gadgets & electronics", 19),
]

AI_BRANDS_SEED = [
    {
        "name": "Apna Market AI Labs",
        "slug": "apna-market-ai-labs",
        "description": "First-party Apna Market engineering division designing practical offline-first AI gadgets.",
        "is_own_brand": True,
    },
    {
        "name": "NeuroSense",
        "slug": "neurosense",
        "description": "Partner wearable biometric and edge sensor hardware maker.",
        "is_own_brand": False,
    },
    {
        "name": "AeroAudio Tech",
        "slug": "aeroaudio-tech",
        "description": "Partner acoustic and smart voice array audio specialists.",
        "is_own_brand": False,
    },
    {
        "name": "RoboCraft India",
        "slug": "robocraft-india",
        "description": "STEM robotics and autonomous tabletop learning kits.",
        "is_own_brand": False,
    },
]


def seed_ai_catalog(db: Session) -> dict:
    """Seed AI categories, brands, products, structured specs, FAQs, and Innovation Lab concepts safely."""
    cat_map: dict[str, Category] = {}
    for cname, cdesc, order in AI_CATEGORIES_SEED:
        cslug = slugify(cname)
        existing = db.query(Category).filter((Category.slug == cslug) | (Category.name == cname)).first()
        if existing:
            existing.is_deleted = False
            existing.is_active = True
            cat_map[cslug] = existing
        else:
            c = Category(name=cname, slug=cslug, description=cdesc, display_order=order, is_active=True)
            db.add(c)
            db.flush()
            cat_map[cslug] = c

    brand_map: dict[str, Brand] = {}
    for bdata in AI_BRANDS_SEED:
        existing_b = db.query(Brand).filter(Brand.slug == bdata["slug"]).first()
        if existing_b:
            existing_b.is_deleted = False
            existing_b.is_active = True
            brand_map[bdata["slug"]] = existing_b
        else:
            b = Brand(**bdata, is_active=True)
            db.add(b)
            db.flush()
            brand_map[bdata["slug"]] = b

    products_spec = [
        {
            "sku": "AM-AI-HUB-01",
            "name": "Apna Voice Core Pro AI Hub",
            "category_slug": "our-own-ai-products",
            "brand_slug": "apna-market-ai-labs",
            "product_origin": "own_brand",
            "product_type": "Smart Voice Hub",
            "original_price": Decimal("5499.00"),
            "discounted_price": Decimal("4499.00"),
            "stock_quantity": 30,
            "is_featured": True,
            "is_best_seller": True,
            "is_new_arrival": True,
            "warranty_months": 24,
            "return_policy": "returnable",
            "short_description": "Local offline wake-word smart home hub with far-field 4-mic array.",
            "description": "Apna Market first-party AI Hub engineered with dual-core NPU for low-latency room automation and bilingual voice reminders.",
            "ai_capabilities": "Offline wake-word detection, natural routine scheduling, Hindi/English voice parsing",
            "use_cases": "Living room automation, student study timers, bedside routines",
            "connectivity": "Dual-band Wi-Fi 6, Bluetooth 5.3, Zigbee / Matter Bridge",
            "compatibility": "Android, iOS, Matter smart bulbs & plugs",
            "battery_details": "USB-C PD 15W powered + 3-hour backup UPS cell",
            "shipping_details": "Dispatched in shock-proof insulated packaging within 24h",
            "setup_guide": "1. Connect USB-C power. 2. Pair via Apna Smart Home on 2.4/5GHz Wi-Fi. 3. Say 'Hey Apna' to calibrate microphones.",
            "specs": [
                ("Compute", "Neural Processor", "Dual-Core ARM + 2 TOPS Edge NPU"),
                ("Audio", "Microphone Array", "4x MEMS Far-Field Canceling"),
                ("Memory", "RAM / Storage", "1GB LPDDR4 / 8GB eMMC"),
                ("Build", "Enclosure", "Anodized Matte Slate & Acoustic Mesh"),
            ],
            "faqs": [
                ("setup", "Does Voice Core Pro work during temporary internet drops?", "Basic alarms, local switch toggles, and timers operate locally over your LAN even when internet drops."),
            ],
        },
        {
            "sku": "AM-AI-PEN-02",
            "name": "Apna NoteSync AI Recorder Pen",
            "category_slug": "ai-productivity-gadgets",
            "brand_slug": "apna-market-ai-labs",
            "product_origin": "own_brand",
            "product_type": "Productivity Recorder",
            "original_price": Decimal("3999.00"),
            "discounted_price": Decimal("3299.00"),
            "stock_quantity": 25,
            "is_featured": True,
            "is_best_seller": True,
            "is_new_arrival": False,
            "warranty_months": 12,
            "return_policy": "returnable",
            "short_description": "Classroom & meeting AI audio recorder with noise isolation.",
            "description": "Slim pocket voice recorder built for students and professionals to capture clean lectures and meetings.",
            "ai_capabilities": "Directional lecture noise reduction, chapter auto-tagging",
            "use_cases": "University lectures, interview notes, field journalism",
            "connectivity": "Bluetooth 5.2, USB-C OTG",
            "compatibility": "Android, iOS, Windows, macOS",
            "battery_details": "18 hours continuous recording, 1.5h fast charge",
            "shipping_details": "Includes protective travel sleeve",
            "setup_guide": "Press top tactile slider once to record. Connect USB-C to transfer WAV/MP3 notes.",
            "specs": [
                ("Storage", "Internal Capacity", "64GB Flash"),
                ("Battery", "Recording Endurance", "Up to 18 Hours"),
                ("Weight", "Mass", "28g Aerospace Aluminum"),
            ],
            "faqs": [
                ("troubleshooting", "How do I export recordings to a laptop?", "Connect via included USB-C cable; it mounts as a standard removable drive."),
            ],
        },
        {
            "sku": "NS-RING-01",
            "name": "NeuroSense Pulse AI Smart Ring",
            "category_slug": "ai-wearables",
            "brand_slug": "neurosense",
            "product_origin": "third_party",
            "product_type": "AI Wearable Ring",
            "original_price": Decimal("8999.00"),
            "discounted_price": Decimal("7499.00"),
            "stock_quantity": 18,
            "is_featured": True,
            "is_best_seller": False,
            "is_new_arrival": True,
            "warranty_months": 12,
            "return_policy": "returnable",
            "short_description": "Titanium sleep staging, readiness scoring & heart trend tracker.",
            "description": "Lightweight titanium wearable ring with continuous optical PPG sensing and AI recovery insights.",
            "ai_capabilities": "Sleep stage classification, adaptive recovery score, anomaly trend alerts",
            "use_cases": "Sleep coaching, desk wellness tracking, step & cardio logs",
            "connectivity": "Bluetooth Low Energy 5.3",
            "compatibility": "Android 10+, iOS 15+",
            "battery_details": "Up to 6 days battery per charge + magnetic puck",
            "shipping_details": "Insured tech courier",
            "setup_guide": "Place ring on magnetic charger for 30 min, open NeuroSense app and scan QR card inside box.",
            "specs": [
                ("Sensors", "Biometrics", "Optical PPG, Skin Temp NTC, 3-Axis Accel"),
                ("Durability", "Water Resistance", "5 ATM (50 meters)"),
                ("Battery", "Endurance", "6 Days Typical"),
            ],
            "faqs": [],
        },
        {
            "sku": "RC-BOT-01",
            "name": "RoboCraft Edison Mini AI Rover",
            "category_slug": "ai-educational-devices",
            "brand_slug": "robocraft-india",
            "product_origin": "third_party",
            "product_type": "STEM Robotics Kit",
            "original_price": Decimal("4899.00"),
            "discounted_price": Decimal("3999.00"),
            "stock_quantity": 20,
            "is_featured": False,
            "is_best_seller": True,
            "is_new_arrival": True,
            "warranty_months": 12,
            "return_policy": "returnable",
            "short_description": "Programmable student AI vision rover with Python & block coding.",
            "description": "Hands-on STEM robotics kit for students under ₹5000 featuring line tracking, obstacle sonar, and edge camera.",
            "ai_capabilities": "Onboard color tracking, line following, ultrasonic obstacle avoidance",
            "use_cases": "Student robotics projects, coding workshops, STEM study",
            "connectivity": "Wi-Fi AP, USB-C Serial",
            "compatibility": "Chrome browser, Python 3, Windows, Linux, Android",
            "battery_details": "2600mAh Li-Ion removable pack (3h active run)",
            "shipping_details": "Pre-sorted compartment tray included",
            "setup_guide": "Charge Li-Ion pack, assemble snap chassis using illustrated card, open rover IP in browser IDE.",
            "specs": [
                ("Controller", "Board", "Dual-Core Microcontroller + Camera Module"),
                ("Sensors", "Navigation", "Ultrasonic + 3-Channel IR Array"),
                ("Battery", "Pack", "2600mAh Protected Li-Ion"),
            ],
            "faqs": [],
        },
        {
            "sku": "AA-BUDS-01",
            "name": "AeroAudio Neural ANC Earbuds",
            "category_slug": "smart-audio-devices",
            "brand_slug": "aeroaudio-tech",
            "product_origin": "third_party",
            "product_type": "Smart Audio Buds",
            "original_price": Decimal("3499.00"),
            "discounted_price": Decimal("2499.00"),
            "stock_quantity": 40,
            "is_featured": False,
            "is_best_seller": True,
            "is_new_arrival": False,
            "warranty_months": 12,
            "return_policy": "non_returnable",
            "short_description": "Adaptive call noise cancellation and low-latency study mode.",
            "description": "Everyday AI-tuned ANC wireless earbuds with crisp call clarity for busy commutes and online lectures.",
            "ai_capabilities": "AI call wind-noise suppression, adaptive ambient transparency",
            "use_cases": "Commuting, online classes, voice calls",
            "connectivity": "Bluetooth 5.3 Multipoint",
            "compatibility": "Android, iOS, Laptops",
            "battery_details": "7h buds + 28h USB-C case",
            "shipping_details": "Sealed retail pack",
            "setup_guide": "Open lid near phone to trigger Fast Pair popup.",
            "specs": [
                ("Drivers", "Acoustic Size", "11mm Dynamic Bio-Diaphragm"),
                ("ANC", "Depth", "Up to 40dB Adaptive"),
                ("Battery", "Total Playback", "35 Hours Combined"),
            ],
            "faqs": [],
        },
    ]

    default_shop = (
        db.query(Shop)
        .filter(Shop.is_deleted.is_(False), Shop.is_active.is_(True), Shop.approval_status == "approved")
        .order_by(Shop.id.asc())
        .first()
    )

    seeded_products = 0
    for item in products_spec:
        existing_p = db.query(Product).filter(Product.sku == item["sku"]).first()
        if existing_p:
            continue
        cat = cat_map[item["category_slug"]]
        brand = brand_map[item["brand_slug"]]
        prod = Product(
            category_id=cat.id,
            shop_id=None if item["product_origin"] == "own_brand" else (default_shop.id if default_shop else None),
            brand_id=brand.id,
            product_origin=item["product_origin"],
            product_type=item["product_type"],
            name=item["name"],
            slug=slugify(item["name"]),
            sku=item["sku"],
            short_description=item["short_description"],
            description=item["description"],
            ai_capabilities=item["ai_capabilities"],
            use_cases=item["use_cases"],
            connectivity=item["connectivity"],
            compatibility=item["compatibility"],
            battery_details=item["battery_details"],
            warranty_months=item["warranty_months"],
            shipping_details=item["shipping_details"],
            setup_guide=item["setup_guide"],
            original_price=item["original_price"],
            discounted_price=item["discounted_price"],
            stock_quantity=item["stock_quantity"],
            low_stock_threshold=5,
            is_active=True,
            is_featured=item["is_featured"],
            is_best_seller=item["is_best_seller"],
            is_new_arrival=item["is_new_arrival"],
            return_policy=item["return_policy"],
        )
        db.add(prod)
        db.flush()
        for idx, (sgrp, skey, sval) in enumerate(item["specs"]):
            db.add(
                ProductSpecification(
                    product_id=prod.id,
                    spec_group=sgrp,
                    spec_key=skey,
                    spec_value=sval,
                    display_order=idx,
                )
            )
        for idx, (ftag, fq, fa) in enumerate(item["faqs"]):
            db.add(
                ProductFAQ(
                    product_id=prod.id,
                    category_tag=ftag,
                    question=fq,
                    answer=fa,
                    display_order=idx,
                    is_active=True,
                )
            )
        seeded_products += 1

    launches_seed = [
        {
            "name": "Apna Vision Desk Dock AI",
            "slug": "apna-vision-desk-dock-ai",
            "tagline": "Posture coaching & ambient focus display with local privacy shutter.",
            "concept_description": "Compact desk dock engineered by Apna Market AI Labs with a physical hardware lens cover.",
            "ai_highlights": "Local pose reminders, ambient light calibration, distraction blocker timer",
            "launch_status": "prototype",
            "expected_launch_date": date.today() + timedelta(days=90),
            "estimated_price": Decimal("5999.00"),
            "is_own_innovation": True,
        },
        {
            "name": "Apna Sense Air Monitor Node",
            "slug": "apna-sense-air-monitor-node",
            "tagline": "Predictive indoor PM2.5, CO2 & Matter smart purifier trigger.",
            "concept_description": "Ultra-quiet room telemetry module connecting directly with Apna Voice Core Pro.",
            "ai_highlights": "Ventilation trend alerts, automated Matter relay control",
            "launch_status": "coming_soon",
            "expected_launch_date": date.today() + timedelta(days=45),
            "estimated_price": Decimal("2999.00"),
            "is_own_innovation": True,
        },
    ]
    for ldata in launches_seed:
        if not db.query(ProductLaunch).filter(ProductLaunch.slug == ldata["slug"]).first():
            db.add(
                ProductLaunch(
                    **ldata,
                    brand_id=brand_map["apna-market-ai-labs"].id,
                    category_id=cat_map["our-own-ai-products"].id,
                    is_active=True,
                )
            )

    db.commit()
    return {
        "categories": len(cat_map),
        "brands": len(brand_map),
        "new_products_added": seeded_products,
    }


def main() -> None:
    db = SessionLocal()
    try:
        res = seed_ai_catalog(db)
        print("AI catalog seeded:", res)
    finally:
        db.close()


if __name__ == "__main__":
    main()
