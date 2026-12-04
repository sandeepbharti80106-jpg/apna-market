"""Idempotent demo catalog seeder for Grocery, Hardware, and Gift (12+ items each)."""

from decimal import Decimal
from pathlib import Path
import sys

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app.database import SessionLocal
from app.models.banner import Banner
from app.models.category import Category
from app.models.product import InventoryTransaction, Product
from app.utils.helpers import slugify

CATALOG_SEED = {
    "Grocery": [
        ("India Gate Basmati Rice 1kg", "150.00", "118.00", 40),
        ("Tata Sampann Toor Dal 1kg", "195.00", "159.00", 35),
        ("Aashirvaad Whole Wheat Atta 5kg", "285.00", "239.00", 30),
        ("Fortune Mustard Oil 1L", "210.00", "169.00", 45),
        ("Tata Salt Vacuum Evaporated 1kg", "30.00", "27.00", 80),
        ("Amul Pure Cow Ghee 500ml", "360.00", "325.00", 25),
        ("Taj Mahal Assam Tea 250g", "175.00", "145.00", 50),
        ("Nescafe Classic Coffee 100g", "320.00", "275.00", 28),
        ("Organic Raw Honey 500g", "299.00", "229.00", 22),
        ("California Roasted Almonds 250g", "350.00", "269.00", 30),
        ("Kashmiri Rajma Chitra 1kg", "190.00", "149.00", 32),
        ("Turmeric & Coriander Combo 400g", "140.00", "105.00", 42),
    ],
    "Hardware": [
        ("Taparia Forged Claw Hammer", "420.00", "329.00", 18),
        ("8-Piece Precision Screwdriver Set", "399.00", "299.00", 24),
        ("Heavy Duty Adjustable Wrench 10-inch", "480.00", "369.00", 15),
        ("3-Meter Steel Measuring Tape", "180.00", "129.00", 50),
        ("Insulated Combination Plier 8-inch", "290.00", "219.00", 27),
        ("LED Rechargeable Work Torch", "650.00", "489.00", 20),
        ("12-Socket Chrome Spanner Kit", "899.00", "699.00", 12),
        ("Cordless Electric Drill Driver 12V", "2499.00", "1899.00", 8),
        ("Stainless Steel Padlock 50mm", "260.00", "199.00", 40),
        ("Heavy Duty Utility Knife Pack", "160.00", "115.00", 45),
        ("Waterproof Extension Power Strip", "599.00", "449.00", 26),
        ("Anti-Slip Nitrile Work Gloves", "220.00", "159.00", 60),
    ],
    "Gift": [
        ("Artisan Brass Diya Gift Box", "599.00", "449.00", 22),
        ("Luxury Dry Fruit Celebration Hamper", "999.00", "749.00", 16),
        ("Scented Soy Candle Trio Set", "699.00", "499.00", 25),
        ("Handcrafted Ceramic Coffee Mug Duo", "499.00", "369.00", 30),
        ("Leatherette Executive Journal & Pen", "549.00", "399.00", 28),
        ("Festive Chocolate Truffle Assortment", "450.00", "349.00", 35),
        ("Indoor Lucky Bamboo Glass Planter", "399.00", "299.00", 20),
        ("Printed Greeting Card & Ribbon Kit", "199.00", "149.00", 55),
        ("Rosewood Desk Organizer Stand", "799.00", "599.00", 14),
        ("Assorted Herbal Tea Sampler Box", "649.00", "479.00", 24),
        ("Customized Metal Keychain Gift Pack", "299.00", "219.00", 40),
        ("Miniature Musical Keepsake Box", "899.00", "679.00", 12),
    ],
}


def seed_storefront() -> None:
    """Create initial Grocery, Hardware, and Gift categories, 36 products, and banners."""
    with SessionLocal() as db:
        if db.query(Banner).filter(Banner.is_deleted.is_(False)).count() == 0:
            db.add_all(
                [
                    Banner(
                        title="Apna Market Grand Savings",
                        subtitle="Up to 35% off daily Grocery, Hardware tools & curated Gifts",
                        badge_text="UP TO 35% OFF",
                        image_url="/static/customer/images/banner-placeholder.svg",
                        link_url="/products",
                        display_order=1,
                        is_active=True,
                    ),
                    Banner(
                        title="Free Delivery Above ₹499",
                        subtitle="Pay securely via Razorpay UPI/Cards or Cash on Delivery",
                        badge_text="FREE SHIPPING",
                        image_url="/static/customer/images/banner-placeholder.svg",
                        link_url="/products",
                        display_order=2,
                        is_active=True,
                    ),
                ]
            )

        for order_idx, (cat_name, items) in enumerate(CATALOG_SEED.items(), start=1):
            cat = db.query(Category).filter(Category.slug == cat_name.lower()).first()
            if not cat:
                cat = Category(
                    name=cat_name,
                    slug=cat_name.lower(),
                    description=f"Shop quality {cat_name.lower()} items at Apna Market.",
                    display_order=order_idx,
                    is_active=True,
                )
                db.add(cat)
                db.flush()

            for item_idx, (name, orig, disc, stock) in enumerate(items, start=1):
                slug = slugify(name)
                if db.query(Product).filter(Product.slug == slug).first():
                    continue
                prod = Product(
                    category_id=cat.id,
                    name=name,
                    slug=slug,
                    sku=f"{cat_name[:3].upper()}-{item_idx:03d}",
                    short_description=f"Authentic {name} from Apna Market.",
                    description=f"Quality checked {name} in {cat_name}. Fast doorstep delivery.",
                    original_price=Decimal(orig),
                    discounted_price=Decimal(disc),
                    stock_quantity=stock,
                    low_stock_threshold=10,
                    is_active=True,
                    is_featured=(item_idx <= 4),
                )
                db.add(prod)
                db.flush()
                db.add(
                    InventoryTransaction(
                        product_id=prod.id,
                        change_type="initial_stock",
                        quantity_delta=stock,
                        previous_stock=0,
                        new_stock=stock,
                        note="Seeded catalog initial stock",
                    )
                )

        db.commit()
    print("Apna Market catalog seeded successfully.")


if __name__ == "__main__":
    seed_storefront()
