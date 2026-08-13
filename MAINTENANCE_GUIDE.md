# SRSEVA System - MVP Maintenance Guide

**System Maintainer:** Thulane Masilela  
**Contact:** 0660557877  
**Email:** thulanemasilela8@gmail.com  
**Last Updated:** November 11, 2025

---

## 📋 Overview

In the MVP phase, maintenance focuses on keeping the system running smoothly with only the most essential activities — not full-scale upgrades yet. The goal is to fix issues quickly, keep data accurate, and make small improvements based on user feedback.

**Maintenance Objective:** Keep the SRSEVA system stable, usable, and reliable with minimal effort and cost — just enough to collect real-world feedback and ensure the core functions (face recognition, entry validation, and attendance recording) work consistently.

---

## ✅ Essential Maintenance Activities

### 1. Bug Fixes (Corrective Maintenance)

**Priority:** HIGH  
**Frequency:** As needed (immediate response to critical issues)

#### Common Issues to Handle:

**Face Recognition Failures**
- **Issue:** Student's face isn't recognized during attendance
- **Fix:** 
  1. Navigate to Student Registration page
  2. Have student re-register with better lighting
  3. Ensure 5 clear face images are captured
  4. System automatically retrains the model with new images

**Login Issues**
- **Issue:** Admin/Invigilator cannot log in
- **Fix:**
  ```powershell
  sqlite3 database.sqlite3 "SELECT username, role FROM users WHERE username='[username]';"
  ```
  - Verify user exists and role is correct
  - Reset password if needed using admin interface

**Data Mismatches**
- **Issue:** Attendance records show incorrect information
- **Fix:**
  1. Check database integrity
  2. Verify session dates and times are correct
  3. Cross-reference with manual attendance logs

**Email Notifications Not Sending**
- **Issue:** Appeal decision emails not received
- **Fix:**
  1. Check `.env` file for correct SMTP settings
  2. Verify SMTP_PORT=465 (SSL connection)
  3. Check network allows port 465 traffic
  4. Verify Gmail App Password is still valid

---

### 2. Data Updates

**Priority:** MEDIUM  
**Frequency:** Weekly or as needed

#### Student Information
```powershell
# View all students
sqlite3 database.sqlite3 "SELECT student_id, name, email FROM students;"

# Update student email
sqlite3 database.sqlite3 "UPDATE students SET email='newemail@tut4life.ac.za' WHERE student_id='123456789';"

# Remove graduated/withdrawn students
sqlite3 database.sqlite3 "DELETE FROM students WHERE student_id='123456789';"
```

#### Exam Schedule Updates
```powershell
# View upcoming sessions
sqlite3 database.sqlite3 "SELECT class_name, date, start_time, end_time FROM classes WHERE date >= date('now');"

# Update session time
sqlite3 database.sqlite3 "UPDATE classes SET start_time='09:00', end_time='11:00' WHERE class_name='PROG101';"
```

#### Database Backup
```powershell
# Create backup (run daily)
$date = Get-Date -Format "yyyy-MM-dd"
Copy-Item database.sqlite3 "backups/database_$date.sqlite3"

# Keep last 7 days of backups
Get-ChildItem backups/*.sqlite3 | Where-Object {$_.LastWriteTime -lt (Get-Date).AddDays(-7)} | Remove-Item
```

---

### 3. System Checks

**Priority:** HIGH  
**Frequency:** Weekly (every Monday morning recommended)

#### Weekly Checklist

**Camera & Hardware Test**
- [ ] Open attendance page and verify camera feed shows
- [ ] Test face recognition with known student
- [ ] Check camera is properly positioned and lighting is adequate

**Face Recognition Module**
```powershell
# Test recognition accuracy
cd c:\Users\USER\SRSEVA_FR
python -c "import face_recognition; print('Face recognition module OK')"
```

**Database Connection**
```powershell
# Verify database is accessible
sqlite3 database.sqlite3 "SELECT COUNT(*) FROM students;"
sqlite3 database.sqlite3 "SELECT COUNT(*) FROM attendance;"
sqlite3 database.sqlite3 "PRAGMA integrity_check;"
```

