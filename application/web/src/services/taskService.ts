import type { AppConfig, HistoryMode, ModeLabel, Task } from "../types";
import type { CreateTaskDefaults } from "./appDataService";

export const MAX_TASK_TITLE_LENGTH = 50;

export function sortTasks(tasks: Task[]): Task[] {
  return [...tasks].sort((a, b) => {
    if (a.pinned !== b.pinned) return a.pinned ? -1 : 1;
    const updatedDiff =
      new Date(b.updated_at).getTime() - new Date(a.updated_at).getTime();
    if (updatedDiff !== 0) return updatedDiff;
    // Tie-break so identical updated_at (e.g. after global settings sync) keeps
    // newer conversations above older ones instead of UUID order.
    return new Date(b.created_at).getTime() - new Date(a.created_at).getTime();
  });
}

/** Most recently updated task, ignoring pin order (for entry / delete fallback). */
export function mostRecentlyUpdatedTask(tasks: Task[]): Task | null {
  if (tasks.length === 0) return null;
  return [...tasks].sort(
    (a, b) =>
      new Date(b.updated_at).getTime() - new Date(a.updated_at).getTime(),
  )[0];
}

export function titleFromPrompt(prompt: string): string {
  return prompt.trim().slice(0, MAX_TASK_TITLE_LENGTH) || "New task";
}

export const MODE_AGENT = "Agent";
export const MODE_AGENT_CHAT = "Agent (Chat)";
export const MODE_OPTIONS: ModeLabel[] = [MODE_AGENT, MODE_AGENT_CHAT];

/** Streamlit "Agent" => history Disable, "Agent (Chat)" => history Enable. */
export function modeToHistoryMode(mode: string): HistoryMode {
  return mode === MODE_AGENT_CHAT ? "Enable" : "Disable";
}

export function historyModeToMode(history: HistoryMode | undefined): ModeLabel {
  return history === "Enable" ? MODE_AGENT_CHAT : MODE_AGENT;
}

function firstOr<T>(list: T[] | undefined, fallback: T): T {
  return list && list.length > 0 ? list[0] : fallback;
}

export function buildFallbackTaskDefaults(config: AppConfig): CreateTaskDefaults {
  return {
    model_name: config.default_model,
    mcp_servers: config.default_mcp_servers ?? [],
    platform: config.default_platform ?? firstOr(config.platforms, "AgentCore"),
    agent_type:
      config.default_agent_type ?? firstOr(config.agent_types, "langgraph"),
    history_mode: config.default_history_mode ?? "Enable",
  };
}

/** New tasks inherit platform / agent_type / mode from the active task when present. */
export function buildNewTaskDefaults(
  config: AppConfig,
  activeTask: Task | null,
): CreateTaskDefaults {
  const base = buildFallbackTaskDefaults(config);
  return {
    ...base,
    platform: activeTask?.platform ?? base.platform,
    agent_type: activeTask?.agent_type ?? base.agent_type,
    history_mode: activeTask?.history_mode ?? base.history_mode,
  };
}


/** Client-only composer state — not listed in the sidebar until the first message. */
export function buildDraftTask(config: AppConfig): Task {
  return {
    id: "",
    user_id: "",
    title: "New task",
    runtime_session_id: "",
    model_name: config.default_model ?? "",
    mcp_servers: config.default_mcp_servers ?? [],
    platform: config.default_platform ?? firstOr(config.platforms, "AgentCore"),
    agent_type:
      config.default_agent_type ?? firstOr(config.agent_types, "langgraph"),
    history_mode: config.default_history_mode ?? "Enable",
    pinned: false,
    created_at: "",
    updated_at: "",
  };
}

export function applyPatchToConfigDefaults(
  config: AppConfig,
  patch: Partial<Task>,
): AppConfig {
  return {
    ...config,
    ...(patch.model_name !== undefined
      ? { default_model: patch.model_name }
      : {}),
    ...(patch.mcp_servers !== undefined
      ? { default_mcp_servers: patch.mcp_servers }
      : {}),
    ...(patch.platform !== undefined ? { default_platform: patch.platform } : {}),
    ...(patch.agent_type !== undefined
      ? { default_agent_type: patch.agent_type }
      : {}),
    ...(patch.history_mode !== undefined
      ? { default_history_mode: patch.history_mode }
      : {}),
  };
}

export function applyTaskTitleFromPrompt(
  tasks: Task[],
  taskId: string,
  prompt: string,
): Task[] {
  return sortTasks(
    tasks.map((task) =>
      task.id === taskId && (task.title === "New task" || !task.title)
        ? {
            ...task,
            title: titleFromPrompt(prompt),
            updated_at: new Date().toISOString(),
          }
        : task,
    ),
  );
}
