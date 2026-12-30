"""One-time local setup: creates a private .env with a randomly generated secret."""
from pathlib import Path
from getpass import getpass
import secrets

env = Path(__file__).with_name(".env")
if env.exists():
    print(".env already exists. Your current settings have not been changed.")
else:
    print("Carewell Pharmacy — local administrator setup")
    while True:
        email = input("Admin email [admin@carewell.local]: ").strip() or "admin@carewell.local"
        if "@" in email and len(email) <= 200 and not any(c.isspace() for c in email):
            break
        print("Enter a valid email.")
    while True:
        password = getpass("Create an admin password (at least 10 characters): ")
        if not 10 <= len(password) <= 128 or password.startswith("replace-"):
            print("Please use 10–128 characters, not a placeholder.")
            continue
        if password != getpass("Confirm password: "):
            print("Passwords did not match.")
            continue
        break
    # dotenv single-quoted values preserve punctuation; never expose the password in output.
    def quote(value):
        return "'" + value.replace("\\", "\\\\").replace("'", "\\'") + "'"
    env.write_text(
        "SECRET_KEY=" + secrets.token_urlsafe(48) + "\n"
        + "ADMIN_EMAIL=" + quote(email.lower()) + "\n"
        + "ADMIN_PASSWORD=" + quote(password) + "\n",
        encoding="utf-8"
    )
    print("Setup complete. Run: python app.py")
    print("Admin login: http://127.0.0.1:5000/admin/login")
