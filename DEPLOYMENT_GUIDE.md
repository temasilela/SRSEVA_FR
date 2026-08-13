# Deployment Guide - SRSEVA FR

## Quick Deploy to Render.com (Recommended)

### Prerequisites
- GitHub account
- Render.com account (free)

### Step 1: Prepare Your App

1. **Add Gunicorn to requirements.txt** (already done if you run the command below)

2. **Create Procfile** (for production server):
```
web: gunicorn app:app --bind 0.0.0.0:$PORT
```

3. **Ensure requirements.txt is complete**

### Step 2: Push to GitHub

```powershell
git init
git add .
git commit -m "Initial commit for deployment"
git remote add origin https://github.com/YOUR_USERNAME/SRSEVA_FR.git
git push -u origin main
```

### Step 3: Deploy on Render

1. Go to https://render.com
2. Click "New +" → "Web Service"
3. Connect your GitHub repository
4. Configure:
   - **Name**: `srseva-fr` (will be your URL subdomain)
   - **Environment**: Python 3
   - **Build Command**: `pip install -r requirements.txt`
   - **Start Command**: `gunicorn app:app --bind 0.0.0.0:$PORT`
   - **Instance Type**: Free

5. Add Environment Variables:
   - `FLASK_SECRET_KEY`: (generate a random key)
   - `SMTP_SERVER`: (your email server)
   - `SMTP_PORT`: 587
   - `SMTP_USERNAME`: (your email)
   - `SMTP_PASSWORD`: (your email password)

6. Click "Create Web Service"

### Your URL will be:
`https://srseva-fr.onrender.com` (or whatever name you chose)

---

## Alternative: Railway.app (Even Easier!)

### Steps:
1. Go to https://railway.app
2. Sign in with GitHub
3. Click "New Project" → "Deploy from GitHub repo"
4. Select your repository
5. Railway auto-detects Python and Flask
6. Add environment variables in the Railway dashboard
7. Deploy automatically!

### Your URL will be:
`https://srseva-fr.up.railway.app`

---

## Alternative: Fly.io (Best Performance)

### Install Fly CLI:
```powershell
iwr https://fly.io/install.ps1 -useb | iex
```

### Deploy:
```powershell
flyctl auth signup
flyctl launch
flyctl deploy
```

### Your URL will be:
`https://srseva-fr.fly.dev`

---

## Important Notes

### For Production:
- [ ] Change `debug=True` to `debug=False` in app.py
- [ ] Use a strong SECRET_KEY
- [ ] Configure proper SMTP settings
- [ ] Set up database backups
- [ ] Enable HTTPS (automatic on Render/Railway/Fly)

### Database:
Your SQLite database won't persist on free hosting. Consider:
- Upgrading to paid tier with persistent storage
- Using PostgreSQL (free on Render/Railway)
- Using a managed database service

### Camera/Face Recognition:
- HTTPS is required for camera access (automatic on all platforms)
- Face recognition libraries may need additional setup on some platforms

---

## Testing Your Deployment

After deployment, test:
1. Can you access the login page?
2. Does student registration work?
3. Does face recognition work (requires HTTPS)?
4. Do email notifications work?

---

## Troubleshooting

**Build fails?**
- Check `requirements.txt` has all dependencies
- Ensure Python version is compatible (3.8+)

**App crashes?**
- Check logs in the platform dashboard
- Verify environment variables are set
- Check for missing dependencies (especially OpenCV, face_recognition)

**Database issues?**
- SQLite may not work on some platforms
- Consider migrating to PostgreSQL

---

## Cost Comparison

| Platform | Free Tier | Custom Domain | Notes |
|----------|-----------|---------------|-------|
| Render | 750 hrs/mo | Yes (paid) | Auto-sleep after 15 min idle |
| Railway | $5 credit/mo | Yes (free) | Better performance |
| Fly.io | 3 VMs free | Yes (free) | Best performance |
| PythonAnywhere | Limited | No | Simple but limited |

---

## Recommended: Railway.app

**Why?**
- Easiest setup (literally 3 clicks)
- Good free tier
- Auto-deploys on GitHub push
- Great for Python apps
- Custom domains free

**Get started:** https://railway.app
