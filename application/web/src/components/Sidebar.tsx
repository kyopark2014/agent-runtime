import { useEffect, useRef, useState, type PointerEvent as ReactPointerEvent } from "react";
import { formatBrandTitle } from "../formatBrandTitle";
import { useTheme } from "../hooks/useTheme";
import {
  MODE_OPTIONS,
  historyModeToMode,
  modeToHistoryMode,
} from "../services/taskService";
import type { Theme } from "../theme";
import type { AgentType, AppConfig, Platform, Task } from "../types";
import { ConfigDrawer } from "./ConfigDrawer";
import { TaskListItem } from "./TaskListItem";
import {
  AgentTypeIcon,
  AppearanceIcon,
  ChevronIcon,
  CloseIcon,
  LogoutIcon,
  McpIcon,
  ModeIcon,
  ModelIcon,
  NewTaskIcon,
  PlatformIcon,
  SettingsIcon,
} from "./SidebarIcons";

export type DrawerKind =
  | "mode"
  | "mcp"
  | "model"
  | "platform"
  | "agent_type"
  | "appearance"
  | null;

const THEME_OPTIONS = ["Light", "Dark"] as const;
const DEFAULT_PLATFORMS: Platform[] = ["AgentCore", "Docker"];
const DEFAULT_AGENT_TYPES: AgentType[] = ["langgraph", "strands", "claude"];

function themeToLabel(theme: Theme): string {
  return theme === "light" ? "Light" : "Dark";
}

function labelToTheme(label: string): Theme {
  return label === "Light" ? "light" : "dark";
}

interface Props {
  userId: string;
  tasks: Task[];
  activeTask: Task | null;
  config: AppConfig | null;
  drawer: DrawerKind;
  open: boolean;
  onClose: () => void;
  onNewTask: () => void;
  onSelectTask: (id: string) => void;
  onOpenDrawer: (kind: DrawerKind) => void;
  onCloseDrawer: () => void;
  onPatchTask: (taskId: string, patch: Partial<Task>) => void | Promise<void>;
  onDeleteTask: (taskId: string) => void;
  onLogout: () => void;
  sidebarResizing?: boolean;
  onSidebarResizeStart?: (e: ReactPointerEvent<HTMLDivElement>) => void;
  onSidebarResizeReset?: () => void;
}

