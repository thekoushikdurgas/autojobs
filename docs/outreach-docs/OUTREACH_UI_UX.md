# Outreach — UI/UX Specification

## 1. Experience goals

- Make the relationship history visible before the user contacts someone.
- Make campaign eligibility and blockers understandable.
- Separate draft generation, approval, authorization, and sending.
- Make replies and next actions easy to review.
- Show evidence behind AI recommendations.
- Keep the interface consistent with the existing thekoushikdurgas.in dashboard and design system.

## 2. Navigation

Suggested dashboard navigation:
- Overview
- People & Relationships
- Companies
- Campaigns
- Conversations
- Follow-ups
- Analytics
- Settings & Policies

Campaign creation should offer:
- Networking
- Warm outreach
- Cold outreach
- Job referrals
- Business/partnership

## 3. Overview dashboard

Widgets:
- Active campaigns.
- Pending approvals.
- Replies needing review.
- Follow-ups due.
- Campaigns near expiry.
- Recent referrals and opportunities.
- Sender account health.
- Recent policy blocks and delivery failures.

Every metric must have a definition and a link to the records behind it.

## 4. People profile

Sections:
1. Identity and verified email addresses.
2. Current and historical employment.
3. Public/professional profile links.
4. Relationship classification and evidence.
5. Shared context and introductions.
6. Campaign participation.
7. Conversation timeline.
8. Suppression/contact preferences.
9. AI enrichment history and confidence.

Actions:
- Edit contact.
- Verify details.
- Add relationship event.
- View conversation.
- Add to campaign.
- Mark do-not-contact.

## 5. Company profile

Sections:
- Company overview and official website.
- Career page and job list.
- Employee/contact records.
- Supplied/verified email status.
- Existing relationships.
- Outreach campaigns and conversation history.
- Hiring and opportunity signals with sources.

Clearly distinguish known employees from campaign-eligible recipients.

## 6. Campaign builder

Use a step-based builder:
1. Campaign type and objective.
2. Audience and data sources.
3. Opportunity/job selection.
4. Sender account.
5. Sequence and follow-up rules.
6. Approval and authorization mode.
7. Schedule, timezone, and expiry.
8. Validation summary and activation.

Show blockers inline. Do not hide policy failures behind generic error messages.

## 7. Job referral builder

Required sections:
- Resume selector and version.
- Match threshold (default 65%; policy-controlled).
- Job age window (30 days).
- Active-job status.
- Weekly discovery cadence.
- Fixed campaign expiry (30 days after start).
- Company and employee recipient list.
- Recipient source and verification.
- Duplicate/outreach history.
- Sender account selection.
- Follow-up sequence.
- Manual approval or authorized automatic mode.

Show per-job match evidence and why each recipient is relevant. Allow exclusion with a recorded reason.

## 8. Message studio

Layout:
- Recipient and company context.
- Relationship evidence.
- Job/opportunity context.
- Subject and body editor.
- AI draft explanation with source references.
- Factual-claim warnings.
- Sender account and thread context.
- Validation results.
- Save draft, regenerate selected section, approve, reject.

Never show a message as approved merely because AI generated it.

## 9. Approval center

Features:
- Individual approval.
- Batch approval with visible scope/count.
- Message preview.
- Recipient and source evidence.
- Policy validation status.
- Sender identity.
- Campaign authorization.
- Approve, reject, request edit.

Batch approval must not silently include messages added after the review snapshot.

## 10. Conversations

Use a Gmail-like thread view where possible:
- Contact identity.
- Company and campaign context.
- Full thread chronology.
- Reply classification and confidence.
- Pending follow-ups.
- Suggested next action.
- Mark reviewed and associate/unassociate controls.

Do not auto-associate ambiguous replies without review.

## 11. Follow-up manager

Views:
- Due today.
- Scheduled.
- Awaiting approval.
- Paused.
- Cancelled.
- Blocked.
- Failed.

For each item show:
- Original message/thread.
- Recipient.
- Campaign and job.
- Due date/time and timezone.
- Stop-condition evaluation.
- Approval requirement.
- Cancellation/block reason.

## 12. Analytics

Filters:
- Date range.
- Workspace.
- Campaign type.
- Campaign.
- Sender account.
- Company.
- Job.

Show:
- Unique eligible recipients.
- Messages approved, queued, provider-accepted, delivered where known, bounced, failed.
- Unique replies and positive replies.
- Referrals, meetings, interviews, and opportunities.
- Follow-up contribution.
- Opt-outs and suppressions.
- Duplicate sends prevented.

Do not use open rate as the primary success metric.

## 13. UX states

Every major screen needs:
- Loading.
- Empty state with useful next action.
- Partial data.
- Permission denied.
- Integration disconnected.
- Validation failed.
- Campaign paused/expired.
- Retryable failure.
- Terminal failure.
- Stale data warning.
- AI uncertainty/review required.

## 14. Accessibility and responsive behavior

- Keyboard-accessible controls and dialogs.
- Visible focus states.
- Semantic labels and error messages.
- Do not rely on color alone for campaign/message status.
- Responsive desktop, tablet, and mobile layouts.
- Confirm destructive or high-impact actions.
- Provide timezone labels for all scheduled times.

## 15. Visual design direction

Use the existing product design system. Recommended interaction style:
- Clear data-dense tables with filters and saved views.
- Compact status chips with textual labels.
- Side panels for contact/company context.
- Split-pane inbox.
- Evidence panels for AI decisions.
- Timeline components for relationship and campaign activity.
- Avoid decorative dashboards that obscure actionable records.
