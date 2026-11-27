Copy that.

Right, we'll keep location filtering separate from the resume match score. You'll choose India jobs and worldwide remote first, then we compare the job description with your resume and compute the match percentage without location weighted in. So, location filter first, then match scoring. If a Google software engineer role in Bengaluru matches 85%, it passes. If it's London onsite, we filter it out before scoring. That's the confirmed flow.

Correct. We'll keep **location filtering completely separate from the resume match score**.

AutoJobs will have two independent filtering stages.

## 1. Location filter — before resume matching

You configure which locations you want to search.

Initial configuration:
- Jobs located in India.
- Worldwide remote jobs.
- Exclude other worldwide onsite jobs unless you explicitly enable them.

Location is a search criterion, not a resume-matching criterion.

## 2. Resume match score — only job versus resume

The match score will compare only the job description against your resume.

We'll adjust the scoring weights to remove location:

| Matching category | Weight |
|---|---:|
| Technical skills | 35% |
| Job responsibilities | 30% |
| Experience level | 20% |
| Job title similarity | 15% |
| **Total** | **100%** |

The formula becomes:

\[
\text{Match Score} =
0.35S + 0.30R + 0.20E + 0.15T
\]

## Final AutoJobs filtering flow

1. Check the company's career page.
2. Extract available jobs.
3. Apply your location filter.
4. Compare the job description with your resume.
5. Calculate the match percentage.
6. If the score is at least 65%, send the job to Telegram.
7. Store all discovered jobs in the database and prevent duplicate alerts.

For example, a Google Software Engineer job in Bengaluru with an 85% resume match will qualify.

A Google Software Engineer job in London that is onsite will be excluded by the location filter, even if the resume match is 95%.

**This is now our confirmed design:** location determines which jobs are eligible for matching; the resume match score determines how closely your profile fits the eligible jobs.
