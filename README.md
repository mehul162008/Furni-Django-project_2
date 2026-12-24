# Furni — Modern Furniture E-commerce Marketplace

**Furni** is a full-stack Django furniture e-commerce marketplace featuring distinct experiences for **Customers**, **Sellers**, and **Administrators**. It preserves the original `myproject` / `myapp` architecture and SQLite database while providing secure authentication, server-side checkout calculations, inventory management, verified-purchase reviews, a **30-product** furniture catalogue with unique product imagery, responsive design (`320px–2560px`), and a clearly labeled simulated demo payment flow.

---

## Project Structure

```text
myproject/
├── manage.py
├── db.sqlite3
├── requirements.txt
├── .env.example
├── README.md
├── media/                     # Uploaded & product images (including media/products/)
├── myproject/                 # Project settings, root URLs, WSGI/ASGI
└── myapp/                     # Main marketplace application
    ├── admin.py               # Jazzmin-themed Django Admin configuration
    ├── context_processors.py  # Safe global user, cart, wishlist & notification counts
    ├── models.py              # USER, Product, Wishlist, cart, Address, Order, OrderItem, Payment, Review, Notification
    ├── tests.py               # 16 automated tests (auth, CSRF, cart, COD, demo payment, permissions, admin)
    ├── urls.py                # Application URL routes
    ├── utils.py               # Role decorators, image validator, shipping & notification helpers
    ├── views.py               # Marketplace, checkout, order & seller views
    ├── management/commands/
    │   └── seed_products.py   # Idempotent command to seed the 27 new furniture products
    ├── migrations/            # Safe schema & data migrations (0001–0007)
    ├── static/                # Local Bootstrap 5, tiny-slider, CSS & assets (no external CDN required)
    └── templates/             # Responsive customer, public & seller templates
```

---

## Implemented Features

### Customer Module
- Secure registration, login, and logout (PBKDF2 password hashing, duplicate email/mobile prevention, session key rotation).
- Forgot-password and OTP reset flow with 5-minute expiry and strict verification guard preventing direct `/newpass/` bypass.
- Profile management, in-app password change, and multiple saved delivery addresses with default address selection.
- Product discovery across **30 active products** in **8 categories** (`Chair`, `Table`, `Sofa`, `Bed`, `Wardrobe`, `Dining`, `Desk`, `Decor & Lighting`) with keyword search, category filters, min/max price range, in-stock filter, and sorting.
- Rich product detail pages with unique `4:3` furniture imagery, material and dimensions specs, stock badges, seller store info, verified-purchase star ratings/reviews, and related products.
- Wishlist with duplicate prevention and one-click move to cart.
- Shopping cart with quantity updates, stock validation, and server-side subtotal, shipping, and grand total calculation.
- Order history, live order tracking timeline (horizontal on desktop, vertical stepper on phones), eligible order cancellation with automatic stock restoration, and in-app notifications.

### Checkout & Payment System (No Real Transactions)
- **Cash on Delivery (COD):** Creates the order immediately with payment status `Pending`, atomically reserves/reduces product stock, and allows the seller or admin to mark the payment `Paid` upon delivery.
- **Simulated Online Payment (`DEMO ONLY`):** Clearly labeled demonstration checkout supporting both **Simulated Success** and **Simulated Failure** outcomes. No real card, UPI, or bank details are collected, and no external payment gateway is contacted. Includes duplicate-submission protection (idempotency) and stores unique `DEMO-...` reference IDs.
- **Shipping Rule:** Free shipping on orders of **₹5,000 or more**; flat **₹199** otherwise (always calculated on the server).

### Product Catalogue & Idempotent Seeding
- **30 total products** with **30 unique image files** (zero repeated images): 3 original legacy listings plus 27 studio-photographed products stored in `media/products/` as `800×600` RGB PNGs.
- Balanced ownership across the two approved existing sellers (`15` products each).
- Managed via `python manage.py seed_products`, which uses `get_or_create` and validates every image with Pillow so re-running it never creates duplicates.

### Seller Module
- Dedicated Seller Hub workspace with separate navigation.
- Dashboard KPIs: total products, active listings, out-of-stock count, total/pending orders, gross sales, delivered revenue, and low-stock watch list.
- Full product management: add, edit, delete (POST-only), activate/pause, image validation, stock quantity, material, and dimensions.
- Strict backend ownership isolation: sellers can **only** view, edit, delete, or fulfill their own products and order items.
- Order fulfillment workflow with validated status transitions (`Pending -> Confirmed -> Processing -> Shipped -> Out for Delivery -> Delivered` / `Cancelled`).

### Administrator Module
- Enhanced Django Admin themed with **Jazzmin**.
- Manages Users, Seller approval/suspension actions, Products (inline price/stock/active editing), Addresses, Orders (with inline items & payment record), Payments, Reviews, Wishlists, Cart items, and Notifications.

### Reviews & Notifications
- Verified-purchase reviews restricted to customers who placed a non-cancelled confirmed/paid order containing the product (duplicate reviews prevented).
- In-app notifications stored in SQLite for order placement, status updates, demo payment results, and cancellations, with best-effort email delivery (never blocks core checkout if SMTP is unconfigured).

