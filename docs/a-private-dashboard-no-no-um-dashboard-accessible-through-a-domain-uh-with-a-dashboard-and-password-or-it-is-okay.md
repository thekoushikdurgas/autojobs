Got it, we'll go with a domain plus login for secure access. Last question: do you want the dashboard to show all companies and their latest jobs, or only the jobs that pass the 65% match? Decided. AutoJobs will have a web dashboard accessible through your domain with login, so you can use it from any device securely. Next question: for the first version, should AutoJobs support only you as a single administrator, or multiple users later

Confirmed. AutoJobs will have a **web dashboard accessible through your own domain, protected by username and password authentication**.

You will be able to access it from your phone, laptop, or any other device with a browser.

## Dashboard deployment architecture

**Your domain**
Example: autojobs.yourdomain.com

**HTTPS + Reverse Proxy**
Nginx · TLS certificate · Secure connection

**Dashboard Login**
Username + Password · Secure session

**AutoJobs Web Application**
Companies · Jobs · Matching · Monitoring · Notifications

**Backend API + PostgreSQL**
Private database and background workers

Security requirements:

- HTTPS for all dashboard access.
- Passwords stored as secure hashes, never plain text.
- No public registration in the initial version.
- PostgreSQL accessible only internally, not directly from the internet.
- Rate limiting and secure session management.
- Telegram bot token and database credentials stored in server environment secrets.

## Next question — Dashboard users

For the first version, should AutoJobs support:

**A. Single administrator:** Only you can log in and manage companies, jobs, settings, and notifications.

**B. Multiple users:** Different users can create their own resume profiles, company lists, filters, and Telegram notifications.

I recommend starting with **A — single administrator**, while designing the database so multiple users can be added later without rebuilding the system.
