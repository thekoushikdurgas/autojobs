export type JDSectionKind = "overview" | "section" | "about" | "legal";

export interface JDSection {
  heading?: string;
  paragraphs: string[];
  bullets: string[];
  kind: JDSectionKind;
}

export interface ParsedJobDescription {
  sections: JDSection[];
  requisitionId?: string;
}

// Known section headings that frequently appear inline in flat scraped JDs.
// Ordered longest-first inside alternation where prefixes overlap.
const INLINE_HEADING_PHRASES = [
  // Overview / Role
  "About the Opportunity",
  "About the Position",
  "About this Role",
  "About the Role",
  "About the Team",
  "Position Summary",
  "Role Overview",
  "Job Summary",
  "The Opportunity",
  "The Role",
  "The Team",
  "Who We Are",
  "Overview",
  "Summary",

  // Responsibilities
  "What you['’]ll be doing",
  "What you['’]ll work on",
  "What you['’]ll do",
  "What you will do",
  "Key Responsibilities",
  "Core Responsibilities",
  "Your Responsibilities",
  "Responsibilities",
  "In this role,? you will",
  "In This Role",
  "How you['’]ll contribute",
  "Your Impact",
  "Day to Day",

  // Requirements / Qualifications
  "Qualifications & Experience",
  "Qualifications and Experience",
  "Minimum Qualifications",
  "Preferred Qualifications",
  "Required Qualifications",
  "Basic Qualifications",
  "Qualifications",
  "Skills & Experience",
  "Experience & Skills",
  "Required Skills",
  "Preferred Skills",
  "Requirements",
  "What we['’]re looking for",
  "What you['’]ll bring",
  "What you bring",
  "Who you are",
  "Must haves?",

  // Nice to haves / Bonus
  "Nice[- ]to[- ]haves?",
  "Nice to Have",
  "Bonus Points",
  "Desired Skills",
  "Good to have",

  // Benefits / Compensation
  "What is in it for you",
  "What['’]s in it for you",
  "Compensation & Benefits",
  "Perks & Benefits",
  "Total Rewards",
  "What We Offer",
  "Why Join Us",
  "Benefits",

  // Legal / EEO
  "Equal Employment Opportunity",
  "Equal Opportunity Employer",
  "EEO Statement",
  "Applicant Privacy Notice",
  "Privacy Notice",
  "Accommodations?",
  "Diversity & Inclusion",
];

const INLINE_HEADING_SOURCE = INLINE_HEADING_PHRASES.join("|");

const OVERVIEW_HEADING_RE =
  /^(?:role\s+overview|overview|summary|job\s+summary|position\s+summary|about\s+(?:the|this)\s+(?:role|team|position|opportunity|job)|the\s+(?:role|team|opportunity)|who\s+we\s+are|introduction)$/i;

const LEGAL_HEADING_RE =
  /^(?:equal\s+(?:employment\s+)?opportunity(?:\s+employer)?|eeo(?:\s+statement)?|diversity\s*(?:&|and)\s*inclusion|accommodations?|applicant\s+privacy(?:\s+notice)?|privacy\s+notice|legal)$/i;

const ABOUT_COMPANY_HEADING_RE =
  /^[Aa]bout\s+(?!(?:the|this)\s+(?:role|team|position|opportunity|job)\b)(?:us|the\s+company|[A-Z][\w&.,'-]*(?:\s+[A-Z0-9][\w&.,'-]*){0,4})$/;

const LEGAL_BODY_RE =
  /\b(?:equal\s+opportunity\s+employer|without\s+regard\s+to\s+race|protected\s+veteran\s+status|reasonable\s+accommodation|e-verify)\b/i;

const REQUISITION_ID_RE =
  /\b(?:Requisition\s*ID|Req(?:uisition)?\s*(?:ID|#)|Job\s*ID)\s*[:#-]?\s*([A-Z0-9][A-Z0-9_-]{2,})\b/i;

const BULLET_LINE_RE = /^\s*(?:[-*•●▪◦]|\d+[.)])\s+(.+)$/;

/**
 * Extracts a trailing or standalone Requisition ID and returns the cleaned text.
 */
function extractRequisitionId(text: string): { text: string; requisitionId?: string } {
  const match = text.match(REQUISITION_ID_RE);
  if (!match) {
    return { text };
  }
  const requisitionId = match[1].trim();
  const fullMatch = match[0];
  const idx = match.index ?? -1;

  // Strip the requisition token if it appears on its own line or near the end of the JD.
  let cleaned = text;
  if (idx >= 0) {
    const before = text.slice(0, idx);
    const after = text.slice(idx + fullMatch.length);
    const isLineStart = before.length === 0 || /[\n\r]\s*$/.test(before);
    const isNearEnd = after.trim().length === 0 || /^[\s.,;)]*$/.test(after);
    if (isLineStart || isNearEnd) {
      cleaned = `${before.replace(/[ \t]+$/, "")} ${after.replace(/^[ \t]+/, "")}`.trim();
    }
  }

  return { text: cleaned, requisitionId };
}

