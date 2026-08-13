# Quick Start Script for External Access with ngrok
# This script helps you start the Flask app and ngrok tunnel

Write-Host "========================================" -ForegroundColor Cyan
Write-Host "  SRSEVA External Access Setup" -ForegroundColor Cyan
Write-Host "========================================" -ForegroundColor Cyan
Write-Host ""

# Check if ngrok is installed
$ngrokInstalled = Get-Command ngrok -ErrorAction SilentlyContinue

if (-not $ngrokInstalled) {
    Write-Host "❌ ngrok is not installed!" -ForegroundColor Red
    Write-Host ""
    Write-Host "Please install ngrok first:" -ForegroundColor Yellow
    Write-Host "  1. Download from: https://ngrok.com/download" -ForegroundColor Yellow
    Write-Host "  2. Or run: choco install ngrok" -ForegroundColor Yellow
    Write-Host ""
    Write-Host "After installing, run this script again." -ForegroundColor Yellow
    pause
    exit
}

Write-Host "✅ ngrok is installed" -ForegroundColor Green
Write-Host ""

# Check if Flask app is running
$flaskRunning = Get-Process -Name python -ErrorAction SilentlyContinue | Where-Object { $_.CommandLine -like "*app.py*" }

if (-not $flaskRunning) {
    Write-Host "⚠️  Flask app is not running" -ForegroundColor Yellow
    Write-Host "Starting Flask app in a new window..." -ForegroundColor Cyan
    
    # Start Flask app in new PowerShell window
    Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$PSScriptRoot'; python app.py"
    
    Write-Host "Waiting 5 seconds for Flask to start..." -ForegroundColor Cyan
    Start-Sleep -Seconds 5
}

Write-Host ""
Write-Host "🚀 Starting ngrok tunnel..." -ForegroundColor Cyan
Write-Host ""
Write-Host "INSTRUCTIONS:" -ForegroundColor Yellow
Write-Host "  1. Look for the 'Forwarding' line below" -ForegroundColor White
Write-Host "  2. Copy the HTTPS URL (e.g., https://abc123.ngrok.io)" -ForegroundColor White
Write-Host "  3. Share this URL for external access!" -ForegroundColor White
Write-Host ""
Write-Host "Press Ctrl+C to stop the tunnel" -ForegroundColor Red
Write-Host ""
Write-Host "========================================" -ForegroundColor Cyan
Write-Host ""

# Start ngrok
ngrok http 5000
