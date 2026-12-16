/** Brand title: "AgentCore / projectName" (optionally with the logged-in user). */
export function formatBrandTitle(projectName: string, userId?: string | null): string {
  const cleaned = projectName.replace(/-/g, " ").trim();
  const name = !cleaned ? "agent" : cleaned;
  const id = userId?.trim();
  const base = `AgentCore / ${name}`;
  return id ? `${base} (${id})` : base;
}
