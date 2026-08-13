# Email Notification Setup Guide

## Overview
The system now supports email notifications for:
1. **Student Registration Confirmation** - Automatic emails sent when students register
2. **Bulk Session Notifications** - Admins can send announcements to all students in an exam session

## Environment Configuration

To enable email functionality, set the following environment variables:

### Windows PowerShell
```powershell
$env:SMTP_SERVER="smtp.gmail.com"
$env:SMTP_PORT="587"
$env:SMTP_USERNAME="your-email@gmail.com"
$env:SMTP_PASSWORD="your-app-password"
$env:FROM_EMAIL="your-email@gmail.com"
```

### Windows Command Prompt
```cmd
set SMTP_SERVER=smtp.gmail.com
set SMTP_PORT=587
set SMTP_USERNAME=your-email@gmail.com
set SMTP_PASSWORD=your-app-password
set FROM_EMAIL=your-email@gmail.com
```

### Linux/Mac
```bash
export SMTP_SERVER="smtp.gmail.com"
export SMTP_PORT="587"
export SMTP_USERNAME="your-email@gmail.com"
export SMTP_PASSWORD="your-app-password"
export FROM_EMAIL="your-email@gmail.com"
```

## Gmail Configuration

If using Gmail:

1. **Enable 2-Factor Authentication** on your Google account
2. **Generate an App Password**:
   - Go to: https://myaccount.google.com/apppasswords
   - Select "Mail" and your device
   - Copy the generated 16-character password
   - Use this as your `SMTP_PASSWORD` (not your regular Gmail password)

3. **Gmail Settings**:
   ```
   SMTP_SERVER=smtp.gmail.com
   SMTP_PORT=587
   ```

## Other Email Providers

### Outlook/Office 365
```
SMTP_SERVER=smtp-mail.outlook.com
SMTP_PORT=587
```

### Yahoo Mail
```
SMTP_SERVER=smtp.mail.yahoo.com
SMTP_PORT=587
```

### Custom SMTP Server
```
SMTP_SERVER=mail.yourdomain.com
SMTP_PORT=587 (or 465 for SSL)
```

## Testing Email Configuration

To test if emails are working:

1. **Register a test student** with a valid email address
2. **Check the console output** for:
   - `"Email sent successfully to [email]"` - Success
   - `"WARNING: SMTP not configured"` - Environment variables not set
   - `"Email send failed: [error]"` - Check your credentials

3. **Check the student's inbox** (and spam folder)

## Using the Notification System

### For Admins:

1. Navigate to **Notifications** in the menu
2. Select an exam session
3. Enter email subject and message
4. Preview the message
5. Click "Send Notification"

The system will:
- Send personalized emails to all students with registered emails
- Show success/failure statistics
- List any failed deliveries

## Database Changes

The migration added an `email` column to the `students` table:
```sql
ALTER TABLE students ADD COLUMN email TEXT;
CREATE INDEX idx_students_email ON students(email);
```

## Features

### Registration Email
Automatically sent when a student registers:
```
Subject: Exam Registration Confirmation
Body: Includes session name, time slot, and student ID
```

### Bulk Notifications
Admins can send custom messages to all students in a session:
- Exam schedule changes
- Important reminders
- Last-minute announcements
- Results notifications

## Troubleshooting

### Emails Not Sending

1. **Check environment variables are set**:
   ```powershell
   echo $env:SMTP_SERVER
   ```

2. **Verify SMTP credentials** are correct

3. **Check firewall** - Ensure port 587 is not blocked

4. **Review console output** for detailed error messages

### "Authentication Failed"
- Verify username and password
- For Gmail: Use App Password, not regular password
- Enable "Less secure app access" (if available)

### "Connection Timeout"
- Check SMTP server address
- Verify port number (587 for TLS, 465 for SSL)
- Check network/firewall settings

## Security Notes

- **Never commit credentials** to version control
- Use environment variables or secure secret management
- Consider using a dedicated email account for notifications
- Monitor email sending limits (Gmail: 500/day for free accounts)

## Production Recommendations

1. **Use a transactional email service**:
   - SendGrid
   - Amazon SES
   - Mailgun
   - Postmark

2. **Implement retry logic** for failed sends

3. **Add email queue** for bulk notifications (Celery/RQ)

4. **Log all email activities** for audit trails

5. **Add unsubscribe functionality** if required by regulations