### Security & Reliability Highlights
- Environment-based configuration via `.env` (no hardcoded secrets or SMTP credentials).
- Django PBKDF2 password hashing for all accounts (existing plaintext passwords safely migrated in migration `0007`).
- Full CSRF protection enabled (`CsrfViewMiddleware`), `CSRF_TRUSTED_ORIGINS` configured for local dev, and `@never_cache` (`Cache-Control: no-store`) on form-rendering views to prevent stale-token `403` errors after Back navigation or cookie rotation.
- Role-based decorators (`login_required_custom`, `customer_required`, `seller_required`) and strict backend ownership checks.
- POST-only state-changing actions, Pillow image upload validation (JPG/JPEG/PNG/WEBP, max 5 MB), and atomic stock transactions (`transaction.atomic()` + `select_for_update()`).
- Fully responsive layout verified in CSS/templates across `320px`, `375px`, `430px`, `768px`, `1024px`, `1280px`, `1440px`, `1920px`, and `2560px` viewports.

---

## Technologies Used
- **Backend:** Python, Django 5.2, SQLite
- **Admin UI:** `django-jazzmin`
- **Frontend:** HTML5, CSS3, Bootstrap 5 (local), `tiny-slider` (local), inline SVGs (no external CDN dependencies required)
- **Media:** `Pillow`
- **Config:** `python-dotenv`

---

## Windows CMD Setup Instructions

### 1. Navigate to the project folder
Replace the path below if your copy is stored in a different location:
```cmd
cd "d:\django project 2 Furni\django project\django project\myenv\myproject"
```

### 2. Activate your virtual environment (if using one)
```cmd
..\Scripts\activate
```

### 3. Install dependencies
```cmd
pip install -r requirements.txt
```

### 4. Configure environment variables
Copy `.env.example` to `.env`:
```cmd
copy .env.example .env
```
Open `.env` and update `SECRET_KEY` with your own random value. See the Environment Variables table below for all options.

### 5. Apply database migrations
```cmd
python manage.py migrate
```

### 6. (Optional) Seed the 27 additional catalogue products
Safe to run multiple times — skips any product that already exists:
```cmd
python manage.py seed_products
```

### 7. (Optional) Create an Admin superuser
```cmd
python manage.py createsuperuser
```

### 8. Start the development server
```cmd
python manage.py runserver
```
- Storefront: `http://127.0.0.1:8000/`
- Admin panel: `http://127.0.0.1:8000/admin/`

---

## Environment Variables (`.env.example`)

Copy `.env.example` to `.env` and never commit your real `.env` file to version control:

| Variable | Purpose | Default / Local Behavior |
|---|---|---|
| `SECRET_KEY` | Django cryptographic signing key | Replace with a strong random string |
| `DEBUG` | Enables debug mode (`True` / `False`) | `True` for local development |
| `ALLOWED_HOSTS` | Comma-separated allowed hostnames | `127.0.0.1,localhost` |
| `CSRF_TRUSTED_ORIGINS` | Comma-separated trusted origins (scheme + host + port) | `http://127.0.0.1:8000,http://localhost:8000` (when `DEBUG=True`) |
| `EMAIL_HOST` | SMTP server hostname (optional) | `smtp.gmail.com` |
| `EMAIL_PORT` | SMTP port (optional) | `587` |
| `EMAIL_USE_TLS` | Enable TLS for SMTP (`True` / `False`) | `True` |
| `EMAIL_HOST_USER` | SMTP account username (optional) | Leave blank for console email backend |
| `EMAIL_HOST_PASSWORD` | SMTP password / App Password (optional) | Leave blank for console email backend |
| `EMAIL_BACKEND` | Optional override for Django email backend | Auto-switches to `console.EmailBackend` if SMTP creds are blank |
| `DEFAULT_FROM_EMAIL` | Sender address for OTP & notification emails | `Furni <noreply@furni.local>` |

> **Local Email Fallback:** Leave `EMAIL_HOST_USER` and `EMAIL_HOST_PASSWORD` empty during local development. Django automatically logs OTP codes and order notification emails to the server terminal instead of failing.

---

## System Check & Automated Tests

Run Django system checks and the automated test suite (`16` tests covering auth, OTP reset bypass protection, CSRF enforcement, wishlist, cart, stock validation, COD checkout, demo payment success/failure/idempotency, verified reviews, seller ownership isolation, and admin access):

```cmd
python manage.py check
python manage.py test myapp -v 2
```

---

## Workflow Overview

1. **Customer Workflow:** Register (`customer`) → Login → Browse/Filter Shop → Add to Wishlist or Cart → Checkout → Choose **COD** or **Demo Online Payment** → Track Order → Leave Verified Review.
2. **Seller Workflow:** Register (`seller`) → Login → Add/Edit Furniture with Stock → Receive Orders → Update Fulfillment Status → Mark Delivered COD Orders as Paid.
3. **Admin Workflow:** Log in at `/admin/` → Approve/Suspend Sellers → Manage Products, Orders, Payments, Reviews, and Users.

---

## Demo Payment Notice
This project is built for demonstration and portfolio purposes. Online payments are **simulated locally** and do **not** charge real money, collect real card details, or connect to any payment processor. All simulated transactions are clearly labeled `DEMO ONLY` and assigned reference IDs starting with `DEMO-`.