/**
 * Inserts newline boundaries before known inline headings and `About <Company>` blocks
 * when scraped job descriptions arrive as a single flat paragraph.
 */
function expandInlineHeadings(text: string): string {
  const knownRe = new RegExp(
    `(^|[ \\t]+)(${INLINE_HEADING_SOURCE})(:?)(?=[ \\t]*$|[ \\t]+-[ \\t]+|[ \\t]+[A-Z0-9])`,
    "gi"
  );
  const aboutRe =
    /(^|[ \t]+)(?<!\b(?:more|all|hear|care|think|talk|know|excited|passionate|concerned)[ \t]+)(About[ \t]+(?!(?:the|this)[ \t]+(?:role|team|position|opportunity|job)\b)(?:Us|the[ \t]+Company|[A-Z][A-Za-z0-9&.,'-]*(?:[ \t]+[A-Z][A-Za-z0-9&.,'-]*){0,3}))(:?)(?=[ \t]*$|[ \t]+[A-Z])/g;

  return text
    .split("\n")
    .map((line) => {
      const trimmed = line.trim();
      if (!trimmed) return "";
      if (BULLET_LINE_RE.test(trimmed) || isStandaloneHeading(trimmed, undefined)) {
        return trimmed;
      }

      let out = trimmed.replace(knownRe, (full, prefix: string, heading: string, colon: string) => {
        const trimmedHeading = heading.trim();
        if (!/^[A-Z]/.test(trimmedHeading)) {
          return full;
        }
        const cleanPrefix = prefix.replace(/[ \t]+$/, "");
        const sep = prefix.length > 0 ? `${cleanPrefix}\n\n` : "";
        return `${sep}${trimmedHeading}${colon}\n`;
      });

      out = out.replace(aboutRe, (_m, prefix: string, heading: string, colon: string) => {
        const cleanPrefix = prefix.replace(/[ \t]+$/, "");
        const sep = prefix.length > 0 ? `${cleanPrefix}\n\n` : "";
        return `${sep}${heading.trim()}${colon}\n`;
      });

      return out.trim();
    })
    .join("\n");
}

/**
 * Splits inline ` - ` or ` • ` bullet chains onto separate lines while preserving
 * hyphenated words (`full-stack`) and numeric ranges (`4 - 6 years`).
 */
function expandInlineBullets(line: string): string[] {
  const trimmed = line.trim();
  if (!trimmed) return [];

  // Already a standard bullet line — still check if it has chained ` - ` items inside.
  const bulletSplitRe = /(?<!\b\d+)\s+(?:-|•|●)\s+(?=(?:[A-Z]|\d+\+?)(?!\s*(?:years?|yrs?|months?|weeks?|%|x)\b))/g;

  // Handle a line that starts with `- Item 1 - Item 2` or `Item 1 - Item 2`
  const parts = trimmed.split(bulletSplitRe);
  if (parts.length <= 1) {
    return [trimmed];
  }

  return parts
    .map((part, index) => {
      const p = part.trim();
      if (!p) return "";
      if (index === 0) {
        return p;
      }
      return `- ${p}`;
    })
    .filter(Boolean);
}

function classifyHeading(heading: string | undefined, isFirstSection: boolean): JDSectionKind {
  if (!heading) {
    return isFirstSection ? "overview" : "section";
  }
  const clean = heading.replace(/[:\s]+$/, "").trim();
  if (LEGAL_HEADING_RE.test(clean)) return "legal";
  if (ABOUT_COMPANY_HEADING_RE.test(clean) || /^about\s+(?:us|the\s+company)$/i.test(clean)) {
    return "about";
  }
  if (OVERVIEW_HEADING_RE.test(clean)) return "overview";
  return "section";
}

