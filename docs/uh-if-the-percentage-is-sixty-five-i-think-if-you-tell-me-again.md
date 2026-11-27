Sure, revisiting that answer now. Got it. We'll use option C: track job history and notify you again if a repost is detected and meets the 65% threshold. Next question: what should each Telegram notification include? For example, company, job title, location, match percentage, missing skills, and the apply link.

Understood. We'll use **Option C: track job history and notify you again when a qualifying job is reposted.**

The rule will be:

1. AutoJobs detects a job that was previously published.
2. It checks whether the job is a genuine repost or simply an update to the existing posting.
3. It preserves the previous job history in PostgreSQL.
4. It recalculates the resume match percentage.
5. If the job matches your location filter and the score is **65% or higher**, AutoJobs sends you a new Telegram notification.

For example, if NVIDIA reposts a Backend Engineer position next month with an 82% resume match, you'll receive another notification.

If the same job is merely updated without being genuinely reposted, AutoJobs will update its existing record rather than sending a duplicate alert.

## Next question: What information should each Telegram notification contain?

I recommend including:

- Company name and job title
- Job location and work mode
- Resume match percentage
- Matching skills
- Missing or weak skills
- Experience requirements
- Direct job application URL
- First published or reposted date

This will let you evaluate the opportunity directly from Telegram without opening every job posting.
