const BRAND_TITLE = "Agent Runtime";

// The display title is fixed; projectName stays an infrastructure identifier.
export function formatBrandTitle(_projectName: string, userId?: string | null): string {
  const id = userId?.trim();
  return id ? `${BRAND_TITLE} (${id})` : BRAND_TITLE;
}
