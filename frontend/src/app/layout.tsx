import type { Metadata } from "next";
import { JetBrains_Mono, Plus_Jakarta_Sans } from "next/font/google";
import { Toaster } from "sonner";
import "./globals.css";

const plusJakartaSans = Plus_Jakarta_Sans({
  subsets: ["latin"],
  weight: ["400", "500", "600", "700"],
  variable: "--font-sans",
  display: "swap",
});

const jetbrainsMono = JetBrains_Mono({
  subsets: ["latin"],
  weight: ["400", "500", "600"],
  variable: "--font-mono",
  display: "swap",
});

export const metadata: Metadata = {
  title: "AutoJobs — Career Monitoring & Matching Desk",
  description:
    "Self-hosted 24/7 career-page monitoring, explainable resume matching, and Telegram alert dashboard.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html
      lang="en"
      className={`${plusJakartaSans.variable} ${jetbrainsMono.variable}`}
    >
      <body className="min-h-screen antialiased bg-[var(--canvas)] text-[var(--ink)] font-sans selection:bg-[var(--signal-soft)] selection:text-[var(--signal-hover)]">
        {children}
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
