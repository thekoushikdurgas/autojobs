"use client";

import type { TailoredResume } from "@/lib/forge-types";

export function ResumeSheetPreview({
  resume,
  showDiffHighlights,
}: {
  resume: TailoredResume;
  showDiffHighlights: boolean;
}) {
  const contacts = [
    resume.basics.email,
    resume.basics.phone,
    resume.basics.location,
    resume.basics.linkedin,
    resume.basics.github,
    resume.basics.portfolio,
  ].filter((v): v is string => Boolean(v && v.trim()));

  return (
    <article className="bg-white text-[var(--diff-ink)] rounded-[var(--radius-md)] border border-[var(--border)] shadow-[var(--shadow-xs)] p-6 sm:p-8 text-[13px] leading-relaxed font-serif">
      {/* Header */}
      <header className="text-center pb-3 mb-4 border-b border-neutral-300">
        <h2 className="text-xl font-bold tracking-tight text-[var(--diff-ink)]">
          {resume.basics.name || "Candidate"}
        </h2>
        {resume.basics.headline && (
          <p className="text-xs italic text-neutral-600 mt-0.5">{resume.basics.headline}</p>
        )}
        {contacts.length > 0 && (
          <p className="text-[11px] text-neutral-600 mt-1 [overflow-wrap:anywhere]">
            {contacts.join("  •  ")}
          </p>
        )}
      </header>

      {/* Summary */}
      {resume.summary?.trim() && (
        <section className="mb-4">
          <h3 className="text-xs font-bold uppercase tracking-wider border-b border-neutral-300 pb-0.5 mb-2">
            Summary
          </h3>
          {showDiffHighlights &&
            resume.original_summary?.trim() &&
            resume.original_summary.trim() !== resume.summary.trim() && (
              <p className="mb-1.5">
                <span className="bg-[var(--diff-remove-bg)] line-through px-1 rounded-sm">
                  {resume.original_summary}
                </span>
              </p>
            )}
          <p>
            {showDiffHighlights &&
            resume.original_summary?.trim() &&
            resume.original_summary.trim() !== resume.summary.trim() ? (
              <span className="bg-[var(--diff-add-bg)] px-1 rounded-sm">{resume.summary}</span>
            ) : (
              resume.summary
            )}
          </p>
        </section>
      )}

      {/* Experience */}
      {resume.work?.length > 0 && (
        <section className="mb-4">
          <h3 className="text-xs font-bold uppercase tracking-wider border-b border-neutral-300 pb-0.5 mb-2">
            Experience
          </h3>
          <div className="space-y-3">
            {resume.work.map((w) => (
              <div key={w.source_entry_id}>
                <div className="flex flex-wrap items-baseline justify-between gap-2">
                  <div className="font-semibold">
                    {w.title} <span className="font-normal">— {w.company}</span>
                    {w.location ? (
                      <span className="font-normal text-neutral-600">, {w.location}</span>
                    ) : null}
                  </div>
                  <div className="text-xs italic text-neutral-600 tabular-nums">
                    {[w.start_date, w.end_date].filter(Boolean).join(" – ")}
                  </div>
                </div>
                <ul className="list-disc pl-5 mt-1 space-y-1">
                  {w.bullets.map((b) => {
                    const isReworded =
                      showDiffHighlights &&
                      b.change_type === "reworded" &&
                      b.original_text.trim() !== b.tailored_text.trim();
                    return (
                      <li key={b.source_bullet_id} className="space-y-0.5">
                        {isReworded && b.original_text.trim() && (
                          <div>
                            <span className="bg-[var(--diff-remove-bg)] line-through px-1 rounded-sm">
                              {b.original_text}
                            </span>
                          </div>
                        )}
                        <div>
                          {isReworded ? (
                            <span className="bg-[var(--diff-add-bg)] px-1 rounded-sm">
                              {b.tailored_text}
                            </span>
                          ) : (
                            b.tailored_text
                          )}
                        </div>
                      </li>
                    );
                  })}
                  {showDiffHighlights &&
                    (w.removed_bullets ?? []).map((rb) => (
                      <li key={`rm-${rb.source_bullet_id}`}>
                        <span className="bg-[var(--diff-remove-bg)] line-through px-1 rounded-sm">
                          {rb.original_text}
                        </span>
                      </li>
                    ))}
                </ul>
              </div>
            ))}
          </div>
        </section>
      )}

      {/* Projects */}
      {resume.projects?.length > 0 && (
        <section className="mb-4">
          <h3 className="text-xs font-bold uppercase tracking-wider border-b border-neutral-300 pb-0.5 mb-2">
            Projects
          </h3>
          <div className="space-y-2.5">
            {resume.projects.map((pr) => (
              <div key={pr.source_entry_id}>
                <div className="flex flex-wrap items-baseline justify-between gap-2">
                  <div className="font-semibold">
                    {pr.name}
                    {pr.role ? <span className="font-normal"> — {pr.role}</span> : null}
                  </div>
                  {(pr.start_date || pr.end_date) && (
                    <div className="text-xs italic text-neutral-600 tabular-nums">
                      {[pr.start_date, pr.end_date].filter(Boolean).join(" – ")}
                    </div>
                  )}
                </div>
                <ul className="list-disc pl-5 mt-1 space-y-1">
                  {pr.bullets.map((b) => {
                    const isReworded =
                      showDiffHighlights &&
                      b.change_type === "reworded" &&
                      b.original_text.trim() !== b.tailored_text.trim();
                    return (
                      <li key={b.source_bullet_id} className="space-y-0.5">
                        {isReworded && b.original_text.trim() && (
                          <div>
                            <span className="bg-[var(--diff-remove-bg)] line-through px-1 rounded-sm">
                              {b.original_text}
                            </span>
                          </div>
                        )}
                        <div>
                          {isReworded ? (
                            <span className="bg-[var(--diff-add-bg)] px-1 rounded-sm">
                              {b.tailored_text}
                            </span>
                          ) : (
                            b.tailored_text
                          )}
                        </div>
                      </li>
                    );
                  })}
                </ul>
              </div>
            ))}
          </div>
        </section>
      )}

      {/* Skills */}
      {resume.skills?.length > 0 && (
        <section className="mb-4">
          <h3 className="text-xs font-bold uppercase tracking-wider border-b border-neutral-300 pb-0.5 mb-2">
            Technical Skills
          </h3>
          <div className="space-y-1">
            {resume.skills.map((g, idx) => (
              <div key={`${g.category}-${idx}`}>
                <span className="font-semibold">{g.category}: </span>
                <span>{g.items.join(", ")}</span>
              </div>
            ))}
          </div>
        </section>
      )}

      {/* Education */}
      {resume.education?.length > 0 && (
        <section>
          <h3 className="text-xs font-bold uppercase tracking-wider border-b border-neutral-300 pb-0.5 mb-2">
            Education
          </h3>
          <div className="space-y-1">
            {resume.education.map((ed) => (
              <div key={ed.id} className="flex flex-wrap items-baseline justify-between gap-2">
                <div>
                  <span className="font-semibold">{ed.institution}</span>
                  {(ed.degree || ed.field) && (
                    <span> — {[ed.degree, ed.field].filter(Boolean).join(" in ")}</span>
                  )}
                  {ed.score ? <span className="text-neutral-600"> ({ed.score})</span> : null}
                </div>
                {(ed.start_date || ed.end_date) && (
                  <span className="text-xs italic text-neutral-600 tabular-nums">
                    {[ed.start_date, ed.end_date].filter(Boolean).join(" – ")}
                  </span>
                )}
              </div>
            ))}
          </div>
        </section>
      )}
    </article>
  );
}
