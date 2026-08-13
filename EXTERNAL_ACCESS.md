# External Access Guide for SRSEVA_FR

## Option 1: Using ngrok (Recommended for External Testing)

### Setup Steps:

1. **Install ngrok:**
   - Download from: https://ngrok.com/download
   - Or use chocolatey: `choco install ngrok`

2. **Sign up for free ngrok account:**
   - Go to: https://dashboard.ngrok.com/signup
   - Get your auth token from: https://dashboard.ngrok.com/get-started/your-authtoken

3. **Configure ngrok:**
   ```powershell
   ngrok config add-authtoken YOUR_AUTH_TOKEN
   ```

4. **Start your Flask app:**
   ```powershell
   python app.py
   ```

5. **In a new terminal, start ngrok:**
   ```powershell
   ngrok http 5000
   ```

6. **Copy the public URL:**
   - ngrok will display something like: `https://abc123.ngrok.io`
   - This is your public URL that anyone can access!

### Important Notes:
- The ngrok URL changes each time you restart (unless you have a paid plan)
- Free tier has some bandwidth limitations
- Perfect for testing and demonstrations

---

## Option 2: Local Network Access (Same WiFi Only)

Your app is already configured for local network access!

### How to use:
1. Start your Flask app: `python app.py`
2. Find your local IP from the startup message (e.g., `http://192.168.1.100:5000`)
3. Share this URL with devices on the same WiFi network

**Note:** Camera features require HTTPS. Run `python generate_cert.py` first.

---

## Option 3: Cloud Deployment (For Production)

For permanent external access, deploy to:
- **Railway.app** (easiest, free tier)
- **Heroku**
- **PythonAnywhere**
- **AWS/Azure/GCP**

Would you like setup instructions for any of these?

---

## Current Configuration

Your app runs on:
- **Local:** http://127.0.0.1:5000
- **Network:** http://YOUR_LOCAL_IP:5000
- **HTTPS:** Available if you run `python generate_cert.py`

## Security Reminder

⚠️ For external testing with real student data:
- Use HTTPS (required for camera)
- Keep your SECRET_KEY secure
- Don't expose database files
- Consider adding rate limiting
