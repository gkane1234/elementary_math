import type { Metadata } from "next";
import "katex/dist/katex.min.css";
import "./globals.css";
import { AuthProvider } from "@/components/AuthProvider";
import { SiteHeader } from "@/components/SiteHeader";
import { DifficultyKnobsDebug } from "@/components/DifficultyKnobsDebug";
import { isDebugEnabled } from "@/lib/debug-gate";

export const metadata: Metadata = {
  title: {
    default: "Gmath — Adaptive Math Worksheet Generator",
    template: "%s · Gmath",
  },
  description:
    "Printable math worksheets from Grade 6 through Calculus across 615 problem types, with ML-calibrated continuous difficulty and progressive topic ramps.",
  openGraph: {
    title: "Gmath — Adaptive Math Worksheet Generator",
    description:
      "Printable math worksheets from Grade 6 through Calculus across 615 problem types, with ML-calibrated continuous difficulty.",
    type: "website",
  },
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  const showDebug = isDebugEnabled();
  return (
    <html lang="en">
      <body>
        <AuthProvider>
          <main className="container">
            <SiteHeader />
            {children}
          </main>
          {showDebug ? <DifficultyKnobsDebug /> : null}
        </AuthProvider>
      </body>
    </html>
  );
}
