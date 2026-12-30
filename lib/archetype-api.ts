import type {
  ArchetypeCatalogResponse,
  ArchetypeGenerateRequest,
  ArchetypeGenerateResponse,
} from "./archetype-scoring";

export async function fetchArchetypeCatalog(): Promise<ArchetypeCatalogResponse> {
  const response = await fetch("/api/archetypes/catalog", { cache: "no-store" });
  if (!response.ok) {
    const err = await response.json().catch(() => ({ error: "Failed to load archetype catalog" }));
    throw new Error(err.error || "Failed to load archetype catalog");
  }
  return response.json();
}

export async function generateArchetypeSamples(
  payload: ArchetypeGenerateRequest,
): Promise<ArchetypeGenerateResponse> {
  const response = await fetch("/api/archetypes/generate", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!response.ok) {
    const err = await response.json().catch(() => ({ error: "Archetype generation failed" }));
    throw new Error(err.error || "Archetype generation failed");
  }
  return response.json();
}
