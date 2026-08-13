# Quick Deployment Setup Script
# Run this to prepare your app for deployment

Write-Host "========================================" -ForegroundColor Cyan
Write-Host "  SRSEVA Deployment Setup" -ForegroundColor Cyan
Write-Host "========================================" -ForegroundColor Cyan
Write-Host ""

# Check if git is installed
$gitInstalled = Get-Command git -ErrorAction SilentlyContinue

if (-not $gitInstalled) {
    Write-Host "❌ Git is not installed!" -ForegroundColor Red
    Write-Host "Please install Git from: https://git-scm.com/download/win" -ForegroundColor Yellow
    pause
    exit
}

Write-Host "✅ Git is installed" -ForegroundColor Green

# Check if gunicorn is in requirements.txt
$requirements = Get-Content requirements.txt -Raw
if ($requirements -notmatch "gunicorn") {
    Write-Host "⚠️  Adding gunicorn to requirements.txt..." -ForegroundColor Yellow
    Add-Content -Path requirements.txt -Value "gunicorn==21.2.0"
    Write-Host "✅ Gunicorn added" -ForegroundColor Green
} else {
    Write-Host "✅ Gunicorn already in requirements.txt" -ForegroundColor Green
}

# Initialize git if not already
if (-not (Test-Path .git)) {
    Write-Host ""
    Write-Host "📦 Initializing Git repository..." -ForegroundColor Cyan
    git init
    git add .
    git commit -m "Initial commit - Ready for deployment"
    Write-Host "✅ Git repository initialized" -ForegroundColor Green
} else {
    Write-Host "✅ Git repository already exists" -ForegroundColor Green
}

Write-Host ""
Write-Host "========================================" -ForegroundColor Cyan
Write-Host "  Next Steps:" -ForegroundColor Cyan
Write-Host "========================================" -ForegroundColor Cyan
Write-Host ""
Write-Host "1️⃣  Create a GitHub repository:" -ForegroundColor Yellow
Write-Host "   - Go to: https://github.com/new" -ForegroundColor White
Write-Host "   - Name it: SRSEVA_FR" -ForegroundColor White
Write-Host "   - Don't initialize with README" -ForegroundColor White
Write-Host ""
Write-Host "2️⃣  Push your code to GitHub:" -ForegroundColor Yellow
Write-Host "   Run these commands:" -ForegroundColor White
Write-Host "   git remote add origin https://github.com/YOUR_USERNAME/SRSEVA_FR.git" -ForegroundColor Cyan
Write-Host "   git branch -M main" -ForegroundColor Cyan
Write-Host "   git push -u origin main" -ForegroundColor Cyan
Write-Host ""
Write-Host "3️⃣  Choose a deployment platform:" -ForegroundColor Yellow
Write-Host "   🌟 Railway.app (Recommended - Easiest)" -ForegroundColor Green
Write-Host "      → https://railway.app" -ForegroundColor White
Write-Host "      → Click 'Deploy from GitHub'" -ForegroundColor White
Write-Host "      → Select your repo → Auto-deploy!" -ForegroundColor White
Write-Host ""
Write-Host "   ⚡ Render.com (Good free tier)" -ForegroundColor Green
Write-Host "      → https://render.com" -ForegroundColor White
Write-Host "      → New Web Service → Connect GitHub" -ForegroundColor White
Write-Host ""
Write-Host "   🚀 Fly.io (Best performance)" -ForegroundColor Green
Write-Host "      → Install: iwr https://fly.io/install.ps1 -useb | iex" -ForegroundColor White
Write-Host "      → Run: flyctl launch" -ForegroundColor White
Write-Host ""
Write-Host "4️⃣  Set environment variables on your chosen platform:" -ForegroundColor Yellow
Write-Host "   - FLASK_SECRET_KEY: (generate random key)" -ForegroundColor White
Write-Host "   - SMTP_SERVER: smtp.gmail.com" -ForegroundColor White
Write-Host "   - SMTP_PORT: 587" -ForegroundColor White
Write-Host "   - SMTP_USERNAME: your-email@gmail.com" -ForegroundColor White
Write-Host "   - SMTP_PASSWORD: your-app-password" -ForegroundColor White
Write-Host ""
Write-Host "📖 Full guide: See DEPLOYMENT_GUIDE.md" -ForegroundColor Cyan
Write-Host ""
Write-Host "Your app will be live at a URL like:" -ForegroundColor Green
Write-Host "   https://srseva-fr.up.railway.app" -ForegroundColor Cyan
Write-Host "   https://srseva-fr.onrender.com" -ForegroundColor Cyan
Write-Host "   https://srseva-fr.fly.dev" -ForegroundColor Cyan
Write-Host ""
pause