export function Sidebar({
  userId,
  tasks,
  activeTask,
  config,
  drawer,
  open,
  onClose,
  onNewTask,
  onSelectTask,
  onOpenDrawer,
  onCloseDrawer,
  onPatchTask,
  onDeleteTask,
  onLogout,
  sidebarResizing = false,
  onSidebarResizeStart,
  onSidebarResizeReset,
}: Props) {
  const modeBtnRef = useRef<HTMLButtonElement>(null);
  const mcpBtnRef = useRef<HTMLButtonElement>(null);
  const modelBtnRef = useRef<HTMLButtonElement>(null);
  const platformBtnRef = useRef<HTMLButtonElement>(null);
  const agentTypeBtnRef = useRef<HTMLButtonElement>(null);
  const appearanceBtnRef = useRef<HTMLButtonElement>(null);
  const settingsSectionRef = useRef<HTMLDivElement>(null);
  const [settingsExpanded, setSettingsExpanded] = useState(false);
  const { theme, setTheme } = useTheme();

  const mcpServers = activeTask?.mcp_servers ?? config?.default_mcp_servers ?? [];
  const modelName = activeTask?.model_name ?? config?.default_model ?? "";
  const platform: Platform =
    activeTask?.platform ?? config?.default_platform ?? "AgentCore";
  const agentType: AgentType =
    activeTask?.agent_type ?? config?.default_agent_type ?? "langgraph";
  const modeLabel = historyModeToMode(
    activeTask?.history_mode ?? config?.default_history_mode,
  );
  const brandTitle = formatBrandTitle(config?.projectName ?? "agent", userId);
  const pinnedTasks = tasks.filter((task) => task.pinned);
  const regularTasks = tasks.filter((task) => !task.pinned);
  const modelOptions = config?.models ?? [];
  const modeOptions: string[] =
    config?.modes && config.modes.length > 0 ? config.modes : [...MODE_OPTIONS];
  const platformOptions: string[] =
    config?.platforms && config.platforms.length > 0
      ? config.platforms
      : DEFAULT_PLATFORMS;
  const agentTypeOptions: string[] =
    config?.agent_types && config.agent_types.length > 0
      ? config.agent_types
      : DEFAULT_AGENT_TYPES;

  function collapseSettings() {
    setSettingsExpanded(false);
    onCloseDrawer();
  }

  useEffect(() => {
    if (!settingsExpanded) return;

    function onPointerDown(e: MouseEvent) {
      const target = e.target;
      if (!(target instanceof Element)) return;
      if (settingsSectionRef.current?.contains(target)) return;
      if (target.closest(".config-popover")) return;
      if (target.closest(".modal-overlay")) return;
      collapseSettings();
    }

    document.addEventListener("mousedown", onPointerDown);
    return () => document.removeEventListener("mousedown", onPointerDown);
  }, [settingsExpanded, onCloseDrawer]);

  function renderTask(task: Task, hidePinBadge = false) {
    return (
      <TaskListItem
        key={task.id}
        task={task}
        active={activeTask?.id === task.id}
        hidePinBadge={hidePinBadge}
        onSelect={() => {
          collapseSettings();
          onSelectTask(task.id);
        }}
        onDelete={() => onDeleteTask(task.id)}
        onRename={(title) => onPatchTask(task.id, { title })}
        onTogglePin={() => onPatchTask(task.id, { pinned: !task.pinned })}
      />
    );
  }

  function toggleDrawer(kind: Exclude<DrawerKind, null>) {
    setSettingsExpanded(false);
    onOpenDrawer(drawer === kind ? null : kind);
  }

  function handleDrawerClose() {
    onCloseDrawer();
    setSettingsExpanded(false);
  }

  return (
    <>
      <aside className={`sidebar${open ? " sidebar-panel-open" : ""}`}>
        <div className="sidebar-header">
          <div className="brand-row">
            <span className="brand" title={brandTitle} aria-label={brandTitle}>
              {brandTitle}
            </span>
            <div className="sidebar-header-actions">
              <button
                type="button"
                className="sidebar-close-btn"
                aria-label="메뉴 닫기"
                onClick={onClose}
              >
                <CloseIcon className="sidebar-icon" />
              </button>
              <button
                type="button"
                className="brand-logout-btn"
                aria-label="나가기"
                title="나가기"
                onClick={onLogout}
              >
                <LogoutIcon className="sidebar-icon" />
              </button>
            </div>
          </div>
        </div>

        <button
          type="button"
          className="sidebar-menu-btn"
          onClick={() => {
            collapseSettings();
            onNewTask();
          }}
        >
          <NewTaskIcon className="sidebar-icon" />
          <span>New task</span>
        </button>

        <div className="task-list">
          {pinnedTasks.length > 0 && (
            <div className="task-list-section">
              <div className="section-label">Pinned</div>
              {pinnedTasks.map((task) => renderTask(task, true))}
            </div>
          )}
          {regularTasks.length > 0 && (
            <div className="task-list-section">
              {pinnedTasks.length > 0 && <div className="section-label">Tasks</div>}
              {regularTasks.map((task) => renderTask(task))}
            </div>
          )}
        </div>

        <button
          ref={modeBtnRef}
          type="button"
          className={`sidebar-menu-btn${drawer === "mode" ? " is-active" : ""}`}
          aria-expanded={drawer === "mode"}
          aria-haspopup="dialog"
          title={`Mode: ${modeLabel}`}
          disabled={!activeTask}
          onClick={() => toggleDrawer("mode")}
        >
          <ModeIcon className="sidebar-icon" />
          <span>{modeLabel}</span>
        </button>
        <button
          ref={mcpBtnRef}
          type="button"
          className={`sidebar-menu-btn${drawer === "mcp" ? " is-active" : ""}`}
          aria-expanded={drawer === "mcp"}
          aria-haspopup="dialog"
          disabled={!activeTask}
          onClick={() => toggleDrawer("mcp")}
        >
          <McpIcon className="sidebar-icon" />
          <span>MCP ({mcpServers.length})</span>
        </button>
        <button
          ref={modelBtnRef}
          type="button"
          className={`sidebar-menu-btn${drawer === "model" ? " is-active" : ""}`}
          aria-expanded={drawer === "model"}
          aria-haspopup="dialog"
          title={modelName || "Model"}
          disabled={!activeTask}
          onClick={() => toggleDrawer("model")}
        >
          <ModelIcon className="sidebar-icon" />
          <span>{modelName || "Model"}</span>
        </button>
        <button
          ref={platformBtnRef}
          type="button"
          className={`sidebar-menu-btn${drawer === "platform" ? " is-active" : ""}`}
          aria-expanded={drawer === "platform"}
          aria-haspopup="dialog"
          title={`Platform: ${platform}`}
          disabled={!activeTask}
          onClick={() => toggleDrawer("platform")}
        >
          <PlatformIcon className="sidebar-icon" />
          <span>{platform}</span>
        </button>
        <button
          ref={agentTypeBtnRef}
          type="button"
          className={`sidebar-menu-btn${drawer === "agent_type" ? " is-active" : ""}`}
          aria-expanded={drawer === "agent_type"}
          aria-haspopup="dialog"
          title={`Agent type: ${agentType}`}
          disabled={!activeTask}
          onClick={() => toggleDrawer("agent_type")}
        >
          <AgentTypeIcon className="sidebar-icon" />
          <span>{agentType}</span>
        </button>

        <div
          ref={settingsSectionRef}
          className={`sidebar-section${settingsExpanded ? " is-expanded" : ""}`}
        >
          <button
            type="button"
            className="section-toggle"
            aria-expanded={settingsExpanded}
            onClick={() => {
              if (settingsExpanded) {
                collapseSettings();
                return;
              }
              onCloseDrawer();
              setSettingsExpanded(true);
            }}
          >
            <SettingsIcon className="sidebar-icon" />
            <span>Settings</span>
            <ChevronIcon className="section-chevron" />
          </button>
          {settingsExpanded && (
            <div className="sidebar-section-body">
              <button
                ref={appearanceBtnRef}
                type="button"
                className={`sidebar-menu-btn${drawer === "appearance" ? " is-active" : ""}`}
                aria-expanded={drawer === "appearance"}
                aria-haspopup="dialog"
                onClick={() => onOpenDrawer(drawer === "appearance" ? null : "appearance")}
              >
                <AppearanceIcon className="sidebar-icon" />
                <span>Appearance ({themeToLabel(theme)})</span>
              </button>
            </div>
          )}
        </div>

        {onSidebarResizeStart && (
          <div
            className={`sidebar-resizer${sidebarResizing ? " is-active" : ""}`}
            role="separator"
            aria-orientation="vertical"
            aria-label="Resize task panel"
            title="Drag to resize · double-click to reset"
            onPointerDown={onSidebarResizeStart}
            onDoubleClick={onSidebarResizeReset}
          />
        )}
      </aside>

      {drawer === "mode" && config && activeTask && (
        <ConfigDrawer
          title="Mode"
          options={modeOptions}
          selected={[modeLabel]}
          mode="single"
          anchorEl={modeBtnRef.current}
          onChange={(next) =>
            next[0] &&
            onPatchTask(activeTask.id, { history_mode: modeToHistoryMode(next[0]) })
          }
          onClose={onCloseDrawer}
        />
      )}
      {drawer === "mcp" && config && activeTask && (
        <ConfigDrawer
          title="MCP"
          options={config.mcp_servers}
          selected={mcpServers}
          anchorEl={mcpBtnRef.current}
          onChange={(next) => onPatchTask(activeTask.id, { mcp_servers: next })}
          onClose={handleDrawerClose}
        />
      )}
      {drawer === "model" && config && activeTask && (
        <ConfigDrawer
          title="Model"
          options={modelOptions}
          selected={modelName ? [modelName] : []}
          mode="single"
          anchorEl={modelBtnRef.current}
          onChange={(next) =>
            next[0] && onPatchTask(activeTask.id, { model_name: next[0] })
          }
          onClose={onCloseDrawer}
        />
      )}
      {drawer === "platform" && config && activeTask && (
        <ConfigDrawer
          title="Platform"
          options={platformOptions}
          selected={[platform]}
          mode="single"
          anchorEl={platformBtnRef.current}
          onChange={(next) =>
            next[0] && onPatchTask(activeTask.id, { platform: next[0] as Platform })
          }
          onClose={onCloseDrawer}
        />
      )}
      {drawer === "agent_type" && config && activeTask && (
        <ConfigDrawer
          title="Agent type"
          options={agentTypeOptions}
          selected={[agentType]}
          mode="single"
          anchorEl={agentTypeBtnRef.current}
          onChange={(next) =>
            next[0] &&
            onPatchTask(activeTask.id, { agent_type: next[0] as AgentType })
          }
          onClose={onCloseDrawer}
        />
      )}
      {drawer === "appearance" && (
        <ConfigDrawer
          title="Appearance"
          options={[...THEME_OPTIONS]}
          selected={[themeToLabel(theme)]}
          mode="single"
          anchorEl={appearanceBtnRef.current}
          onChange={(next) => {
            if (next[0]) setTheme(labelToTheme(next[0]));
          }}
          onClose={handleDrawerClose}
        />
      )}
    </>
  );
}