**Application Launch**
```powershell
# Start the application
python app.py
# Verify it starts without errors on https://127.0.0.1:5000
```

**Email Notifications**
- [ ] Test email by approving/rejecting a test appeal
- [ ] Verify email arrives at student's institutional address
- [ ] Check email contains all required information

**Page Functionality Test**
- [ ] Login page - test admin and invigilator logins
- [ ] Student Registration - register a test student
- [ ] Attendance - mark test attendance
- [ ] Analytics - verify charts load correctly
- [ ] Performance Analytics - check exam score displays
- [ ] Appeals - submit and review test appeal

---

### 4. Performance Monitoring

**Priority:** MEDIUM  
**Frequency:** Weekly review of logs

#### Key Metrics to Monitor

**Recognition Speed**
- Check terminal logs for recognition times
- Look for patterns: `[RECOGNITION] Processing time: X.XX seconds`
- Target: < 3 seconds per student
- If slower: Consider retraining model or reducing image dataset size

**Error Logs**
```powershell
# Check for errors in recent runs
Select-String -Path "*.log" -Pattern "ERROR" | Select-Object -Last 20

# Monitor common errors
# - Port already in use
# - Database locked
# - Face not detected
# - Email send failures
```

**System Resource Usage**
```powershell
# Check if Python process is using excessive memory
Get-Process python | Select-Object CPU, PM, WS
```

#### Performance Optimization (Only if affecting user experience)
- If recognition is slow: Reduce number of comparison images
- If database queries are slow: Add indexes or clean old data
- If page loads slowly: Clear browser cache and check network

---

### 5. Security Updates

**Priority:** HIGH  
**Frequency:** Monthly

#### Security Checklist

**Database Security**
```powershell
# Ensure database is not publicly accessible
# Check file permissions
icacls database.sqlite3
# Should only allow current user access
```

**Authentication**
- [ ] Review user accounts monthly
- [ ] Remove inactive admin/invigilator accounts
- [ ] Ensure passwords follow complexity rules

**Access Tokens & Passwords**
```powershell
# Update Gmail App Password if compromised
# Edit .env file and update SMTP_PASSWORD
# Restart application after changes
```

**HTTPS Certificates**
- [ ] Check certificate expiry: `cert.pem` and `key.pem`
- [ ] Regenerate if expiring soon:
  ```powershell
  python generate_cert.py
  ```

**Sensitive Data**
- [ ] Never commit `.env` file to version control
- [ ] Ensure backups are stored securely
- [ ] Review who has access to the server

---

### 6. Feedback Loop

**Priority:** HIGH  
**Frequency:** End of each exam session

#### Collecting Feedback

**From Invigilators:**
- How long did attendance take?
- Were there any recognition failures?
- Did students wait too long?
- Any technical issues during the session?

**From Students:**
- Was registration process clear?
- Any problems with face recognition?
- Email notifications received promptly?
- Appeal process easy to use?

**From System Logs:**
- How many failed recognitions per session?
- Average attendance processing time
- Number of appeals submitted vs. approved
- Email delivery success rate

#### Prioritizing Fixes

**Critical (Fix Immediately):**
- System crashes or won't start
- Face recognition completely failing
- Data loss or corruption
- Security vulnerabilities

**High Priority (Fix within 1 week):**
- Slow recognition affecting attendance flow
- Email notifications not sending
- Appeals not processing correctly
- Analytics showing incorrect data

**Medium Priority (Fix within 1 month):**
- UI improvements for better usability
- Minor bugs that have workarounds
- Performance optimizations
- Additional requested features

**Low Priority (Consider for next version):**
- Cosmetic improvements
- Nice-to-have features
- Non-critical enhancements

---

### 7. Documentation

**Priority:** MEDIUM  
**Frequency:** After each fix or update

#### Maintenance Log Format

