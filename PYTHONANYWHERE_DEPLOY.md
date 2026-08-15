# PythonAnywhere Deployment Guide

## Step 1: Sign Up (FREE - No Credit Card Required)

1. Go to: **https://www.pythonanywhere.com**
2. Click **"Pricing & signup"**
3. Choose **"Create a Beginner account"** (FREE forever)
4. Fill in username, email, password
5. Verify your email

## Step 2: Upload Your Code

### Option A: Using Git (Recommended)

1. **Push your code to GitHub first:**
   ```powershell
   # On your local computer:
   git init
   git add .
   git commit -m "Deploy to PythonAnywhere"
   git remote add origin https://github.com/YOUR_USERNAME/SRSEVA_FR.git
   git push -u origin main
   ```

2. **Clone on PythonAnywhere:**
   - Log in to PythonAnywhere
   - Click **"Consoles"** → **"Bash"**
   - Run:
   ```bash
   git clone https://github.com/YOUR_USERNAME/SRSEVA_FR.git
   cd SRSEVA_FR
   ```

### Option B: Upload Files Directly

1. Click **"Files"** in PythonAnywhere dashboard
2. Click **"Upload a file"** 
3. Upload all your project files one by one
4. Create folder structure as needed

## Step 3: Create Virtual Environment

In the Bash console on PythonAnywhere:

```bash
cd SRSEVA_FR
python3.10 -m venv venv
source venv/bin/activate
pip install --upgrade pip
```

## Step 4: Install Dependencies

**IMPORTANT:** face_recognition may fail on free tier. Install without it first:

```bash
pip install Flask==3.0.3
pip install opencv-python-headless==4.10.0.84
pip install numpy==2.1.3
pip install cryptography==42.0.5
pip install Werkzeug==3.0.3
pip install python-dotenv==1.0.1
pip install gunicorn==21.2.0
```

Try face_recognition (may fail):
```bash
pip install face_recognition
```

If face_recognition fails, the app will still work but facial recognition features won't be available.

## Step 5: Set Up Web App

1. Go to **"Web"** tab in PythonAnywhere
2. Click **"Add a new web app"**
3. Choose **"Manual configuration"** (not Flask)
4. Select **Python 3.10**

## Step 6: Configure WSGI File

1. In the **Web** tab, click on the WSGI configuration file link
2. Delete everything and replace with:

```python
import sys
import os

# Replace YOUR_USERNAME with your PythonAnywhere username
project_home = '/home/YOUR_USERNAME/SRSEVA_FR'
if project_home not in sys.path:
    sys.path.insert(0, project_home)

# Set environment variables
os.environ['FLASK_DEBUG'] = 'False'
os.environ['FLASK_SECRET_KEY'] = 'your-random-secret-key-change-this'

# Import Flask app
from app import app as application
```

3. **Replace `YOUR_USERNAME`** with your actual PythonAnywhere username
4. **Change the secret key** to something random
5. Click **"Save"**

## Step 7: Configure Virtual Environment

Still in the **Web** tab:

1. Scroll to **"Virtualenv"** section
2. Enter: `/home/YOUR_USERNAME/SRSEVA_FR/venv`
3. Replace `YOUR_USERNAME` with your username

## Step 8: Set Static Files (Optional)

In the **Web** tab, under **"Static files"**:

| URL | Directory |
|-----|-----------|
| /static/ | /home/YOUR_USERNAME/SRSEVA_FR/static |

## Step 9: Initialize Database

In a Bash console:

```bash
cd SRSEVA_FR
source venv/bin/activate
python
```

Then in Python:
```python
from app import init_db
init_db()
exit()
```

## Step 10: Reload and Test

1. In the **Web** tab, click the big green **"Reload"** button
2. Visit your URL: **https://YOUR_USERNAME.pythonanywhere.com**
3. You should see your login page! 🎉

---

## Important Notes

### ⚠️ Limitations on Free Tier:

1. **No Camera Access**: Server-side camera features won't work
   - Face recognition during attendance requires client-side implementation
   - Manual attendance will still work fine

2. **Face Recognition Library**: May not install on free tier
   - If it fails, consider using manual attendance only
   - Or upgrade to paid tier ($5/month)

3. **Daily CPU Limit**: 100 seconds per day
   - Should be enough for light usage
   - Upgrade if you need more

4. **Scheduled Tasks**: Not available on free tier
   - Email notifications may need manual triggering

### ✅ What Works on Free Tier:

- ✅ Student registration (manual)
- ✅ Attendance tracking (manual entry)
- ✅ Performance analytics
- ✅ Score management
- ✅ Class management
- ✅ Database operations
- ✅ HTTPS (automatic)
- ✅ Permanent URL

---

## Troubleshooting

### Error: "Could not import app"
- Check that WSGI file has correct username
- Check that virtual environment path is correct
- Check error logs in **Web** tab

### Error: "No module named 'face_recognition'"
- This library is heavy and may fail on free tier
- App will work without it for manual attendance
- Consider removing face recognition features or upgrade

### Database Not Found
- Make sure you ran `init_db()` in Python console
- Check file permissions

### Static Files Not Loading
- Verify static files path in Web tab
- Check that files are uploaded correctly

---

## After Deployment

### Your URL will be:
**https://YOUR_USERNAME.pythonanywhere.com**

### To Update Your Code:

If using Git:
```bash
cd ~/SRSEVA_FR
git pull
# Then click "Reload" in Web tab
```

If uploading files:
- Upload changed files via Files tab
- Click "Reload" in Web tab

---

## Need Help?

- PythonAnywhere Help: https://help.pythonanywhere.com
- Forums: https://www.pythonanywhere.com/forums/

---

## Alternative: Upgrade to Paid ($5/month)

Benefits:
- Better CPU limits
- More storage
- SSH access
- Better library support (face_recognition)
- No daily limits
