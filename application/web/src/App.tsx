import { useCallback, useEffect, useRef, useState, type PointerEvent as ReactPointerEvent } from "react";
import { uiError, uiLog } from "./debug";
import { formatBrandTitle } from "./formatBrandTitle";
import { useChatStream } from "./hooks/useChatStream";
import { appDataService } from "./services/appDataService";
import {
  applyTaskTitleFromPrompt,
  buildFallbackTaskDefaults,
  buildNewTaskDefaults,
  mostRecentlyUpdatedTask,
  sortTasks,
} from "./services/taskService";
import {
  buildDisplayPrompt,
  buildOptimisticUserMessage,
  buildPendingAssistantMessage,
  shouldAppendAssistantMessage,
  stabilizeMessageKeys,
} from "./services/messageService";
import { api } from "./api";
import type { AppConfig, Message, Task } from "./types";
import { Sidebar, type DrawerKind } from "./components/Sidebar";
import { ChatThread } from "./components/ChatThread";
import { ChatInput } from "./components/ChatInput";
import { UserIdModal } from "./components/UserIdModal";
import {
  SIDEBAR_W_DEFAULT,
  clampSidebarWidth,
  getSidebarWidth,
  setSidebarWidth as persistSidebarWidth,
} from "./sidebarSettings";

type QueuedMessage = {
  id: string;
  text: string;
  files: string[];
};

const MOBILE_BREAKPOINT_PX = 768;
const BOOT_ERROR_MESSAGE =
  "Failed to load application configuration. Please try again.";
const LOGIN_ERROR_MESSAGE =
  "Login failed. Please check your User ID.";
const TASK_ERROR_MESSAGE = "Task operation failed. Please try again.";
const CHAT_ERROR_MESSAGE = "Failed to send message. Please try again.";
const LOAD_MESSAGES_ERROR_MESSAGE =
  "Failed to load messages. Please try again.";