```markdown
## [Date: YYYY-MM-DD] Version X.X.X

### Issues Fixed
- **Issue:** [Brief description]
- **Cause:** [Root cause]
- **Fix:** [What was changed]
- **Tested:** [How it was verified]

### Updates Done
- **Update:** [What was updated]
- **Reason:** [Why it was needed]
- **Impact:** [Who/what it affects]

### Known Issues
- **Issue:** [Current problems]
- **Workaround:** [Temporary solution]
- **Planned Fix:** [Future resolution]
```

#### Example Entry
```markdown
## [Date: 2025-11-11] Version 1.2.0

### Issues Fixed
- **Issue:** Performance Analytics showing "Cannot read properties of undefined"
- **Cause:** Data structure mismatch between backend API and frontend display
- **Fix:** Updated displayTopPerformers(), displayEfficiencyLeaders(), and displaySupportNeeded() to use correct field names (name instead of first_name/last_name)
- **Tested:** Loaded Performance Analytics with exam scores data - displays correctly

### Updates Done
- **Update:** Changed predicate mark from dropdown to text input
- **Reason:** Students need to enter their actual predicate mark (not select from preset values)
- **Impact:** All students registering for sessions - minimum mark validation enforced at 40

### Known Issues
- None currently
```

---

## 🛠️ Common Maintenance Tasks

### Restart the Application
```powershell
# Stop running instance
taskkill /F /IM python.exe

# Start fresh
cd c:\Users\USER\SRSEVA_FR
python app.py
```

### Clear Old Data
```powershell
# Remove attendance records older than 1 year
sqlite3 database.sqlite3 "DELETE FROM attendance WHERE datetime(timestamp) < datetime('now', '-1 year');"

# Archive old appeals
sqlite3 database.sqlite3 "DELETE FROM absence_appeals WHERE datetime(created_at) < datetime('now', '-6 months');"
```

### Retrain Face Recognition Model
```powershell
# The model retrains automatically when:
# 1. A new student registers
# 2. Existing student re-registers
# No manual intervention needed for MVP
```

### Reset Test Data
```powershell
# Reset test appeal to pending
sqlite3 database.sqlite3 "UPDATE absence_appeals SET status='pending', reviewed_by=NULL, reviewed_at=NULL WHERE id=1;"
```

---

## 📞 Emergency Contacts

**System Developer:** Thulane Masilela  
**Phone:** 0660557877  
**Email:** thulanemasilela8@gmail.com  

**For Critical Issues:**
1. Document the error (screenshot/logs)
2. Note what action caused it
3. Contact developer immediately
4. Do not restart system until advised

---

## 🔄 Version History

| Version | Date | Changes | Maintainer |
|---------|------|---------|------------|
| 1.0.0 | 2025-10-15 | Initial MVP release | Thulane Masilela |
| 1.1.0 | 2025-11-01 | Added appeals system | Thulane Masilela |
| 1.2.0 | 2025-11-11 | Fixed performance analytics, updated registration | Thulane Masilela |

---

## 📚 Additional Resources

- **Email Setup Guide:** `EMAIL_SETUP.md`
- **MVP Features:** `MVP_COMPLETE.md`
- **Enhancement Plan:** `MVP_ENHANCEMENT_PLAN.md`
- **Implementation Status:** `IMPLEMENTATION_STATUS.md`

---

## ⚙️ MVP Maintenance Philosophy

> "Maintenance in the MVP stage means keeping the SRSEVA system stable, usable, and reliable with minimal effort and cost — just enough to collect real-world feedback and ensure the core functions (face recognition, entry validation, and attendance recording) work consistently."

**Key Principles:**
1. **Fix what's broken** - Don't add features during maintenance
2. **Keep it simple** - Minimal intervention is best
3. **Document everything** - Future you will thank present you
4. **Listen to users** - They know what hurts
5. **Secure first** - No shortcuts on security
6. **Test before deploy** - Even small changes need verification

---

*Last Updated: November 11, 2025*  
*Next Review: December 11, 2025*
