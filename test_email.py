"""Test email configuration"""
import smtplib
from email.message import EmailMessage
from dotenv import load_dotenv
import os

load_dotenv()

smtp_server = os.environ.get("SMTP_SERVER")
smtp_port = int(os.environ.get("SMTP_PORT", 587))
smtp_user = os.environ.get("SMTP_USERNAME")
smtp_pass = os.environ.get("SMTP_PASSWORD")
from_addr = os.environ.get("FROM_EMAIL", smtp_user)

print(f"Testing email configuration:")
print(f"SMTP Server: {smtp_server}:{smtp_port}")
print(f"Username: {smtp_user}")
print(f"From: {from_addr}")
print(f"Password: {'*' * len(smtp_pass)} ({len(smtp_pass)} chars)")
print()

if not smtp_server or not smtp_user or not smtp_pass:
    print("❌ ERROR: Missing SMTP configuration!")
    exit(1)

# Test sending email
msg = EmailMessage()
msg["Subject"] = "Test Email from SRSEVA"
msg["From"] = from_addr
msg["To"] = smtp_user  # Send to yourself as a test
msg.set_content("This is a test email from the SRSEVA attendance system.")

try:
    print(f"Connecting to {smtp_server}:{smtp_port}...")
    with smtplib.SMTP(smtp_server, smtp_port, timeout=10) as s:
        print("Starting TLS...")
        s.starttls()
        print(f"Logging in as {smtp_user}...")
        s.login(smtp_user, smtp_pass)
        print(f"Sending test email to {smtp_user}...")
        s.send_message(msg)
    print("✅ SUCCESS! Email sent successfully!")
    print(f"Check your inbox at {smtp_user}")
except Exception as e:
    print(f"❌ ERROR: {e}")
    exit(1)
