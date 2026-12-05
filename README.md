# Hotel Management System

A beginner-friendly hotel administration web application built with Python, Flask, SQLite, HTML and CSS.

## Features
- Admin login and logout
- Dashboard with room, customer, booking and revenue summaries
- Room management (add and list rooms; delete rooms without booking history)
- Customer registration
- Room reservations with date-overlap checking
- Check-in, check-out and booking cancellation
- Payment recording with balance validation
- Booking and revenue reports

## Requirements
- Python 3.10+
- pip

## Setup on Windows (VS Code terminal)

```bash
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
python app.py
```

Open http://127.0.0.1:5000 in your browser.

## Demo administrator account
- Username: `admin`
- Password: `Admin123!`

Change the demo password and `SECRET_KEY` before using this application beyond local learning. This starter project is not yet hardened for public internet deployment.

## Database
The SQLite database `hotel.db` is created automatically on the first run. It is local to your project and should not be committed if it contains real customer data.

## Learning note
This is an educational starter system. Add stronger validation, CSRF protection, role-based permissions, backups and production server configuration before real hotel use.
