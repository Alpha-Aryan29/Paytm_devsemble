# Paytm Mitra: 3-minute live demo

**Story.** Sharma Print Studio, a print shop near a college, keeps getting asked for fest T-shirts it doesn't sell.
Mitra hears that demand (X-RAY), prices it (Studio), tests it with **paid reservations** before printing anything
(storefront + UPI advance token), and only lets the shop launch when the **launch gate** (plain Python, never the AI)
says demand, margin, cash and capacity all work.

Reference numbers you will see: price ₹499, variable cost ₹220, fixed cost ₹5,000 → ₹279 per shirt,
break-even 18, +20% buffer → 22. 58 paid before the demo + 2 live = 60 vs capacity 50 → **blocked**.
Extend by 1 day → green → launch → **₹11,740** contribution.

Everything runs offline. No API key and no internet are needed; payments are always mocked (`ENV=MOCK`).

---

## Before you go on stage (5 minutes)

**Hardware:** laptop + one phone on the **same Wi-Fi**. If the venue Wi-Fi blocks devices from seeing each other
(common on campus/guest networks), turn on the phone's hotspot and join the laptop to it.

1. Start everything (resets the data, builds, serves on the Wi-Fi address):
   - Windows: `powershell -ExecutionPolicy Bypass -File scripts\dev.ps1 demo`
   - macOS/Linux: `make demo`

   It prints two URLs. The **dashboard** is `http://localhost:4173`. The **phone storefront** is
   `http://<laptop-ip>:4173/c/college-fest-tshirts`.
2. On the laptop open `http://localhost:4173` and log in (`sharma@printstudio.com` / `sharma123`, prefilled).
3. Click **🔊 Enable sound** (top right). You should hear "Mitra soundbox chalu hai". Turn the laptop volume up.
   *Browsers only allow sound after a click, so this step is required.*
4. On the phone open the storefront URL (or scan the QR from step 6 of the script beforehand to make sure it loads).
   If it doesn't load, see **Phone can't connect** below.
5. Put the dashboard on the projector. Keep the phone ready to mirror or hold up to the camera.

**First run on Windows only:** if a "Windows Defender Firewall" pop-up appears for Python or Node, allow it, or the
phone can't connect. To check or open the ports yourself (admin PowerShell, your decision):
```powershell
New-NetFirewallRule -DisplayName "Mitra demo" -Direction Inbound -Protocol TCP -LocalPort 4173,8000 -Action Allow -Profile Private,Public
```
Remove it after the event with `Remove-NetFirewallRule -DisplayName "Mitra demo"`.

---

## The script (3:00)

| Time | Click | Say |
|---|---|---|
| **0:00 – 0:25** | **Opportunities** tab → **Demo voice note** (or **● Record** and speak in Hindi/Hinglish if a Gemini key is set). | "Sharma ji gets requests on WhatsApp and voice notes all day. Mitra listens. This NSS coordinator just asked for 40 tees, 25 hoodies and 15 mugs." The transcript appears; cards light up **+1 new evidence 🎙️**. |
| **0:25 – 0:45** | On **College Fest & Society Custom T-Shirts** click **Inspect Evidence**: the voice request is on top, marked **NEW**. Close. | "Every opportunity links to the real messages behind it. No made-up demand." |
| **0:45 – 1:05** | **Convert to Campaign Draft** → Studio opens. Drag **Expected cancellations** to ~10%. Tick **I've checked these costs** → **Save to campaign**. | "₹499, ₹220 cost, ₹5,000 setup: break-even 18 shirts, 22 with a safety buffer. If 10% cancel, I need 25 bookings. This is Python, not the AI." |
| **1:05 – 1:20** | **Launch gate** tab → **Publish storefront**. Point at **Share on WhatsApp** (English/हिंदी switch, QR, **Download poster**). | "One click puts it live, with a WhatsApp message in English and Hindi, a QR and a poster for the notice board." |
| **1:20 – 1:30** | Campaign picker (top of the tab) → **College Fest 2026 T-Shirt**. | "Let's skip ahead two days. This is the same campaign after it was shared: 58 students have already paid a ₹50 token." |
| **1:30 – 2:00** | **Phone:** open the storefront, tap **हिंदी** then **English**, pick **M**, quantity **2**, name + number, tick the box, **Reserve 2 · pay ₹100 token** → the mock **Paytm UPI** screen → **Simulate payment success**. | "Students reserve on their phone and pay a small UPI token, so we count real commitment, not likes." Within ~3 s the laptop says **"Naya booking. 2 T-shirt. 998 rupaye."** and a toast appears. |
| **2:00 – 2:20** | Laptop, **Launch gate**: show **❌ Capacity by the deadline**: "60 reserved but capacity is 50 by the deadline. Extend the deadline by 1 day(s)…". Click **Extend deadline by 1 day**. Everything turns ✅. | "Demand is great, but the gate stops Sharma ji promising 60 shirts he can't print in a day. One click fixes it." |
| **2:20 – 2:40** | **Launch campaign**. Scroll to **Supplier order**: "60 blank …: S 10, M 20, L 20, XL 10. Needed by …" → **Send on WhatsApp**. Show the **Production plan** (50 + 10 over two days). | "Launch locks the numbers and writes the blank-stock order from paid sizes only: exact quantities, ready for WhatsApp." |
| **2:40 – 3:00** | **Contribution report**: Net contribution **₹11,740**, tokens collected, balance due at pickup. | "₹11,740 earned on a product he didn't sell last week, with zero inventory risk. That's Mitra." |

