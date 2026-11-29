# Mitra Local — Hyperlocal Blinkit/Zepto Storefront Synced with Paytm Mitra

A separate, conflict-free hyperlocal quick-commerce companion app built in `Mitra_Local/` (backend `:8001`, frontend `:5174`) that syncs over HTTP with `Paytm_devsemble` (`:8000` / `:5173`).

## What's Inside

1. **Customer Quick-Commerce Storefront (`/`)**
   - Locality selector (`Lodha Heaven · Phase 1`, `Phase 2`, `Galleria Market`, `Casa Rio Gate`) with 9–14 min ETA badges.
   - Instant search, category pills, and clickable neighborhood shop cards.
   - Dense quick-commerce product grid with real photo thumbnails, tactile `ADD` / `− qty +` steppers and floating bottom cart bar.
   - Swipeable Cart Drawer with Mock Paytm UPI checkout (`ENV=MOCK`) and live order status tracker.
   - **Live Paytm Mitra Pre-Order Drops**: pulls active pre-order campaigns from `Paytm_devsemble` (`:8000`) and lets residents reserve + pay ₹50 advance tokens directly.
   - **Unmet Demand Sync ("Ask Shops")**: resident requests sync straight into `Paytm_devsemble` X-RAY (`POST /api/opportunities/import/whatsapp`).

2. **Shopkeeper Portal (`/shopkeeper`)**
   - **📸 Gemini Multimodal Vision AI Scanner**: snap a photo via phone camera (`capture="environment"`) or upload/select a 1-click sample photo; automatically detects product title, category, pack unit, MRP, price, stock, emoji, and highlights.
   - **1-Click Live Publish**: Review AI-detected details and instantly post live to the public customer marketplace.
   - **Self-listing onboarding**: register any local shop with locality, ETA, Mock Paytm UPI ID, and optional Paytm Mitra Merchant ID.
   - **Product catalog manager**: edit/delete items, bulk-paste WhatsApp price lists, toggle visibility, and top up stock.
   - **Live Order Inbox + Paytm Soundbox alerts**: real-time incoming orders with chime + Hindi voice announcement and `Pack -> Out for Delivery -> Delivered` controls.
   - **Paytm Mitra Sync console**: monitor `:8000` connection, synced drops, and resident demand signals.

3. **Super Admin Console (`/admin`)**
   - **Full Product Moderation Suite**: Search & filter products across all registered shops by keyword, shop, or stock status.
   - **Product Editor Drawer**: Edit product names, categories, pack sizes, selling prices, MRPs, stock levels, descriptions, and photo URLs.
   - **Shop Moderation**: Approve, suspend, feature, or remove registered shops and inspect their real-time GMV and orders.

## Live Deployment (Firebase Hosting)

- **Production URL (Primary)**: [https://paytm-mitra.web.app](https://paytm-mitra.web.app)
- **Secondary Mirror**: [https://blink-mitra.web.app](https://blink-mitra.web.app)
- **Super Admin Credentials**: `admin@mitralocal.in` / `admin123`

## Quickstart (Windows PowerShell)

```powershell
powershell -ExecutionPolicy Bypass -File scripts\dev.ps1 install
powershell -ExecutionPolicy Bypass -File scripts\dev.ps1 test
```

Run backend (`:8001`) and frontend (`:5174`) in separate terminals or via daemons:
- Customer Storefront (Mobile Blinkit UI): `http://localhost:5174`
- Categories Split View: `http://localhost:5174/?view=categories`
- Shopkeeper Portal: `http://localhost:5174/shopkeeper`
- Super Admin Console: `http://localhost:5174/admin` (`admin@mitralocal.in` / `admin123`)
- API Docs: `http://localhost:8001/docs`
