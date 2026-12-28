import { parseJobDescription, type JDSection } from "@/lib/jd-parser";

interface FormattedJobDescriptionProps {
  description: string | null | undefined;
  className?: string;
}

function SectionBlock({ section }: { section: JDSection }) {
  if (section.kind === "about") {
    return (
      <section className="rounded-[var(--radius-md)] bg-[var(--surface-subtle)] border border-[var(--border)] p-4 sm:p-5 space-y-2.5">
        {section.heading && (
          <h3 className="text-base font-semibold tracking-[-0.015em] text-[var(--ink)]">
            {section.heading}
          </h3>
        )}
        {section.paragraphs.map((p, idx) => (
          <p key={idx} className="text-sm leading-relaxed text-[var(--ink-secondary)]">
            {p}
          </p>
        ))}
        {section.bullets.length > 0 && (
          <ul className="space-y-2 pt-1">
            {section.bullets.map((b, idx) => (
              <li
                key={idx}
                className="flex items-start gap-2.5 text-sm leading-relaxed text-[var(--ink-secondary)]"
              >
                <span
                  className="mt-2 w-1.5 h-1.5 rounded-full bg-[var(--signal)] shrink-0"
                  aria-hidden="true"
                />
                <span>{b}</span>
              </li>
            ))}
          </ul>
        )}
      </section>
    );
  }

  if (section.kind === "legal") {
    return (
      <section className="pt-3 border-t border-[var(--border-subtle)] space-y-2">
        {section.heading && (
          <h3 className="text-xs font-semibold uppercase tracking-[0.06em] text-[var(--ink-tertiary)]">
            {section.heading}
          </h3>
        )}
        {section.paragraphs.map((p, idx) => (
          <p key={idx} className="text-xs leading-relaxed text-[var(--ink-muted)]">
            {p}
          </p>
        ))}
        {section.bullets.length > 0 && (
          <ul className="space-y-1.5">
            {section.bullets.map((b, idx) => (
              <li
                key={idx}
                className="flex items-start gap-2 text-xs leading-relaxed text-[var(--ink-muted)]"
              >
                <span
                  className="mt-1.5 w-1 h-1 rounded-full bg-[var(--ink-muted)] shrink-0"
                  aria-hidden="true"
                />
                <span>{b}</span>
              </li>
            ))}
          </ul>
        )}
      </section>
    );
  }

  return (
    <section className="space-y-2.5">
      {section.heading && (
        <h3 className="text-base font-semibold tracking-[-0.015em] text-[var(--ink)]">
          {section.heading}
        </h3>
      )}
      {section.paragraphs.map((p, idx) => (
        <p key={idx} className="text-[15px] leading-[1.65] text-[var(--ink-secondary)]">
          {p}
        </p>
      ))}
      {section.bullets.length > 0 && (
        <ul className="space-y-2 pt-0.5">
          {section.bullets.map((b, idx) => (
            <li
              key={idx}
              className="flex items-start gap-2.5 text-[15px] leading-[1.6] text-[var(--ink-secondary)]"
            >
              <span
                className="mt-2.5 w-1.5 h-1.5 rounded-full bg-[var(--signal)] shrink-0"
                aria-hidden="true"
              />
              <span>{b}</span>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

export function FormattedJobDescription({
  description,
  className = "",
}: FormattedJobDescriptionProps) {
  const { sections, requisitionId } = parseJobDescription(description);

  if (sections.length === 0 && !requisitionId) {
    return (
      <p className={`text-sm text-[var(--ink-muted)] max-w-3xl ${className}`.trim()}>
        No job description provided.
      </p>
    );
  }

  return (
    <div className={`max-w-3xl space-y-6 ${className}`.trim()}>
      {sections.map((section, idx) => (
        <SectionBlock key={`${section.heading || section.kind}-${idx}`} section={section} />
      ))}

      {requisitionId && (
        <div className="pt-2">
          <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-[var(--radius-sm)] bg-[var(--surface-subtle)] border border-[var(--border)] font-mono text-xs text-[var(--ink-tertiary)] tabular-nums">
            Requisition ID {requisitionId}
          </span>
        </div>
      )}
    </div>
  );
}