**One-line close:** "Customers asked, Mitra listened, students pre-paid, the gate kept it safe. Then we printed."

### Optional beats (if a judge asks, ~20 s each)

- **Supplier quote approval (after launch):** Launch gate tab → *Supplier order* → **📩 Demo: simulate supplier reply**.
  A notification slides in: supplier rate ₹209/tee (5% bulk discount), total, **profit at this rate vs plan** and margin,
  with **Approve / Reject**. Approval is blocked if the rate would lose money; *Reject* gets a re-quote one rupee lower.

- **Natural voice:** with `ENABLE_ELEVENLABS=true` and a key on the server, the soundbox speaks bookings in a natural
  Hindi voice (badge **✨ AI voice** next to the soundbox controls). If the voice service is slow or down it silently
  falls back to the browser voice, so the alert is never missed.

- **"What if nobody books?"** Launch gate tab → *Demo tools: auto-refund guarantee* → **Simulate deadline now**
  (only on a campaign whose gate is failing). Every paid token is refunded through the mock adapter and the
  storefront shows "This batch did not go ahead". The storefront also shows the 🛡️ 100% auto-refund badge.
  Reset the demo afterwards.
- **"What if the shop can't afford the batch?"** Launch gate tab → campaign picker → **Winter Hoodie Pre-order**.
  40 paid, but cash needed ₹26,000 vs ₹20,000 budget. The *Paytm Merchant Finance · demo* card offers exactly
  ₹6,000 (limit 35% of the ₹35,960 paid order value). **Accept** → cash gate turns green. Labelled demo; no lending API.
- **"Is one loud customer inflating demand?"** Opportunity cards show "N messages from M customers" (senders are
  stored only as a hash) and "Close bookings by 08 Dec" worked back from the event date in the enquiries.

---

## If something goes wrong live

| Problem | Do this |
|---|---|
| **Phone can't connect** | Check the phone is on the same Wi-Fi/hotspot as the laptop and open `http://<laptop-ip>:4173/c/college-fest-tshirts` (the IP printed at start; `dev.ps1 lan-url` prints it again). If it still fails, use a second browser window on the laptop for the "phone" part. Everything else is identical. |
| **No sound** | Click **🔊 Enable sound** again (it resets on page reload), check volume, or use **Test**. The toast still appears. |
| **Toast/booking not appearing** | It updates every 3 s. Wait a moment; switching to the **Reservations** tab also shows it (Paid / Awaiting token). |
| **Recording fails / no mic** | Use **Demo voice note**. Without a Gemini key, a recording is replaced by the demo transcript anyway (the app says so on screen). |
| **Need to start over** | Stop the servers and run the demo command again, or run `scripts\dev.ps1 reset-demo` / `make reset-demo` and reload both screens. On the phone tap **Make another booking** / **Start a different booking**. |
| **Something is broken** | Turn that feature off in `backend/.env` (table below) and restart. The rest of the demo still works. |

## Feature flags (`backend/.env`, all `true` by default)

| Flag | Switches off |
|---|---|
| `FEATURE_LIVE_DASHBOARD` | 3-second live polling on the dashboard |
| `FEATURE_UPI_TOKEN` | Pay-first flow (reservations confirm instantly instead) |
| `FEATURE_SOUNDBOX` | Spoken booking alerts and toasts |
| `FEATURE_BULK_ORDER` | Group order (class rep) on the storefront |
| `FEATURE_VOICE` | Voice-note input to X-RAY |
| `FEATURE_WHATSAPP_IMPORT` | WhatsApp chat import to X-RAY |
| `FEATURE_SHARE_KIT` | Share message, QR and poster |
| `FEATURE_SUPPLIER_MESSAGE` | Supplier order message after launch |
| `FEATURE_HINDI` | English/हिंदी switch on the storefront |
| `FEATURE_AUTO_REFUND` | Deadline auto-refund, refund badge and *Simulate deadline* tool |
| `FEATURE_WORKING_CAPITAL` | Demo working-capital card on the cash gate |
| `FEATURE_SENDER_DEDUP` | "N messages from M customers" (hashed senders) |
| `FEATURE_EVENT_DATE` | Event date + suggested booking cutoff on opportunities |
| `AI_ENABLED` | All Gemini calls (deterministic fallbacks everywhere) |

## Notes for judges' questions

- **Is the AI deciding anything?** No. The AI only transcribes, extracts text and writes copy. Prices, break-even, the gate,
  quantities and the supplier order are computed in `backend/app/engine/` with integer paise and covered by tests.
  AI wording is rejected if it changes any number.
- **Is the payment real?** No: it's a clearly labelled mock (`ENV=MOCK`, "Demo payment"). The QR's payee is deliberately
  invalid. No real Paytm API is called.
- **What stops overselling?** Each reservation claims spots in one conditional database update; a test fires 20 parallel
  bookings at a 5-spot campaign and exactly 5 succeed.
- **Why publish a fresh draft and then switch campaigns?** Collecting 58 real bookings takes days, not 3 minutes.
  The demo shows publishing on a new draft, then the already-running campaign, rather than faking bookings on stage.
