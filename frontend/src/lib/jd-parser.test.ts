import { describe, expect, it } from "vitest";
import { extractTechSkills, parseJobDescription } from "./jd-parser";

const MONGODB_SE3_JD = `MongoDB's mission is to empower innovators to create, transform, and disrupt industries by unleashing the power of software and data. We are looking for a Software Engineer 3 to join our Cloud Services team and build highly available, fault-tolerant distributed systems. What you’ll do - Design, build, and maintain scalable backend services in Go and Python - Own the full software development lifecycle from architecture to production - Collaborate with product managers and cross-functional engineering teams - Participate in on-call rotations and improve observability with OpenTelemetry Requirements - 4+ years of professional software engineering experience - Strong proficiency in Go, Python, or Java - Experience building distributed systems, microservices, or cloud-native APIs - Solid understanding of PostgreSQL or MongoDB data modeling Nice to haves - Experience with Kubernetes, Docker, and AWS - Familiarity with Terraform and CI/CD pipelines What is in it for you - Competitive base salary, equity, and annual bonus - Comprehensive medical, dental, and vision coverage - Flexible time off and generous parental leave About MongoDB MongoDB is the leading modern, general-purpose database platform, trusted by tens of thousands of organizations worldwide. MongoDB is an equal opportunity employer and welcomes applicants without regard to race, color, religion, or protected veteran status. Requisition ID 4273612229`;

