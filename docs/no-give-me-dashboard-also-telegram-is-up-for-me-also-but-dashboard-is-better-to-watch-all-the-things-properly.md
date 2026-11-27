Great choice, I'll include that neatly.

Excellent. The AutoJobs dashboard will be a central control panel for monitoring companies, resume matching results, and Telegram notifications. Next question, since AutoJobs runs on your server, do you prefer a private dashboard only via your server or VPN, or a domain with login?

Excellent. The AutoJobs dashboard will be a central control panel for monitoring all companies, discovered jobs, resume matching, and Telegram notifications.

We now have another confirmed project requirement: **AutoJobs will provide both a web dashboard and Telegram notifications.**

## AutoJobs dashboard — proposed features

### AutoJobs Dashboard

**24/7 monitoring**

Companies

### 200+

Future capacity

Match threshold

### 65%

Telegram alerts

Monitoring

### 24/7

Continuous workers

Notifications

### Telegram

Job alerts

---

Dashboard sections

- Overview — new jobs, matching jobs, active companies

- Companies — manually add companies or import CSV/JSON

- Jobs — search, filter, sort and view all discovered jobs

- Resume matching — match scores, matching skills and skill gaps

- Monitoring — worker status, last check, errors and next check

- Notifications — Telegram delivery history and retry status

- Settings — location filters, match threshold and monitoring interval

## Updated project decisions

| Feature | Confirmed |
|---|---|
| Company management | Manual entry + CSV/JSON import |
| Company storage | PostgreSQL |
| Monitoring interval | Same interval for all companies |
| Monitoring | 24/7 persistent service |
| Job storage | All discovered jobs |
| Location | India + worldwide remote |
| Resume matching | Weighted score, location excluded |
| Minimum match | 65% |
| Reposts | Track history and notify again if qualifying |
| Notifications | Telegram |
| Dashboard | Web dashboard |

## Next question — Dashboard access

Since AutoJobs will run on your own server, we should protect the dashboard and its company/job data.

Would you prefer:

**A.** A private dashboard accessible only through your server or VPN.

**B.** A dashboard accessible through a domain with username and password login.

**C.** A dashboard accessible publicly, but protected with authentication.

I recommend **B or C with authentication**, depending on whether you want to access AutoJobs remotely from your phone or laptop.
