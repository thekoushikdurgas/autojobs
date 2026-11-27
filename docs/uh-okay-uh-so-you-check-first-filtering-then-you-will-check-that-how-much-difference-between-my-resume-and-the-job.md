Right, comparing the fit now, just a second. Exactly. AutoJobs will first filter for relevant jobs, then compare each job description to your resume to calculate a match score. My recommendation is: 80 to 100 percent, high priority ping; 65 to 79, normal ping; below 65, store it, but no notification. Want to go with 65 percent as the minimum for the first version?

Exactly. AutoJobs will use a **two-stage job filtering and matching algorithm**. First, it will identify relevant jobs. Then it will compare each job description against your resume to calculate how closely you match.

## AutoJobs job selection workflow

STAGE 1
**Initial job filtering**

- Software engineering and related roles
- India-based jobs
- Worldwide remote jobs
- Relevant experience levels
- Relevant job titles and technologies

STAGE 2
**Resume-to-job matching**

- Compare required skills with your resume
- Compare job responsibilities with your experience
- Identify missing or weak skills
- Evaluate experience-level compatibility
- Calculate an overall match percentage

FINAL RESULT
**Ranked job notifications**

Send matching jobs to Telegram with the job link, match score, matching skills, and missing requirements.

## Example Telegram notification

New job detected — Software Engineer
Example notification format
**Resume match: 82%**
**Company:** NVIDIA

**Location:** Bengaluru, India

**Matching skills:** Python, APIs, Docker, distributed systems

**Skill gaps:** CUDA, GPU programming

**Experience match:** Strong

[View job posting](https://www.nvidia.com/en-us/about-nvidia/careers/)

The important point is that AutoJobs will not simply search for a job title. It will evaluate the actual job description and compare it with your resume.

## Next question: What match score should trigger a Telegram notification?

My recommendation is:

- **80–100%:** Excellent match — send a high-priority notification.
- **65–79%:** Good match — send a normal notification.
- **Below 65%:** Do not notify by default, but keep the job stored in the database.

We can also include a configurable minimum score so you can adjust it later.

Would you like to use **65% as the minimum notification threshold** for the first version?
