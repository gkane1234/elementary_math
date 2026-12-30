import type { Metadata } from "next";
import { Suspense } from "react";
import { ArchetypeDevExplorer } from "@/components/ArchetypeDevExplorer";
import "./archetype-dev.css";

export const metadata: Metadata = {
  title: "Archetype Explorer (Dev)",
  description:
    "Unlisted read-only workbench for browsing Challenge-Graph v2 archetypes, generating live samples, inspecting cross-course difficulty placement, and testing scoring knobs.",
  robots: {
    index: false,
    follow: false,
  },
};

function ExplorerFallback() {
  return (
    <section className="arch-panel arch-loading-panel" aria-busy="true">
      <p>Loading archetype catalog and difficulty workbench…</p>
    </section>
  );
}

export default function DevArchetypesPage() {
  return (
    <Suspense fallback={<ExplorerFallback />}>
      <ArchetypeDevExplorer />
    </Suspense>
  );
}
