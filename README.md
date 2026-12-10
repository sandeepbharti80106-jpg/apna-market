# Apna Market — Single-Seller E-Commerce Web Application

**Apna Market** is a production-oriented single-seller e-commerce platform built with **FastAPI**, **PostgreSQL**, **SQLAlchemy 2.0**, **Alembic**, **Jinja2**, **Argon2id**, **JWT + HttpOnly cookies + CSRF protection**, **Pillow**, and **Razorpay** integration.

It serves two cleanly separated interfaces under a single backend application:
- **Customer Website** (`https://apnamarket.com/`): Wireframe-inspired homepage featuring a full-width promotional banner carousel and three rounded category sections (**Grocery**, **Hardware**, **Gift**), each displaying a 4-column desktop grid of 12 products with View More links, catalog filtering, cart, wishlist, checkout (Razorpay + COD), OTP verification, and order tracking.
- **Admin Dashboard** (`https://apnamarket.com/admin`): Completely separate owner interface with its own stylesheet, JavaScript, sidebar navigation, isolated `admin_users` authentication, KPI overview, product/image/stock CRUD, category management, banner uploads, customer activation controls, order lifecycle management, and daily/monthly sales analytics.

---

## 1. Architecture & Directory Layout

```text
apna Market/
├── app/
│   ├── main.py                   # FastAPI factory, security headers, CORS, static/uploads mounts
│   ├── config.py                 # Environment-backed Pydantic Settings (PostgreSQL default)
│   ├── database.py               # SQLAlchemy engine, SessionLocal, get_db dependency
│   ├── models/                   # 16 normalized ORM tables with Decimal financials & soft deletes
│   ├── schemas/                  # Pydantic v2 validation & response models
│   ├── routers/
│   │   ├── customer/             # Customer pages + auth, products, cart, wishlist, orders, profile APIs
│   │   └── admin/                # Admin pages + auth, dashboard, CRUD, orders, customers, banners, reports APIs
│   ├── services/                 # Business logic (auth, catalog, cart, wishlist, order, Razorpay, email, inventory, reports)
│   ├── dependencies/             # Strict RBAC separation (customer vs admin) and CSRF protection
│   ├── templates/                # Separate Jinja2 templates for customer/ and admin/
│   ├── static/                   # Separate CSS/JS/images for customer/ and admin/
│   └── utils/                    # Argon2/JWT/CSRF security, rate limiting, Pillow image validation, SMTP email
├── alembic/                      # Database migration environment and version scripts
├── deploy/                       # Production Nginx HTTPS reverse proxy config
├── scripts/                      # Protected admin bootstrap CLI & idempotent catalog seeder
├── tests/                        # Pytest suite covering Phases 1–10
├── uploads/                      # Validated user-uploaded product, category, and banner images
├── .env.example                  # Environment variable template
├── requirements.txt              # Python dependencies
├── Dockerfile                    # Production container definition
├── docker-compose.yml            # PostgreSQL 16 + FastAPI stack
└── gunicorn_conf.py              # Production ASGI worker configuration
```

---

## 2. Database Schema (16 Normalized Tables)

1. `users` — Customer accounts (Argon2id password hashes, email verification, soft delete)
2. `admin_users` — Isolated store owner/admin table (no public registration)
3. `categories` — Store categories (`Grocery`, `Hardware`, `Gift`, etc.)
4. `products` — Products with `Numeric(12, 2)` pricing, check constraints, and stock quantities
5. `product_images` — Product gallery images validated by Pillow
6. `banners` — Homepage promotional banners
7. `carts` / `cart_items` — Persistent customer shopping carts
8. `wishlists` / `wishlist_items` — Customer wishlists
9. `addresses` — Customer delivery addresses
10. `orders` / `order_items` — Immutable order and shipping/pricing snapshots
11. `payments` — Razorpay & COD payment transactions and refund states
12. `email_otps` — HMAC-hashed 6-digit OTPs with expiration and attempt limits
13. `inventory_transactions` — Full stock audit trail (creation, manual adjustment, order deduction, cancellation restore)

---

## 3. Local Development Setup

### Prerequisites
- Python 3.12+ (tested on Python 3.14.4)
- PostgreSQL 15+ (default database; configurable via `DATABASE_URL` in `.env`)

### Step 1: Create Virtual Environment & Install Dependencies

On Windows PowerShell:
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

On Linux/macOS:
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### Step 2: Configure Environment Variables

Copy `.env.example` to `.env` and update values:
```powershell
Copy-Item .env.example .env
```

