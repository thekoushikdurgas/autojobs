Okay, I'm tracking with you. Understood. So AutoJobs is a rule-based, automated career page monitoring system, not an AI agent. You give it a list of companies, it checks their career pages, and sends new job alerts to your Telegram bot. Let's shape it step by step. Question 1: Should AutoJobs notify you about every new job, or only certain roles like Software Engineer in a specific location?

Understood. AutoJobs is not an AI agent. It is a **rule-based, automated career-page monitoring system**.

You provide a list of companies. AutoJobs continuously monitors their career pages, detects newly published jobs, and sends job notifications to your Telegram bot.

The core workflow is:

Company career pages → Monitoring algorithm → New job detection → Database → Telegram notification

We'll design this project step by step. I'll ask you questions about the requirements, and based on your answers, we'll finalize the architecture and then build the codebase.

### Question 1: Which jobs should AutoJobs notify you about?

Suppose NVIDIA publishes 100 new jobs today.

Should AutoJobs:

1. Notify you about every new job published by NVIDIA and Google, regardless of role or location?
2. Notify you only about jobs matching your preferred job titles, locations, experience levels, or technologies?

For example, Software Engineer, Backend Engineer, AI Engineer, or Machine Learning Engineer in India.

**Which approach do you want: all new jobs, or only matching jobs?**
