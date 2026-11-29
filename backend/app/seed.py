from sqlalchemy.orm import Session

from app.models import DemandRequest, Product, Shop

LODHA_LOCALITIES = [
    "Lodha Heaven · Phase 1",
    "Lodha Heaven · Phase 2",
    "Lodha Heaven · Galleria Market",
    "Lodha Heaven · Casa Rio Gate",
]


def seed_if_empty(db: Session) -> None:
    """Populate realistic Lodha Heaven neighborhood shops and instant products once."""
    if db.query(Shop).count() > 0:
        return

    shops = [
        Shop(
            id=1,
            name="Patel Fresh Mart",
            slug="patel-fresh-mart",
            owner_name="Mahesh Patel",
            phone="9820112233",
            locality="Lodha Heaven · Phase 1",
            address="Shop 4, Tower A Ground, Lodha Heaven",
            category="Kirana & Dairy",
            eta_mins=9,
            paytm_upi_id="patelfresh.mock@paytm",
            is_open=True,
            rating_tenths=49,
            badge_text="9-min Gate Delivery",
        ),
        Shop(
            id=2,
            name="Heaven Bake & Dairy",
            slug="heaven-bake-dairy",
            owner_name="Sunita Deshmukh",
            phone="9820445566",
            locality="Lodha Heaven · Galleria Market",
            address="Shop 12, Galleria Arcade, Lodha Heaven",
            category="Bakery & Café",
            eta_mins=12,
            paytm_upi_id="heavenbake.mock@paytm",
            is_open=True,
            rating_tenths=48,
            badge_text="Fresh Oven Batches",
        ),
        Shop(
            id=3,
            name="Sharma Print & Stationery",
            slug="sharma-print-stationery",
            owner_name="Ramesh Sharma",
            phone="9876500001",
            locality="Lodha Heaven · Casa Rio Gate",
            address="Shop 2, Near College & Main Gate, Lodha Heaven",
            category="Stationery & Print",
            eta_mins=14,
            paytm_upi_id="sharmaprint.mock@paytm",
            mitra_merchant_id=1,
            mitra_campaign_slug="college-fest-tshirts",
            is_open=True,
            rating_tenths=49,
            badge_text="Mitra Verified Partner",
        ),
        Shop(
            id=4,
            name="Kisan Greens Express",
            slug="kisan-greens-express",
            owner_name="Vikram More",
            phone="9820778899",
            locality="Lodha Heaven · Phase 2",
            address="Stall 7, Phase 2 Gate, Lodha Heaven",
            category="Fruits & Veggies",
            eta_mins=10,
            paytm_upi_id="kisangreens.mock@paytm",
            is_open=True,
            rating_tenths=47,
            badge_text="Morning Farm Pick",
        ),
    ]
    db.add_all(shops)
    db.flush()

    products = [
        # Patel Fresh Mart (id=1)
        Product(shop_id=1, name="Amul Taaza Toned Milk", category="Dairy & Bread", unit_label="500 ml", price_paise=2800, mrp_paise=2900, stock_qty=40, emoji="🥛"),
        Product(shop_id=1, name="Amul Masti Dahi Cup", category="Dairy & Bread", unit_label="400 g", price_paise=3500, mrp_paise=3800, stock_qty=24, emoji="🥣"),
        Product(shop_id=1, name="Aashirvaad Shudh Chakki Atta", category="Atta & Staples", unit_label="5 kg", price_paise=24500, mrp_paise=27500, stock_qty=18, emoji="🌾"),
        Product(shop_id=1, name="Maggi 2-Minute Masala Noodles", category="Snacks & Instant", unit_label="4-pack", price_paise=5600, mrp_paise=6000, stock_qty=35, emoji="🍜"),
        Product(shop_id=1, name="Lay's India's Magic Masala", category="Snacks & Instant", unit_label="50 g", price_paise=2000, mrp_paise=2000, stock_qty=50, emoji="🥔"),
        Product(shop_id=1, name="Cold Brew Iced Coffee", category="Beverages", unit_label="250 ml", price_paise=6500, mrp_paise=8000, stock_qty=22, emoji="🧋"),
        # Heaven Bake & Dairy (id=2)
        Product(shop_id=2, name="Artisan Whole Wheat Loaf", category="Dairy & Bread", unit_label="400 g", price_paise=5500, mrp_paise=6500, stock_qty=16, emoji="🍞"),
        Product(shop_id=2, name="Fresh Malai Paneer", category="Dairy & Bread", unit_label="200 g", price_paise=9200, mrp_paise=10500, stock_qty=20, emoji="🧀"),
        Product(shop_id=2, name="Hot Veg Samosa Box", category="Bakery & Café", unit_label="4 pcs", price_paise=8000, mrp_paise=9600, stock_qty=15, emoji="🥟"),
        Product(shop_id=2, name="Belgian Dark Choco Brownie", category="Bakery & Café", unit_label="1 pc", price_paise=9500, mrp_paise=12000, stock_qty=14, emoji="🍫"),
        # Sharma Print & Stationery (id=3)
        Product(shop_id=3, name="Classmate Spiral Notebook A4", category="Stationery & Print", unit_label="240 pages", price_paise=11000, mrp_paise=13500, stock_qty=30, emoji="📓"),
        Product(shop_id=3, name="Pilot G2 Gel Pens", category="Stationery & Print", unit_label="Pack of 3", price_paise=15000, mrp_paise=18000, stock_qty=25, emoji="🖊️"),
        Product(shop_id=3, name="Express Colour Printout Pack", category="Stationery & Print", unit_label="10 A4 sheets", price_paise=9900, mrp_paise=15000, stock_qty=90, emoji="🖨️"),
        # Kisan Greens Express (id=4)
        Product(shop_id=4, name="Fresh Coriander & Mint Combo", category="Fruits & Veggies", unit_label="200 g", price_paise=2500, mrp_paise=3500, stock_qty=30, emoji="🌿"),
        Product(shop_id=4, name="Desi Hybrid Tomatoes", category="Fruits & Veggies", unit_label="500 g", price_paise=3200, mrp_paise=4200, stock_qty=40, emoji="🍅"),
        Product(shop_id=4, name="Robusta Bananas", category="Fruits & Veggies", unit_label="6 pcs", price_paise=4500, mrp_paise=5500, stock_qty=28, emoji="🍌"),
        Product(shop_id=4, name="Nashik Red Onions", category="Fruits & Veggies", unit_label="1 kg", price_paise=4800, mrp_paise=6000, stock_qty=35, emoji="🧅"),
    ]
    db.add_all(products)

    db.add(
        DemandRequest(
            query_text="Need 30 customized Lodha Heaven cricket jersey tees for Sunday society league",
            locality="Lodha Heaven · Phase 1",
            customer_name="Rohan (Tower C)",
            synced_to_mitra=False,
            mitra_merchant_id=1,
            sync_note="Ready to sync with Paytm Mitra X-RAY",
        )
    )
    db.commit()
