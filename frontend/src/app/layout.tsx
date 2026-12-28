import type { Metadata } from "next";
import { Toaster } from "sonner";
import { AuthProvider } from "@/lib/auth";
import "./globals.css";

export const metadata: Metadata = {
  title: "InfraHireJobs — Career Monitoring & Matching Desk",
  description:
    "24/7 career-page monitoring, explainable resume matching, grounded resume tailoring, and outreach automation.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <head>
        <link rel="preconnect" href="https://fonts.googleapis.com" />
        <link
          rel="preconnect"
          href="https://fonts.gstatic.com"
          crossOrigin="anonymous"
        />
        {/* eslint-disable-next-line @next/next/no-page-custom-font */}
        <link
          rel="stylesheet"
          href="https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@400;500;600&family=Plus+Jakarta+Sans:wght@400;500;600;700&display=swap"
        />
      </head>
      <body
        suppressHydrationWarning
        className="min-h-screen antialiased bg-[var(--canvas)] text-[var(--ink)] font-sans selection:bg-[var(--signal-soft)] selection:text-[var(--signal-hover)]"
      >
        <AuthProvider>{children}</AuthProvider>
        <Toaster
          position="bottom-right"
          closeButton
          toastOptions={{
            style: {
              background: "var(--surface)",
              color: "var(--ink)",
              border: "1px solid var(--border-strong)",
              boxShadow: "var(--shadow-elevated)",
              borderRadius: "var(--radius-md)",
              fontSize: "13px",
            },
          }}
        />
      </body>
    </html>
  );
}
