import { api } from "../api";
import type { SessionInfo } from "../api";
import { buildFallbackTaskDefaults } from "./taskService";
import type {
  AgentType,
  AppConfig,
  HistoryMode,
  Message,
  Platform,
  Task,
} from "../types";

export type CreateTaskDefaults = {
  model_name?: string;
  mcp_servers?: string[];
  platform?: Platform;
  agent_type?: AgentType;
  history_mode?: HistoryMode;
};

function sanitizeError(error: unknown, fallback: string): Error {
  if (error instanceof Error) {
    console.error(fallback, error);
  } else if (error !== undefined) {
    console.error(fallback, error);
  }
  return new Error(fallback);
}

/** Orchestrates session, config, and task API calls for the App shell. */
export const appDataService = {
  async loadBootState(): Promise<{
    config: AppConfig;
    userId: string | null;
  }> {
    try {
      const config = await api.getConfig();
      const session = await api.getSession();
      const userId = session?.user_id?.trim() || null;
      return {
        config,
        userId,
      };
    } catch (error) {
      throw sanitizeError(error, "Failed to load application configuration.");
    }
  },

  async login(userId: string): Promise<SessionInfo> {
    try {
      return await api.login(userId);
    } catch (error) {
      throw sanitizeError(error, "Login failed. Please check your User ID.");
    }
  },

  async logout(): Promise<void> {
    try {
      await api.clearSession();
    } catch (error) {
      throw sanitizeError(error, "Logout failed.");
    }
  },

  async listTasksSorted(sort: (tasks: Task[]) => Task[]): Promise<Task[]> {
    try {
      const { tasks } = await api.listTasks();
      return sort(tasks);
    } catch (error) {
      throw sanitizeError(error, "Failed to load tasks.");
    }
  },

  async getMessages(taskId: string): Promise<Message[]> {
    try {
      const { messages } = await api.getMessages(taskId);
      return messages;
    } catch (error) {
      throw sanitizeError(error, "Failed to load messages.");
    }
  },

  async createTask(defaults: CreateTaskDefaults): Promise<Task> {
    try {
      return await api.createTask(defaults);
    } catch (error) {
      throw sanitizeError(error, "Failed to create task.");
    }
  },

  async ensureInitialTask(
    config: AppConfig,
    sort: (tasks: Task[]) => Task[],
  ): Promise<Task> {
    try {
      const latest = sort((await api.listTasks()).tasks);
      if (latest.length > 0) return latest[0];
      return await api.createTask(buildFallbackTaskDefaults(config));
    } catch (error) {
      throw sanitizeError(error, "Failed to initialize task.");
    }
  },

  async patchTask(taskId: string, patch: Partial<Task>): Promise<Task> {
    try {
      return await api.patchTask(taskId, patch);
    } catch (error) {
      if (error instanceof Error && error.message) throw error;
      throw sanitizeError(error, "Failed to update task.");
    }
  },

  async deleteTask(taskId: string): Promise<void> {
    try {
      await api.deleteTask(taskId);
    } catch (error) {
      throw sanitizeError(error, "Failed to delete task.");
    }
  },
};