describe("parseJobDescription", () => {
  it("handles empty or nullish input gracefully", () => {
    expect(parseJobDescription("")).toEqual({ sections: [] });
    expect(parseJobDescription("   \n  ")).toEqual({ sections: [] });
    expect(parseJobDescription(null)).toEqual({ sections: [] });
    expect(parseJobDescription(undefined)).toEqual({ sections: [] });
  });

  it("parses the flat MongoDB Software Engineer 3 JD into structured sections and requisitionId", () => {
    const parsed = parseJobDescription(MONGODB_SE3_JD);

    expect(parsed.requisitionId).toBe("4273612229");
    expect(parsed.sections.map((s) => s.heading)).toEqual([
      undefined,
      "What you’ll do",
      "Requirements",
      "Nice to haves",
      "What is in it for you",
      "About MongoDB",
      undefined,
    ]);

    const [overview, whatYouDo, requirements, niceToHaves, benefits, about, legal] = parsed.sections;

    expect(overview.kind).toBe("overview");
    expect(overview.paragraphs[0]).toContain("MongoDB's mission is to empower innovators");
    expect(overview.bullets).toEqual([]);

    expect(whatYouDo.kind).toBe("section");
    expect(whatYouDo.bullets).toEqual([
      "Design, build, and maintain scalable backend services in Go and Python",
      "Own the full software development lifecycle from architecture to production",
      "Collaborate with product managers and cross-functional engineering teams",
      "Participate in on-call rotations and improve observability with OpenTelemetry",
    ]);

    expect(requirements.kind).toBe("section");
    expect(requirements.bullets).toHaveLength(4);
    expect(requirements.bullets[0]).toBe("4+ years of software engineering experience".replace("software", "professional software"));

    expect(niceToHaves.kind).toBe("section");
    expect(niceToHaves.bullets).toEqual([
      "Experience with Kubernetes, Docker, and AWS",
      "Familiarity with Terraform and CI/CD pipelines",
    ]);

    expect(benefits.kind).toBe("section");
    expect(benefits.bullets).toHaveLength(3);

    expect(about.kind).toBe("about");
    expect(about.paragraphs[0]).toContain("leading modern, general-purpose database platform");

    expect(legal.kind).toBe("legal");
    expect(legal.paragraphs[0]).toContain("equal opportunity employer");
    expect(legal.paragraphs[0]).not.toContain("4273612229");
  });

  it("preserves hyphenated words and numeric ranges inside bullet items", () => {
    const jd = `Requirements - 4 - 6 years of full-stack engineering experience - Build real-time, end-to-end data pipelines`;
    const parsed = parseJobDescription(jd);

    expect(parsed.sections).toHaveLength(1);
    expect(parsed.sections[0].heading).toBe("Requirements");
    expect(parsed.sections[0].bullets).toEqual([
      "4 - 6 years of full-stack engineering experience",
      "Build real-time, end-to-end data pipelines",
    ]);
  });

  it("parses standard newline-separated markdown and plain-text JDs", () => {
    const jd = [
      "Role Overview",
      "We are seeking a Staff Backend Engineer to architect core trading systems.",
      "",
      "## Key Responsibilities",
      "- Design high-throughput services in Java and Go.",
      "* Lead architectural reviews for Kafka pipelines.",
      "• Mentor senior and mid-level engineers.",
      "",
      "Qualifications & Experience:",
      "1. 8+ years of experience building distributed systems.",
      "2. Deep expertise with PostgreSQL and Kubernetes.",
      "",
      "About Morgan Stanley Engineering",
      "Morgan Stanley Technology builds platforms that power global capital markets.",
      "",
      "Req ID: MS-90812",
    ].join("\n");

    const parsed = parseJobDescription(jd);

    expect(parsed.requisitionId).toBe("MS-90812");
    expect(parsed.sections).toHaveLength(4);

    expect(parsed.sections[0]).toEqual({
      heading: "Role Overview",
      kind: "overview",
      paragraphs: ["We are seeking a Staff Backend Engineer to architect core trading systems."],
      bullets: [],
    });

    expect(parsed.sections[1]).toEqual({
      heading: "Key Responsibilities",
      kind: "section",
      paragraphs: [],
      bullets: [
        "Design high-throughput services in Java and Go.",
        "Lead architectural reviews for Kafka pipelines.",
        "Mentor senior and mid-level engineers.",
      ],
    });

    expect(parsed.sections[2]).toEqual({
      heading: "Qualifications & Experience",
      kind: "section",
      paragraphs: [],
      bullets: [
        "8+ years of experience building distributed systems.",
        "Deep expertise with PostgreSQL and Kubernetes.",
      ],
    });

    expect(parsed.sections[3]).toEqual({
      heading: "About Morgan Stanley Engineering",
      kind: "about",
      paragraphs: ["Morgan Stanley Technology builds platforms that power global capital markets."],
      bullets: [],
    });
  });

  it("does not misclassify 'About the Role' as company 'about' block", () => {
    const jd = `About the Role\nYou will build developer tools.\n\nAbout Us\nWe are a small team.`;
    const parsed = parseJobDescription(jd);

    expect(parsed.sections[0].kind).toBe("overview");
    expect(parsed.sections[1].kind).toBe("about");
  });
});

describe("extractTechSkills", () => {
  it("returns empty array for empty or non-matching text", () => {
    expect(extractTechSkills("")).toEqual([]);
    expect(extractTechSkills(null)).toEqual([]);
    expect(extractTechSkills("Looking for a people manager to lead operations.")).toEqual([]);
  });

  it("extracts deduplicated tech skills in order of appearance", () => {
    const skills = extractTechSkills(MONGODB_SE3_JD);
    expect(skills).toEqual([
      "MongoDB",
      "Distributed Systems",
      "Go",
      "Python",
      "OpenTelemetry",
      "Java",
      "Microservices",
      "PostgreSQL",
      "Kubernetes",
      "Docker",
      "AWS",
      "Terraform",
      "CI/CD",
    ]);
  });

  it("handles C++, C#, .NET, and avoids false positives on lowercase 'go'", () => {
    const text = "We go fast using TypeScript, Next.js, C++, C#, .NET, and Rust.";
    expect(extractTechSkills(text)).toEqual([
      "TypeScript",
      "Next.js",
      "C++",
      "C#",
      ".NET",
      "Rust",
    ]);
  });
});
