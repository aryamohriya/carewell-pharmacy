# Carewell Pharmacy — Full-stack project

A beginner-friendly educational pharmacy website that combines the original Carewell storefront with a real Flask backend, persistent database and separate administrator panel.

**This is a college demonstration, not a real pharmacy.** All products, prices, orders and inventory are sample data. No actual sale, payment, prescription, medical record or delivery is supported. Use fake account details and disposable passwords.

## Technology

- Frontend: HTML, CSS, a small amount of JavaScript, and Flask/Jinja templates.
- Backend: Python Flask.
- Database: SQLite locally; PostgreSQL for persistent hosting.
- Admin panel: server-rendered HTML and CSS, with role-based access.

## 1. Run on Windows using VS Code

1. Extract the ZIP. Open the `Carewell_Pharmacy_Fullstack` folder in VS Code.
2. Check that `app.py`, `requirements.txt`, `static` and `templates` are in the folder.
3. Open **Terminal → New Terminal** in VS Code.
4. Install Python 3.11 or newer if needed.

Run each command separately in PowerShell:

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe setup.py
.\.venv\Scripts\python.exe app.py
```

During setup, press Enter for the default admin email `admin@carewell.local`, or choose your own. Enter and confirm a new administrator password (10–128 characters). The password may not appear while typing; that is normal. The setup script creates a private `.env` and random secret key. You only need to run setup once.

When Flask starts, open:

- Customer website: http://127.0.0.1:5000/
- Admin sign-in: http://127.0.0.1:5000/admin/login

Keep the terminal running while testing. Use Ctrl+C to stop Flask. To restart later, run only the last command. Do not open the HTML files directly or use Live Server.

On macOS/Linux, use `python3 -m venv .venv` and replace ` .\.venv\Scripts\python.exe` with `.venv/bin/python`.

## 2. Test the website

1. Browse the sample products, filter by category, or search.
2. Click Sign in, then Sign up. Register using a made-up name and email (e.g. student@example.com). Choose a disposable password of at least 8 characters.
3. Add products to your cart. Adjust the quantity, confirm that this is a demo, and click Place demo order.
4. Open My orders to verify the new order.
5. Sign out. Open the admin login URL and use the credentials from setup.
6. View the dashboard, add or edit products, hide/restore products, check customers and confirm or cancel demo orders.
7. Sign out and sign back in as the customer to see the updated order status.
8. Cancellation automatically returns the ordered units to sample inventory.

An automated integration test is included. Run it using:

```powershell
.\.venv\Scripts\python.exe -m unittest -v test_app
```

It uses a temporary database rather than your real local data.

## 3. Project structure

```text
Carewell_Pharmacy_Fullstack/
├── app.py            # Routes, database models, authentication, orders, admin
├── setup.py          # One-time local credential setup
├── requirements.txt  # Python dependencies
├── .env.example      # Example environment settings (no real secrets)
├── .gitignore
├── README.md
├── test_app.py       # Automated complete-flow test
├── templates/
│   ├── base.html
│   ├── home.html
│   ├── auth.html
│   ├── product.html
│   ├── cart.html
│   ├── orders.html
│   ├── admin.html
│   └── error.html
└── static/
    ├── styles.css    # Original storefront theme
    ├── fullstack.css # Additional customer and admin pages
    ├── app.js
    └── assets/
```

On first startup, the app automatically creates the SQLite database under `instance/carewell.db`, generates six demonstration products, and creates the administrator with the specified email. User passwords are hashed. The application checks the user's role for every admin operation. Forms use CSRF tokens. Product and order records are stored in the database; hiding a product preserves its historical orders.

Changing the admin variables after the first seed does **not** change the existing administrator's database record. For a disposable local demo, you can stop Flask and delete `instance/carewell.db` to start fresh, but this permanently deletes all local users, products and orders. Do not delete a database that contains data you need.

## 4. Vercel deployment (after local testing)

Vercel's serverless filesystem is not persistent, so the local SQLite file is not suitable for storing deployed users and orders. The app supports a separate hosted PostgreSQL database.

1. Create a fresh GitHub repository, for example `carewell-pharmacy-fullstack`. A new repo avoids mixing the old static website files and settings.
2. Upload the contents of this extracted folder, not the ZIP or an outer folder. Make sure all of `templates/` and `static/` (including assets) are uploaded.
3. **Never** upload your `.env`, `.venv`, `instance/` or database files to GitHub.
4. Create a persistent PostgreSQL database through a suitable hosted provider (e.g. a Vercel Marketplace PostgreSQL integration such as Neon). Obtain the PostgreSQL connection URL. Use a new database dedicated to this demo.
5. Open the Vercel dashboard, choose **Create New → Project**, and import the new GitHub repo. Vercel should detect Flask from `app.py`. Root directory: `./`. Use the Flask preset and its default commands; don't manually enter build/install override phrases. Do not copy any static-only `vercel.json` from the previous project.
6. Before deploying, add the following environment variables to the project. Set them for the environment you intend to use (e.g. Production).

| Variable | Value |
|---|---|
| DATABASE_URL | Your hosted PostgreSQL connection URL |
| SECRET_KEY | A private, randomly generated secret of at least 32 characters |
| ADMIN_EMAIL | Your chosen administrator email |
| ADMIN_PASSWORD | A strong, private password of 10–128 characters |

Generate the secret privately with:

```powershell
py -c "import secrets; print(secrets.token_urlsafe(48))"
```

7. Click Deploy. On the first successful visit, the backend creates its database tables and sample data. Use your chosen administrator credentials at `https://YOUR-PROJECT.vercel.app/admin/login`.
8. Verify that a customer account, product edits, and a demo order persist after refreshing/redeploying. If they do not, check the environment variables and deployment logs.

The Flask/SQLite flow has been tested locally with an automated integration test. A live Vercel deployment and hosted PostgreSQL connection have not been tested in your account. The app is intended for a personal educational demonstration; it is not production pharmacy software. Real-world deployment would require stronger operational security, monitoring, rate limits, privacy processes, appropriate regulatory review and other safeguards.

Official deployment docs:
- https://vercel.com/docs/frameworks/backend/flask
- https://vercel.com/docs/storage/vercel-postgres
