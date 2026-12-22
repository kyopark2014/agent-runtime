export type Platform = "AgentCore" | "Docker";
export type AgentType = "langgraph" | "strands" | "claude";
export type HistoryMode = "Enable" | "Disable";
/** Streamlit sidebar mode labels. */
export type ModeLabel = "Agent" | "Agent (Chat)";

export interface Task {
  id: string;
  user_id: string;
  title: string;
  runtime_session_id?: string;
  model_name: string;
  mcp_servers: string[];
  platform?: Platform;
  agent_type?: AgentType;
  /** "Disable" = Agent, "Enable" = Agent (Chat). */
  history_mode?: HistoryMode;
  pinned: boolean;
  created_at: string;
  updated_at: string;
  /** Present on search hits when a message matched the query. */
  snippet?: string | null;
}

export interface ToolEvent {
  type: "text" | "tool" | "tool_result" | "info";
  tool?: string;
  /** MCP server name when the tool belongs to a selected MCP server. */
  mcpServer?: string;
  /** Skill name when the tool is get_skill_instructions. */
  skillName?: string;
  input?: unknown;
  toolUseId?: string;
  data?: string;
}

export interface Message {
  id: string;
  task_id: string;
  role: "user" | "assistant";
  content: string;
  images: string[];
  tool_events: ToolEvent[];
  created_at: string;
}

export interface AppConfig {
  projectName: string;
  mcp_servers: string[];
  models: string[];
  platforms: Platform[];
  agent_types: AgentType[];
  /** Mode labels, e.g. ["Agent", "Agent (Chat)"]. */
  modes: ModeLabel[];
  default_model: string;
  default_mcp_servers: string[];
  default_platform?: Platform;
  default_agent_type?: AgentType;
  default_history_mode?: HistoryMode;
}

export interface StreamEvent {
  type: "token" | "text" | "tool" | "tool_result" | "info" | "done" | "error";
  data?: string;
  content?: string;
  images?: string[];
  tool_events?: ToolEvent[];
  tool?: string;
  input?: unknown;
  toolUseId?: string;
}