export default function App() {
  const [userId, setUserId] = useState<string | null>(null);
  const [authReady, setAuthReady] = useState(false);
  const [loginLoading, setLoginLoading] = useState(false);
  const [bootError, setBootError] = useState<string | null>(null);
  const [config, setConfig] = useState<AppConfig | null>(null);
  const [tasks, setTasks] = useState<Task[]>([]);
  const [activeTaskId, setActiveTaskId] = useState<string | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [drawer, setDrawer] = useState<DrawerKind>(null);
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [sidebarWidth, setSidebarWidth] = useState(() => getSidebarWidth());
  const [sidebarResizing, setSidebarResizing] = useState(false);
  const sidebarWidthRef = useRef(sidebarWidth);
  sidebarWidthRef.current = sidebarWidth;
  const [queuedByTaskId, setQueuedByTaskId] = useState<
    Record<string, QueuedMessage[]>
  >({});
  const [queuePausedByTaskId, setQueuePausedByTaskId] = useState<
    Record<string, boolean>
  >({});
  const { getStreamForTask, sendMessage, stopMessage } = useChatStream();
  const emptyTaskBootstrapRef = useRef<Promise<Task> | null>(null);
  const tasksBootstrappedForUserRef = useRef<string | null>(null);
  const activeTaskIdRef = useRef<string | null>(null);
  const queuedByTaskIdRef = useRef(queuedByTaskId);
  const pendingSteerRef = useRef<{
    taskId: string;
    text: string;
    files: string[];
  } | null>(null);

  const activeTask = tasks.find((t) => t.id === activeTaskId) ?? null;
  const activeStream = getStreamForTask(activeTaskId);
  const activeQueuedMessages = activeTaskId
    ? (queuedByTaskId[activeTaskId] ?? [])
    : [];
  const activeQueuePaused = Boolean(
    activeTaskId && queuePausedByTaskId[activeTaskId],
  );

  useEffect(() => {
    activeTaskIdRef.current = activeTaskId;
  }, [activeTaskId]);

  useEffect(() => {
    queuedByTaskIdRef.current = queuedByTaskId;
  }, [queuedByTaskId]);

  const loadMessages = useCallback(async (taskId: string) => {
    uiLog("messages:load start", { taskId });
    const rows = await appDataService.getMessages(taskId);
    uiLog("messages:load complete", {
      taskId,
      count: rows.length,
      roles: rows.map((m) => m.role),
    });
    setMessages((prev) => stabilizeMessageKeys(prev, rows));
  }, []);

  const refreshTasks = useCallback(async () => {
    const rows = await appDataService.listTasksSorted(sortTasks);
    setTasks(rows);
    return rows;
  }, []);

  const refreshConfig = useCallback(async () => {
    const latest = await api.getConfig();
    setConfig(latest);
    return latest;
  }, []);

  useEffect(() => {
    (async () => {
      try {
        const boot = await appDataService.loadBootState();
        setConfig(boot.config);
        if (boot.userId) {
          setUserId(boot.userId);
        }
      } catch (err) {
        uiError("boot failed", err);
        setBootError(BOOT_ERROR_MESSAGE);
      } finally {
        setAuthReady(true);
      }
    })();
  }, []);

  useEffect(() => {
    if (!config?.projectName || !userId) return;
    document.title = formatBrandTitle(config.projectName, userId);
  }, [config?.projectName, userId]);

  useEffect(() => {
    if (!userId || !config) return;
    if (tasksBootstrappedForUserRef.current === userId) return;

    let cancelled = false;

    (async () => {
      const rows = await refreshTasks();
      if (cancelled) return;

      if (rows.length === 0) {
        if (!emptyTaskBootstrapRef.current) {
          emptyTaskBootstrapRef.current = appDataService.ensureInitialTask(
            config,
            sortTasks,
          );
        }
        const task = await emptyTaskBootstrapRef.current;
        if (cancelled) return;
        setTasks([task]);
        setActiveTaskId(task.id);
        setMessages([]);
      } else {
        const latest = mostRecentlyUpdatedTask(rows)!;
        setActiveTaskId(latest.id);
        await loadMessages(latest.id);
      }
      if (!cancelled) {
        tasksBootstrappedForUserRef.current = userId;
      }
    })();

    return () => {
      cancelled = true;
    };
  }, [userId, config, refreshTasks, loadMessages]);

  useEffect(() => {
    if (activeTaskId) {
      loadMessages(activeTaskId).catch((err) => {
        uiError("task:select failed", err);
        setBootError(LOAD_MESSAGES_ERROR_MESSAGE);
      });
    }
  }, [activeTaskId, loadMessages]);

  useEffect(() => {
    if (!sidebarOpen) return;
    function onKeyDown(e: KeyboardEvent) {
      if (e.key === "Escape") setSidebarOpen(false);
    }
    document.body.style.overflow = "hidden";
    window.addEventListener("keydown", onKeyDown);
    return () => {
      document.body.style.overflow = "";
      window.removeEventListener("keydown", onKeyDown);
    };
  }, [sidebarOpen]);

  useEffect(() => {
    function onResize() {
      if (window.innerWidth > MOBILE_BREAKPOINT_PX) setSidebarOpen(false);
    }
    window.addEventListener("resize", onResize);
    return () => window.removeEventListener("resize", onResize);
  }, []);

  const onSidebarResizeStart = useCallback((e: ReactPointerEvent<HTMLDivElement>) => {
    if (e.button !== 0) return;
    e.preventDefault();
    e.stopPropagation();
    const startX = e.clientX;
    const startW = sidebarWidthRef.current;
    setSidebarResizing(true);
    document.body.classList.add("is-resizing-sidebar");

    const onMove = (ev: PointerEvent) => {
      const next = clampSidebarWidth(startW + (ev.clientX - startX));
      sidebarWidthRef.current = next;
      setSidebarWidth(next);
    };
    const onUp = () => {
      window.removeEventListener("pointermove", onMove);
      window.removeEventListener("pointerup", onUp);
      window.removeEventListener("pointercancel", onUp);
      document.body.classList.remove("is-resizing-sidebar");
      setSidebarResizing(false);
      persistSidebarWidth(sidebarWidthRef.current);
    };
    window.addEventListener("pointermove", onMove);
    window.addEventListener("pointerup", onUp);
    window.addEventListener("pointercancel", onUp);
  }, []);

  const onSidebarResizeReset = useCallback(() => {
    setSidebarWidth(SIDEBAR_W_DEFAULT);
    persistSidebarWidth(SIDEBAR_W_DEFAULT);
  }, []);

  async function handleLogin(loginUserId: string) {
    setBootError(null);
    setLoginLoading(true);
    try {
      const session = await appDataService.login(loginUserId);
      await refreshConfig();
      setUserId((session?.user_id ?? loginUserId).trim());
    } catch (err) {
      uiError("login failed", err);
      setBootError(LOGIN_ERROR_MESSAGE);
    } finally {
      setLoginLoading(false);
    }
  }

  async function handleLogout() {
    setBootError(null);
    try {
      await appDataService.logout();
    } catch (err) {
      uiError("logout failed", err);
    }
    tasksBootstrappedForUserRef.current = null;
    emptyTaskBootstrapRef.current = null;
    setUserId(null);
    setTasks([]);
    setActiveTaskId(null);
    setMessages([]);
    setDrawer(null);
    setQueuedByTaskId({});
    setQueuePausedByTaskId({});
    if (config?.projectName) {
      document.title = formatBrandTitle(config.projectName);
    }
  }

  async function handleNewTask() {
    if (!config) return;
    try {
      const defaults = buildNewTaskDefaults(config, activeTask);
      const task = await appDataService.createTask(defaults);
      setTasks((prev) => [task, ...prev]);
      setActiveTaskId(task.id);
      setMessages([]);
    } catch (err) {
      uiError("task:create failed", err);
      setBootError(TASK_ERROR_MESSAGE);
    }
  }

  async function handleSelectTask(id: string) {
    setActiveTaskId(id);
    setSidebarOpen(false);
    try {
      await loadMessages(id);
    } catch (err) {
      uiError("task:select failed", err);
      setBootError(LOAD_MESSAGES_ERROR_MESSAGE);
    }
  }

  async function handlePatchTask(taskId: string, patch: Partial<Task>) {
    try {
      const updated = await appDataService.patchTask(taskId, patch);
      setTasks((prev) =>
        sortTasks(prev.map((t) => (t.id === updated.id ? updated : t))),
      );
      // Keep config defaults in sync with the latest choices.
      if (
        patch.mcp_servers !== undefined ||
        patch.model_name !== undefined ||
        patch.platform !== undefined ||
        patch.agent_type !== undefined ||
        patch.history_mode !== undefined
      ) {
        setConfig((prev) =>
          prev
            ? {
                ...prev,
                ...(patch.mcp_servers !== undefined
                  ? { default_mcp_servers: updated.mcp_servers }
                  : {}),
                ...(patch.model_name !== undefined
                  ? { default_model: updated.model_name }
                  : {}),
                ...(patch.platform !== undefined && updated.platform
                  ? { default_platform: updated.platform }
                  : {}),
                ...(patch.agent_type !== undefined && updated.agent_type
                  ? { default_agent_type: updated.agent_type }
                  : {}),
                ...(patch.history_mode !== undefined && updated.history_mode
                  ? { default_history_mode: updated.history_mode }
                  : {}),
              }
            : prev,
        );
      }
    } catch (err) {
      uiError("task:patch failed", err);
      const message =
        err instanceof Error && err.message
          ? err.message
          : TASK_ERROR_MESSAGE;
      setBootError(message);
    }
  }

  function handleRemoveQueued(queueId: string) {
    if (!activeTaskId) return;
    const taskId = activeTaskId;
    const nextList = (queuedByTaskIdRef.current[taskId] ?? []).filter(
      (item) => item.id !== queueId,
    );
    const next = { ...queuedByTaskIdRef.current, [taskId]: nextList };
    queuedByTaskIdRef.current = next;
    setQueuedByTaskId(next);
    if (nextList.length === 0) {
      clearQueuePaused(taskId);
    }
  }

  function clearQueuePaused(taskId: string) {
    setQueuePausedByTaskId((prev) => {
      if (!prev[taskId]) return prev;
      const next = { ...prev };
      delete next[taskId];
      return next;
    });
  }

  function handleStop() {
    if (!activeTaskId) return;
    stopMessage(activeTaskId);
  }

  async function handleResumeQueue() {
    if (!activeTaskId) return;
    const taskId = activeTaskId;
    if (getStreamForTask(taskId).streaming) return;
    clearQueuePaused(taskId);
    await drainQueue(taskId);
  }

  async function handleSteerQueued(queueId: string) {
    if (!activeTaskId) return;
    const taskId = activeTaskId;
    const queue = queuedByTaskIdRef.current[taskId] ?? [];
    const item = queue.find((entry) => entry.id === queueId);
    if (!item) return;

    const rest = queue.filter((entry) => entry.id !== queueId);
    const updated = { ...queuedByTaskIdRef.current, [taskId]: rest };
    queuedByTaskIdRef.current = updated;
    setQueuedByTaskId(updated);
    clearQueuePaused(taskId);
    uiLog("chat:queue steer", { taskId, queueId });

    if (getStreamForTask(taskId).streaming) {
      pendingSteerRef.current = {
        taskId,
        text: item.text,
        files: item.files,
      };
      stopMessage(taskId);
      return;
    }

    await dispatchSend(taskId, item.text, item.files);
  }

  async function handleDeleteTask(taskId: string) {
    try {
      await appDataService.deleteTask(taskId);
      setQueuedByTaskId((prev) => {
        if (!(taskId in prev)) return prev;
        const next = { ...prev };
        delete next[taskId];
        queuedByTaskIdRef.current = next;
        return next;
      });
      setQueuePausedByTaskId((prev) => {
        if (!prev[taskId]) return prev;
        const next = { ...prev };
        delete next[taskId];
        return next;
      });
      const rows = await refreshTasks();
      if (activeTaskId !== taskId) return;
      if (rows.length > 0) {
        const latest = mostRecentlyUpdatedTask(rows)!;
        setActiveTaskId(latest.id);
        await loadMessages(latest.id);
        return;
      }
      if (!config) return;
      const task = await appDataService.createTask(
        buildFallbackTaskDefaults(config),
      );
      setTasks([task]);
      setActiveTaskId(task.id);
      setMessages([]);
    } catch (err) {
      uiError("task:delete failed", err);
      setBootError(TASK_ERROR_MESSAGE);
    }
  }

  async function dispatchSend(
    taskId: string,
    prompt: string,
    files: string[] = [],
  ) {
    const displayPrompt = buildDisplayPrompt(prompt, files);
    uiLog("chat:handleSend", { taskId, prompt: displayPrompt, files });
    if (activeTaskIdRef.current === taskId) {
      setMessages((prev) => [
        ...prev,
        buildOptimisticUserMessage(taskId, displayPrompt, files),
      ]);
    }
    setTasks((prev) => applyTaskTitleFromPrompt(prev, taskId, displayPrompt));

    try {
      await sendMessage(
        taskId,
        displayPrompt,
        async (final) => {
          if (activeTaskIdRef.current === taskId) {
            if (shouldAppendAssistantMessage(final)) {
              setMessages((prev) => [
                ...prev,
                buildPendingAssistantMessage(
                  taskId,
                  final!.content,
                  final!.images,
                  final!.tool_events,
                ),
              ]);
            }
            if (!final?.stopped) {
              await loadMessages(taskId);
            }
          }
          await refreshTasks();
          if (final?.stopped) {
            const pending = pendingSteerRef.current;
            if (pending && pending.taskId === taskId) {
              pendingSteerRef.current = null;
              clearQueuePaused(taskId);
              await dispatchSend(pending.taskId, pending.text, pending.files);
              return;
            }
            if ((queuedByTaskIdRef.current[taskId] ?? []).length > 0) {
              setQueuePausedByTaskId((prev) => ({ ...prev, [taskId]: true }));
            }
            return;
          }
          clearQueuePaused(taskId);
          await drainQueue(taskId);
        },
        files,
      );
    } catch (err) {
      uiError("chat:send failed", err);
      setBootError(CHAT_ERROR_MESSAGE);
    }
  }

  async function drainQueue(taskId: string) {
    const queue = queuedByTaskIdRef.current[taskId] ?? [];
    if (queue.length === 0) return;

    const [next, ...rest] = queue;
    const updated = { ...queuedByTaskIdRef.current, [taskId]: rest };
    queuedByTaskIdRef.current = updated;
    setQueuedByTaskId(updated);

    uiLog("chat:queue drain", { taskId, remaining: rest.length });
    await dispatchSend(taskId, next.text, next.files);
  }

  async function handleSend(prompt: string, files: string[] = []) {
    if (!activeTaskId) {
      uiError("chat:send skipped — no active task");
      return;
    }

    const taskId = activeTaskId;
    if (getStreamForTask(taskId).streaming) {
      const item: QueuedMessage = {
        id: crypto.randomUUID(),
        text: prompt,
        files,
      };
      uiLog("chat:queue enqueue", { taskId, queueId: item.id });
      setQueuedByTaskId((prev) => {
        const next = {
          ...prev,
          [taskId]: [...(prev[taskId] ?? []), item],
        };
        queuedByTaskIdRef.current = next;
        return next;
      });
      return;
    }

    await dispatchSend(taskId, prompt, files);
  }

  async function handleNewTaskAndCloseSidebar() {
    await handleNewTask();
    setSidebarOpen(false);
  }

  if (!authReady) {
    return <div className="boot-loading">불러오는 중…</div>;
  }

  if (!userId) {
    return (
      <UserIdModal
        onSubmit={handleLogin}
        error={bootError}
        projectName={config?.projectName}
        loading={loginLoading}
      />
    );
  }

  return (
    <div
      className={`app-shell${sidebarOpen ? " sidebar-open" : ""}${sidebarResizing ? " is-resizing-sidebar" : ""}`}
      style={{ ["--sidebar-width" as string]: `${sidebarWidth}px` }}
    >
      {sidebarOpen && (
        <button
          type="button"
          className="sidebar-backdrop"
          aria-label="메뉴 닫기"
          onClick={() => setSidebarOpen(false)}
        />
      )}
      <Sidebar
        userId={userId}
        tasks={tasks}
        activeTask={activeTask}
        config={config}
        drawer={drawer}
        open={sidebarOpen}
        onClose={() => setSidebarOpen(false)}
        onNewTask={handleNewTaskAndCloseSidebar}
        onSelectTask={handleSelectTask}
        onOpenDrawer={setDrawer}
        onCloseDrawer={() => setDrawer(null)}
        onPatchTask={handlePatchTask}
        onDeleteTask={handleDeleteTask}
        onLogout={handleLogout}
        sidebarResizing={sidebarResizing}
        onSidebarResizeStart={onSidebarResizeStart}
        onSidebarResizeReset={onSidebarResizeReset}
      />
      <div className="main-panel">
        <ChatThread
          messages={messages}
          streaming={activeStream.streaming}
          streamText={activeStream.streamText}
          streamEvents={activeStream.streamEvents}
          taskTitle={activeTask?.title ?? "New task"}
          onMenuClick={() => setSidebarOpen(true)}
          footer={
            <ChatInput
              disabled={!activeTask}
              waiting={activeStream.streaming}
              streamEvents={activeStream.streamEvents}
              streamText={activeStream.streamText}
              queuedMessages={activeQueuedMessages}
              queuePaused={activeQueuePaused}
              onRemoveQueued={handleRemoveQueued}
              onSteerQueued={handleSteerQueued}
              onResumeQueue={handleResumeQueue}
              onStop={handleStop}
              onSend={handleSend}
            />
          }
        />
      </div>
    </div>
  );
}