function isStandaloneHeading(line: string, nextLine: string | undefined): boolean {
  const clean = line.trim();
  if (!clean || clean.length > 80) return false;
  if (BULLET_LINE_RE.test(clean)) return false;

  // Explicit markdown heading
  if (/^#{1,4}\s+\S/.test(clean)) return true;

  // Ends with colon (e.g. "Requirements:") and is short
  if (clean.endsWith(":") && clean.length <= 65 && !clean.includes(". ")) return true;

  // Matches known heading phrase or About <Company>
  const knownHeadingExact = new RegExp(`^(?:${INLINE_HEADING_SOURCE})$`, "i");
  if (knownHeadingExact.test(clean)) return true;
  if (ABOUT_COMPANY_HEADING_RE.test(clean)) return true;

  // Short title-like line followed by bullets, without sentence-ending punctuation
  if (
    nextLine &&
    BULLET_LINE_RE.test(nextLine.trim()) &&
    !/[.!?]$/.test(clean) &&
    clean.split(/\s+/).length <= 7
  ) {
    return true;
  }

  return false;
}

function cleanHeadingText(line: string): string {
  return line
    .trim()
    .replace(/^#{1,4}\s+/, "")
    .replace(/:\s*$/, "")
    .trim();
}

export function parseJobDescription(raw: string | null | undefined): ParsedJobDescription {
  if (!raw || !raw.trim()) {
    return { sections: [] };
  }

  // Normalize line endings and tabs
  const normalized = raw.replace(/\r\n?/g, "\n").replace(/\t+/g, " ").trim();
  const { text: withoutReq, requisitionId } = extractRequisitionId(normalized);

  if (!withoutReq) {
    return { sections: [], requisitionId };
  }

  const expandedHeadings = expandInlineHeadings(withoutReq);
  const rawLines = expandedHeadings.split("\n");

  const lines: string[] = [];
  for (const rawLine of rawLines) {
    const trimmed = rawLine.trim();
    if (!trimmed) {
      lines.push("");
      continue;
    }
    const expanded = expandInlineBullets(trimmed);
    lines.push(...expanded);
  }

  const sections: JDSection[] = [];
  let current: JDSection = {
    paragraphs: [],
    bullets: [],
    kind: "overview",
  };

  const pushCurrentIfNonEmpty = () => {
    if (current.heading || current.paragraphs.length > 0 || current.bullets.length > 0) {
      sections.push(current);
    }
  };

  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];
    if (!line) continue;

    // Look ahead to next non-empty line
    let nextLine: string | undefined;
    for (let j = i + 1; j < lines.length; j++) {
      if (lines[j]) {
        nextLine = lines[j];
        break;
      }
    }

    if (isStandaloneHeading(line, nextLine)) {
      pushCurrentIfNonEmpty();
      const heading = cleanHeadingText(line);
      current = {
        heading,
        paragraphs: [],
        bullets: [],
        kind: classifyHeading(heading, sections.length === 0),
      };
      continue;
    }

    const bulletMatch = line.match(BULLET_LINE_RE);
    if (bulletMatch) {
      const bulletText = bulletMatch[1].trim();
      if (bulletText) {
        current.bullets.push(bulletText);
      }
      continue;
    }

    // Check if this paragraph is EEO/legal boilerplate embedded at the end of an About/other section
    if (LEGAL_BODY_RE.test(line) && current.kind !== "legal" && sections.length > 0) {
      const splitLegal = line.match(
        /^([\s\S]+?[.!?])\s+([^.!?]*\b(?:equal\s+opportunity\s+employer|without\s+regard\s+to\s+race|protected\s+veteran\s+status|reasonable\s+accommodation|e-verify)\b[\s\S]*)$/i
      );
      if (splitLegal) {
        current.paragraphs.push(splitLegal[1].trim());
        pushCurrentIfNonEmpty();
        current = {
          paragraphs: [splitLegal[2].trim()],
          bullets: [],
          kind: "legal",
        };
      } else {
        pushCurrentIfNonEmpty();
        current = {
          paragraphs: [line],
          bullets: [],
          kind: "legal",
        };
      }
      continue;
    }

    current.paragraphs.push(line);
  }

  pushCurrentIfNonEmpty();

  return {
    sections,
    ...(requisitionId ? { requisitionId } : {}),
  };
}

interface SkillMatcher {
  label: string;
  pattern: RegExp;
}

