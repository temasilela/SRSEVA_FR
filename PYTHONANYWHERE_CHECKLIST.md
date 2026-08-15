# Quick Start Checklist for PythonAnywhere

## Before You Start:
- [ ] Have a GitHub account (or be ready to upload files manually)
- [ ] Have your project files ready

---

## Deployment Steps:

### 1️⃣ Sign Up (2 minutes)
- [ ] Go to https://www.pythonanywhere.com
- [ ] Click "Create a Beginner account" (FREE)
- [ ] Enter username: ________________
- [ ] Verify email

### 2️⃣ Upload Code (5 minutes)

**If using GitHub:**
- [ ] Push code to GitHub (run commands below on your PC):
  ```powershell
  git init
  git add .
  git commit -m "Deploy to PythonAnywhere"
  ```
  - [ ] Create repo at https://github.com/new
  - [ ] Name it: SRSEVA_FR
  ```powershell
  git remote add origin https://github.com/YOUR_USERNAME/SRSEVA_FR.git
  git push -u origin main
  ```

- [ ] On PythonAnywhere, open Bash console
- [ ] Clone: `git clone https://github.com/YOUR_USERNAME/SRSEVA_FR.git`

**OR upload files manually via Files tab**

### 3️⃣ Set Up Environment (5 minutes)
- [ ] In Bash console:
  ```bash
  cd SRSEVA_FR
  python3.10 -m venv venv
  source venv/bin/activate
  pip install -r requirements-pythonanywhere.txt
  ```

### 4️⃣ Configure Web App (3 minutes)
- [ ] Go to "Web" tab
- [ ] Click "Add a new web app"
- [ ] Choose "Manual configuration"
- [ ] Select "Python 3.10"

### 5️⃣ Edit WSGI File (2 minutes)
- [ ] In Web tab, click WSGI configuration file link
- [ ] Replace YOUR_USERNAME with your actual username (2 places)
- [ ] Change FLASK_SECRET_KEY to something random
- [ ] Save

### 6️⃣ Set Virtual Environment (1 minute)
- [ ] In Web tab → Virtualenv section
- [ ] Enter: `/home/YOUR_USERNAME/SRSEVA_FR/venv`
- [ ] Replace YOUR_USERNAME

### 7️⃣ Initialize Database (2 minutes)
- [ ] In Bash console:
  ```bash
  cd SRSEVA_FR
  source venv/bin/activate
  python
  ```
  ```python
  from app import init_db
  init_db()
  exit()
  ```

### 8️⃣ Launch! (1 minute)
- [ ] In Web tab, click green "Reload" button
- [ ] Visit: https://YOUR_USERNAME.pythonanywhere.com
- [ ] Success! 🎉

---

## Your Deployment Info:

**URL:** https://________________.pythonanywhere.com

**Username:** ________________

**Virtual Environment Path:** /home/________________/SRSEVA_FR/venv

**Project Path:** /home/________________/SRSEVA_FR

---

## Notes:
- Camera features won't work (server limitation)
- Manual attendance will work perfectly
- Free tier = 100 seconds CPU/day (enough for testing)
- URL is permanent and always online!