Key environment variables:
- `DATABASE_URL`: Default `postgresql+psycopg://postgres:postgres@localhost:5432/apna_market`
- `SECRET_KEY` and `CSRF_SECRET_KEY`: Strong random 32+ character secrets
- `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET`, `RAZORPAY_WEBHOOK_SECRET`: Razorpay Test Mode keys (`rzp_test_...`)
- `EMAIL_BACKEND`: `console` for local logging or `smtp` for live SMTP delivery

### Step 3: Run Alembic Database Migrations

Create the `apna_market` database in PostgreSQL, then run:
```powershell
alembic upgrade head
```

### Step 4: Bootstrap the Initial Admin Account (Protected CLI)

Public admin registration is disabled by design. Create the initial store owner securely:
```powershell
python scripts/bootstrap_admin.py --email owner@apnamarket.com --name "Store Owner"
```
(It prompts securely for a password of at least 10 characters, or reads `BOOTSTRAP_ADMIN_EMAIL` / `BOOTSTRAP_ADMIN_PASSWORD` from `.env` during initial setup.)

### Step 5: Seed Sample Catalog (Optional)

Populate **Grocery**, **Hardware**, and **Gift** with 12 products each (36 products total) and promotional banners:
```powershell
python scripts/seed_data.py
```

### Step 6: Start the Application

```powershell
uvicorn app.main:app --reload
```

- **Customer Storefront**: http://127.0.0.1:8000/
- **Admin Dashboard**: http://127.0.0.1:8000/admin
- **Swagger UI (non-production)**: http://127.0.0.1:8000/docs
- **Health Check**: http://127.0.0.1:8000/health

---

## 4. Running Automated Tests

All tests use isolated temporary databases via Pytest and FastAPI `TestClient`:
```powershell
pytest
```

---

## 5. URL & API Routing Reference

### Customer Pages
- `GET /` — Wireframe homepage (banners + Grocery, Hardware, Gift 4-column grids of 12 products)
- `GET /products` — Catalog search, category/price filters, sorting, pagination
- `GET /products/{product_id}` — Product detail gallery, stock status, related products
- `GET /categories/{category_id}` — Category catalog view
- `GET /cart`, `GET /wishlist`, `GET /checkout`, `GET /profile`, `GET /my-orders`
- `GET /login`, `GET /register`, `GET /verify-email`, `GET /forgot-password`

### Admin Pages
- `GET /admin`, `GET /admin/login`, `GET /admin/dashboard`
- `GET /admin/products`, `GET /admin/products/add`, `GET /admin/products/{product_id}/edit`
- `GET /admin/categories`, `GET /admin/orders`, `GET /admin/customers`, `GET /admin/banners`, `GET /admin/reports`

### REST API Prefixes
- `/api/auth/*` — Customer registration, login, logout, OTP verification, forgot/reset password
- `/api/products/*` & `/api/categories/*` — Public catalog & search APIs
- `/api/cart/*` & `/api/wishlist/*` — Cart & wishlist management
- `/api/orders/*` & `/api/payments/*` — COD checkout, Razorpay order creation, backend HMAC-SHA256 verification, failure handling, webhooks
- `/api/profile/*` — Profile, password change, and delivery address CRUD
- `/api/admin/*` — Protected admin APIs (`require_admin`)

---

## 6. Production Deployment Guide

1. **Managed PostgreSQL**: Provision PostgreSQL (e.g., AWS RDS, Supabase, Render Postgres) and set `DATABASE_URL=postgresql+psycopg://<user>:<pass>@<host>:5432/<db>?sslmode=require`.
2. **Production `.env`**:
   - Set `APP_ENV=production`, `DEBUG=false`, `COOKIE_SECURE=true`
   - Set `BASE_URL=https://apnamarket.com` and `CORS_ORIGINS=["https://apnamarket.com"]`
   - Provide strong random 64-character `SECRET_KEY` and `CSRF_SECRET_KEY`
   - Set live/test Razorpay credentials and SMTP credentials (`EMAIL_BACKEND=smtp`)
3. **Database Migrations**: Run `alembic upgrade head` before starting application workers.
4. **ASGI Server & Reverse Proxy**:
   - Start FastAPI with Gunicorn + Uvicorn workers (`gunicorn app.main:app -c gunicorn_conf.py`) or Docker Compose (`docker compose up -d --build`).
   - Place Nginx (`deploy/nginx.apnamarket.conf`) in front with TLS certificates (Let's Encrypt / Certbot) so both `https://apnamarket.com/` and `https://apnamarket.com/admin` terminate HTTPS cleanly.
5. **Static & Uploaded Media Storage**:
   - Local single-node deployments persist `/app/uploads` on a mounted volume (`uploads_data` in `docker-compose.yml`) served directly by Nginx `/uploads/`.
   - Multi-instance deployments should mount shared object storage or sync uploads to S3/CloudFront so product/category/banner images remain shared across nodes.
