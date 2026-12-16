import type { ToolEvent } from "../types";

interface Props {
  event: ToolEvent;
}

export function formatToolInput(input: unknown): string {
  if (input === undefined || input === null) {
    return "(매개변수 없음)";
  }
  if (typeof input === "object" && !Array.isArray(input)) {
    const keys = Object.keys(input as Record<string, unknown>);
    if (keys.length === 0) {
      return "(매개변수 없음 — 기본값 사용)";
    }
  }
  return JSON.stringify(input, null, 2);
}

/** Make tool result / info payloads readable across multiple lines. */
export function formatToolPayload(data: string | undefined): string {
  if (!data) return "";

  try {
    const parsed = JSON.parse(data) as unknown;
    if (Array.isArray(parsed)) {
      const texts = parsed
        .filter(
          (block): block is { type: string; text: string } =>
            !!block &&
            typeof block === "object" &&
            (block as { type?: unknown }).type === "text" &&
            typeof (block as { text?: unknown }).text === "string",
        )
        .map((block) => block.text);
      if (texts.length > 0) {
        return texts.join("\n\n");
      }
    }
    return JSON.stringify(parsed, null, 2);
  } catch {
    // Python-style repr often embeds literal \n / \t escape sequences.
    return data.replace(/\\n/g, "\n").replace(/\\t/g, "\t");
  }
}

/** `Tools: {name}` or `Tools: {name} ({mcpServer})`. */
function formatToolLabel(tool?: string, mcpServer?: string): string {
  if (!tool) return "Tools";
  if (mcpServer) return `Tools: ${tool} (${mcpServer})`;
  return `Tools: ${tool}`;
}

function formatToolResultLabel(tool?: string, mcpServer?: string): string {
  if (!tool) return "Tool result";
  if (mcpServer) return `Tool result: ${tool} (${mcpServer})`;
  return `Tool result: ${tool}`;
}

/** Prefer explicit skillName, then fall back to get_skill_instructions input. */
export function skillNameFromEvent(event: ToolEvent): string | undefined {
  if (event.skillName) return event.skillName;
  if (event.tool !== "get_skill_instructions") return undefined;
  const input = event.input;
  if (!input || typeof input !== "object" || Array.isArray(input)) return undefined;
  const skillName = (input as Record<string, unknown>)["skill_name"];
  if (typeof skillName === "string" && skillName.trim()) return skillName.trim();
  return undefined;
}

export function ToolCallCard({ event }: Props) {
  if (event.type === "tool") {
    return (
      <details className="tool-card">
        <summary>{formatToolLabel(event.tool, event.mcpServer)}</summary>
        <pre>{formatToolInput(event.input)}</pre>
      </details>
    );
  }
  if (event.type === "tool_result") {
    return (
      <details className="tool-card">
        <summary>{formatToolResultLabel(event.tool, event.mcpServer)}</summary>
        <pre>{formatToolPayload(event.data)}</pre>
      </details>
    );
  }
  return (
    <details className="tool-card">
      <summary>Info</summary>
      <pre>{formatToolPayload(event.data)}</pre>
    </details>
  );
}
