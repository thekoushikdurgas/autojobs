Good question, let me outline it cleanly. AutoJobs will calculate the 65% match score by comparing each job description with your resume using a weighted scoring algorithm, so the score is explained, not just a mystery number. You'll see why something matched and what's missing. We'll start with that and keep the threshold configurable, beginning at 65%. Next quick question: do you also want location filtering, or should the score handle location inside the match?

AutoJobs will calculate the 65% match score by comparing each job description with your resume using a **weighted scoring algorithm**.

The important distinction is that 65% does not mean you have 65% of all the skills. It means the job's requirements, responsibilities, experience level, and other criteria have an estimated 65% alignment with your resume.

We'll make the score explainable, so every notification tells you *why* a job matched and which requirements are missing.

## 1. Match score calculation

We'll use these initial weights:

| Matching category | Weight |
| --- | ---: |
| Technical skills | 30% |
| Job responsibilities | 25% |
| Experience level | 20% |
| Job title similarity | 15% |
| Location and work mode | 10% |
| **Total** | **100%** |

Each category receives a score from 0 to 100.

The final formula is:

\[
\begin{aligned}
\text{Match Score} ={}&
0.30S + 0.25R + 0.20E\\
&+ 0.15T + 0.10L
\end{aligned}
\]

Where:

- \(S\) = Technical skills match
- \(R\) = Responsibilities match
- \(E\) = Experience match
- \(T\) = Job title similarity
- \(L\) = Location and work-mode match

## 2. Example calculation

Suppose NVIDIA publishes a Backend Software Engineer position.

AutoJobs compares the job with your resume and produces these scores:

| Category | Your score | Weighted score |
| --- | ---: | ---: |
| Technical skills | 80 | 24 |
| Responsibilities | 90 | 22.5 |
| Experience | 75 | 15 |
| Job title | 90 | 13.5 |
| Location | 100 | 10 |
| **Total** | | **85%** |

Calculation:

\[
24+22.5+15+13.5+10=85
\]

The resulting match score is **85%**, so AutoJobs sends you a high-priority Telegram notification.

## 3. How technical skills are matched

This is the most important part.

Suppose the job requires:

| Required skill | Importance | Resume match |
| --- | ---: | ---: |
| Python | High | 100% |
| FastAPI | High | 100% |
| PostgreSQL | Medium | 100% |
| Kubernetes | Medium | 100% |
| CUDA | High | 0% |

AutoJobs should not treat all five skills equally. CUDA may be a critical requirement, while PostgreSQL may be a preferred skill.

We can assign importance levels:

- Required or critical skill: higher weight
- Preferred skill: medium weight
- Optional skill: lower weight

The skills score is calculated using weighted coverage rather than a simple count of matching keywords.

For example, if the job requires Python, FastAPI, and Kubernetes, your experience with those technologies can count even if the job description uses slightly different wording.

## 4. Notification rules

**80–100%**
**Excellent match**

High-priority Telegram notification.

---

**65–79%**
**Good match**

Normal Telegram notification.

---

**Below 65%**
**Low match**

Store the job in the database, but don't notify by default.

One additional rule: if a job has a mandatory requirement you clearly don't meet, AutoJobs can flag it as a potential blocker even when the overall score is high.

This prevents a job from appearing suitable merely because its title and several technologies match your resume.

**For the first version, we'll use this explainable weighted algorithm, with a configurable 65% notification threshold.** The weights can later be calibrated using the jobs you actually consider relevant.
