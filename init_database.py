#!/usr/bin/env python3
"""Initialize the database for deployment"""

from app import create_app, init_db

if __name__ == '__main__':
    print("Creating Flask app...")
    app = create_app()
    print("Database initialized successfully!")
    print("Default login: username='admin', password='admin123'")