const TECH_SKILL_MATCHERS: SkillMatcher[] = [
  { label: "TypeScript", pattern: /\bTypeScript\b/i },
  { label: "JavaScript", pattern: /\bJavaScript\b/i },
  { label: "Python", pattern: /\bPython\b/i },
  { label: "Go", pattern: /(?:\bGo\b|\bGolang\b)/ }, // case-sensitive for "Go"
  { label: "Java", pattern: /\bJava\b/i },
  { label: "Rust", pattern: /\bRust\b/i },
  { label: "C++", pattern: /(?:^|[\s,;/(\[])C\+\+(?=$|[\s,;.)\]/])/ },
  { label: "C#", pattern: /(?:^|[\s,;/(\[])C#(?=$|[\s,;.)\]/])/ },
  { label: "Scala", pattern: /\bScala\b/i },
  { label: "Kotlin", pattern: /\bKotlin\b/i },
  { label: "Swift", pattern: /\bSwift\b/i },
  { label: "Ruby", pattern: /\bRuby\b/i },
  { label: "PHP", pattern: /\bPHP\b/i },
  { label: "React", pattern: /\bReact(?:\.js)?\b/i },
  { label: "Next.js", pattern: /\bNext\.?js\b/i },
  { label: "Node.js", pattern: /\bNode\.?js\b/i },
  { label: "Vue", pattern: /\bVue(?:\.js)?\b/i },
  { label: "Angular", pattern: /\bAngular\b/i },
  { label: "Tailwind CSS", pattern: /\bTailwind(?:\s*CSS)?\b/i },
  { label: "FastAPI", pattern: /\bFastAPI\b/i },
  { label: "Django", pattern: /\bDjango\b/i },
  { label: "Spring Boot", pattern: /\bSpring\s+Boot\b/i },
  { label: ".NET", pattern: /(?:^|[\s,;/(\[])\.NET(?=$|[\s,;.)\]/])/i },
  { label: "GraphQL", pattern: /\bGraphQL\b/i },
  { label: "gRPC", pattern: /\bgRPC\b/i },
  { label: "REST", pattern: /\bREST(?:ful)?\b/ },
  { label: "SQL", pattern: /\bSQL\b/i },
  { label: "PostgreSQL", pattern: /\b(?:PostgreSQL|Postgres)\b/i },
  { label: "MySQL", pattern: /\bMySQL\b/i },
  { label: "MongoDB", pattern: /\bMongoDB\b/i },
  { label: "Redis", pattern: /\bRedis\b/i },
  { label: "Elasticsearch", pattern: /\bElasticsearch\b/i },
  { label: "Kafka", pattern: /\b(?:Apache\s+)?Kafka\b/i },
  { label: "Spark", pattern: /\b(?:Apache\s+)?Spark\b/i },
  { label: "Airflow", pattern: /\bAirflow\b/i },
  { label: "Snowflake", pattern: /\bSnowflake\b/i },
  { label: "Docker", pattern: /\bDocker\b/i },
  { label: "Kubernetes", pattern: /\bKubernetes\b/i },
  { label: "Terraform", pattern: /\bTerraform\b/i },
  { label: "AWS", pattern: /\bAWS\b/ },
  { label: "GCP", pattern: /\b(?:GCP|Google\s+Cloud)\b/i },
  { label: "Azure", pattern: /\bAzure\b/i },
  { label: "Linux", pattern: /\bLinux\b/i },
  { label: "Git", pattern: /\bGit\b/i },
  { label: "CI/CD", pattern: /\bCI\/CD\b/i },
  { label: "OpenTelemetry", pattern: /\bOpenTelemetry\b/i },
  { label: "Prometheus", pattern: /\bPrometheus\b/i },
  { label: "Grafana", pattern: /\bGrafana\b/i },
  { label: "PyTorch", pattern: /\bPyTorch\b/i },
  { label: "TensorFlow", pattern: /\bTensorFlow\b/i },
  { label: "Distributed Systems", pattern: /\bDistributed\s+Systems\b/i },
  { label: "Microservices", pattern: /\bMicroservices\b/i },
];

/**
 * Extracts a deduplicated list of recognized tech skills from raw JD text
 * as a deterministic fallback when structured `required_skills` is empty.
 */
export function extractTechSkills(text: string | null | undefined): string[] {
  if (!text || !text.trim()) return [];

  const matched: Array<{ label: string; index: number }> = [];
  for (const { label, pattern } of TECH_SKILL_MATCHERS) {
    const m = pattern.exec(text);
    if (m) {
      matched.push({ label, index: m.index });
    }
  }

  matched.sort((a, b) => a.index - b.index);
  return matched.map((item) => item.label);
}
