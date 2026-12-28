import type { Metadata } from "next";
import { Toaster } from "sonner";
import { AuthProvider } from "@/lib/auth";
import {
  buildFaqJsonLd,
  buildOrganizationJsonLd,
  buildWebSiteJsonLd,
} from "@/lib/seo";
import "./globals.css";

export const metadata: Metadata = {
  metadataBase: new URL("https://infrahirejobs.co"),
  title: "InfraHireJobs — Career Monitoring & Matching Desk",
  description:
    "24/7 career-page monitoring, explainable resume matching, grounded resume tailoring, and outreach automation.",
  alternates: {
    canonical: "/",
  },
  robots: {
    index: true,
    follow: true,
    googleBot: {
      index: true,
      follow: true,
      "max-snippet": -1,
      "max-image-preview": "large",
      "max-video-preview": -1,
    },
  },
  icons: {
    icon: [
      { url: "/favicon.ico", sizes: "any" },
      { url: "/favicon-32x32.png", sizes: "32x32", type: "image/png" },
      { url: "/favicon-16x16.png", sizes: "16x16", type: "image/png" },
    ],
    apple: [{ url: "/apple-icon.png", sizes: "180x180", type: "image/png" }],
  },
  openGraph: {
    title: "InfraHireJobs — Career Monitoring & Matching Desk",
    description:
      "24/7 career-page monitoring, explainable resume matching, grounded resume tailoring, and outreach automation.",
    url: "https://infrahirejobs.co",
    siteName: "InfraHireJobs",
    images: [{ url: "/logo.png", width: 256, height: 256, alt: "InfraHireJobs Logo" }],
    type: "website",
  },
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
        <script
          type="application/ld+json"
          dangerouslySetInnerHTML={{
            __html: JSON.stringify([
              buildOrganizationJsonLd(),
              buildWebSiteJsonLd(),
              buildFaqJsonLd(),
            ]),
          }}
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
