import { useEffect, useRef, useState, type MouseEvent, type ReactNode } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import type { Message, ToolEvent } from "../types";
import { ToolTimeline } from "./ToolTimeline";

interface Props {
  role: "user" | "assistant";
  content: string;
  images?: string[];
  toolEvents?: ToolEvent[];
  /** True while this message is still streaming (pending tool calls show a spinner). */
  live?: boolean;
}

interface ContextMenuState {
  x: number;
  y: number;
  markdown: string;
  selectedText: string;
}

function normalizeText(value: string): string {
  return value.trim().replace(/\s+/g, " ");
}

function isStreamingPrefixOfFinal(partial: string, finalText: string): boolean {
  if (!partial || !finalText) return false;
  if (finalText.startsWith(partial) || partial.startsWith(finalText)) return true;
  const headLen = Math.min(partial.length, finalText.length, 80);
  return partial.slice(0, headLen) === finalText.slice(0, headLen);
}

function filterSupersededTextEvents(events: ToolEvent[], content: string): ToolEvent[] {
  const normalizedContent = normalizeText(content);
  const textIndexes = events
    .map((event, index) => (event.type === "text" ? index : -1))
    .filter((index) => index >= 0);
  const hidden = new Set<number>();

  for (let i = 0; i < textIndexes.length; i += 1) {
    const index = textIndexes[i];
    const text = normalizeText(events[index].data ?? "");
    for (let j = i + 1; j < textIndexes.length; j += 1) {
      const laterIndex = textIndexes[j];
      const later = normalizeText(events[laterIndex].data ?? "");
      if (isStreamingPrefixOfFinal(text, later) && text.length < later.length) {
        hidden.add(index);
        break;
      }
    }
    if (
      !hidden.has(index) &&
      normalizedContent &&
      isStreamingPrefixOfFinal(text, normalizedContent) &&
      text.length < normalizedContent.length
    ) {
      hidden.add(index);
    }
  }

  return events.filter((_, index) => !hidden.has(index));
}

/** Rewrite CloudFront/S3 artifact .md/.json links to the in-app viewer. */
function resolveArtifactViewerHref(href: string | undefined): string | undefined {
  if (!href) return href;
  try {
    const url = new URL(href, window.location.origin);
    // Keep short-lived S3 presigned GET links as direct downloads.
    if (
      url.searchParams.has("X-Amz-Algorithm") ||
      url.searchParams.has("X-Amz-Signature")
    ) {
      return href;
    }
    let match = url.pathname.match(
      /\/[^/]+\/artifacts\/(.+\.(?:md|markdown|json|csv))$/i
    );
    if (!match) {
      match = url.pathname.match(
        /\/artifacts\/[^/]+\/(.+\.(?:md|markdown|json|csv))$/i
      );
    }
    if (!match) return href;
    const rest = decodeURIComponent(match[1]);
    if (!rest || rest.includes("..")) return href;
    const encoded = rest
      .split("/")
      .filter(Boolean)
      .map((part) => encodeURIComponent(part))
      .join("/");
    return `/api/artifacts/view/${encoded}`;
  } catch {
    return href;
  }
}

function MarkdownText({ content }: { content: string }) {
  return (
    <ReactMarkdown
      // 6F~12F, 2~2.5처럼 범위에 쓰는 단일 ~ 는 그대로 둔다.
      // 취소선은 ~~텍스트~~ 만 적용한다.
      remarkPlugins={[[remarkGfm, { singleTilde: false }]]}
      components={{
        a: ({ href, children, ...props }) => {
          const openHref = resolveArtifactViewerHref(href);
          return (
            <a href={openHref} target="_blank" rel="noopener noreferrer" {...props}>
              {children}
            </a>
          );
        },
      }}
    >
      {content}
    </ReactMarkdown>
  );
}

async function copyTextToClipboard(text: string): Promise<void> {
  if (navigator.clipboard?.writeText) {
    await navigator.clipboard.writeText(text);
    return;
  }

  // Fallback for older browsers / non-secure contexts
  const textarea = document.createElement("textarea");
  textarea.value = text;
  textarea.setAttribute("readonly", "");
  textarea.style.position = "fixed";
  textarea.style.left = "-9999px";
  document.body.appendChild(textarea);
  textarea.select();
  document.execCommand("copy");
  document.body.removeChild(textarea);
}

const COPY_ICON = (
  <svg viewBox="0 0 16 16" aria-hidden="true">
    <path
      fill="currentColor"
      d="M5 2a2 2 0 0 0-2 2v7h1.5V4a.5.5 0 0 1 .5-.5h6V2H5Zm3 3a2 2 0 0 0-2 2v6a2 2 0 0 0 2 2h5a2 2 0 0 0 2-2V7a2 2 0 0 0-2-2H8Zm0 1.5h5a.5.5 0 0 1 .5.5v6a.5.5 0 0 1-.5.5H8a.5.5 0 0 1-.5-.5V7a.5.5 0 0 1 .5-.5Z"
    />
  </svg>
);

function getSelectedTextInElement(element: HTMLElement): string {
  const selection = window.getSelection();
  if (!selection || selection.isCollapsed || selection.rangeCount === 0) {
    return "";
  }

  const range = selection.getRangeAt(0);
  if (
    !element.contains(range.commonAncestorContainer) &&
    range.commonAncestorContainer !== element
  ) {
    return "";
  }

  return selection.toString();
}

function MarkdownContextMenu({
  menu,
  onClose,
}: {
  menu: ContextMenuState;
  onClose: () => void;
}) {
  const menuRef = useRef<HTMLDivElement>(null);
  const hasSelection = menu.selectedText.length > 0;

  useEffect(() => {
    function onDocMouseDown(e: globalThis.MouseEvent) {
      if (menuRef.current && !menuRef.current.contains(e.target as Node)) {
        onClose();
      }
    }
    function onKeyDown(e: KeyboardEvent) {
      if (e.key === "Escape") onClose();
    }
    function onScroll() {
      onClose();
    }
    document.addEventListener("mousedown", onDocMouseDown);
    document.addEventListener("keydown", onKeyDown);
    window.addEventListener("scroll", onScroll, true);
    return () => {
      document.removeEventListener("mousedown", onDocMouseDown);
      document.removeEventListener("keydown", onKeyDown);
      window.removeEventListener("scroll", onScroll, true);
    };
  }, [onClose]);

  useEffect(() => {
    const el = menuRef.current;
    if (!el) return;
    const rect = el.getBoundingClientRect();
    const pad = 8;
    let left = menu.x;
    let top = menu.y;
    if (left + rect.width > window.innerWidth - pad) {
      left = Math.max(pad, window.innerWidth - rect.width - pad);
    }
    if (top + rect.height > window.innerHeight - pad) {
      top = Math.max(pad, window.innerHeight - rect.height - pad);
    }
    el.style.left = `${left}px`;
    el.style.top = `${top}px`;
  }, [menu.x, menu.y]);

  function handleCopy(text: string) {
    void copyTextToClipboard(text);
    onClose();
  }

  return (
    <div
      ref={menuRef}
      className="message-context-menu"
      role="menu"
      style={{ left: menu.x, top: menu.y }}
    >
      {hasSelection ? (
        <button type="button" role="menuitem" onClick={() => handleCopy(menu.selectedText)}>
          {COPY_ICON}
          Copy
        </button>
      ) : (
        <button type="button" role="menuitem" onClick={() => handleCopy(menu.markdown)}>
          {COPY_ICON}
          Copy markdown contents
        </button>
      )}
    </div>
  );
}

function MarkdownBubble({ content }: { content: string }) {
  const [menu, setMenu] = useState<ContextMenuState | null>(null);
  const bubbleRef = useRef<HTMLDivElement>(null);

  function onContextMenu(e: MouseEvent<HTMLDivElement>) {
    if (!content.trim()) return;
    // Let the browser show its native menus for links / images
    // (Open in New Tab, Save Image As…, etc.)
    const target = e.target as HTMLElement | null;
    if (target?.closest("a[href], img")) return;
    e.preventDefault();
    const selectedText = bubbleRef.current
      ? getSelectedTextInElement(bubbleRef.current)
      : "";
    setMenu({
      x: e.clientX,
      y: e.clientY,
      markdown: content,
      selectedText,
    });
  }

  return (
    <>
      <div ref={bubbleRef} className="message-bubble" onContextMenu={onContextMenu}>
        <MarkdownText content={content} />
      </div>
      {menu && <MarkdownContextMenu menu={menu} onClose={() => setMenu(null)} />}
    </>
  );
}

/** Render events in order; consecutive tool/info events collapse into one ToolTimeline. */
function renderTimelineEvents(
  events: ToolEvent[],
  role: "user" | "assistant",
  live: boolean,
) {
  const out: ReactNode[] = [];
  let group: ToolEvent[] = [];
  const flush = (at: number) => {
    if (group.length === 0) return;
    out.push(<ToolTimeline key={`tools-${at}`} events={group} live={live} />);
    group = [];
  };
  events.forEach((event, index) => {
    if (event.type === "text") {
      flush(index);
      out.push(
        role === "assistant" ? (
          <MarkdownBubble key={`text-${index}`} content={event.data ?? ""} />
        ) : (
          <div key={`text-${index}`} className="message-bubble">
            {event.data}
          </div>
        ),
      );
    } else {
      group.push(event);
    }
  });
  flush(events.length);
  return out;
}

export function MessageBubble({ role, content, images = [], toolEvents = [], live = false }: Props) {
  const visibleEvents = filterSupersededTextEvents(toolEvents, content);
  const hasTimelineText = visibleEvents.some((event) => event.type === "text");
  const normalizedContent = normalizeText(content);
  const contentCoveredByTimeline = visibleEvents.some(
    (event) => event.type === "text" && normalizeText(event.data ?? "") === normalizedContent,
  );
  const showTrailingContent = normalizedContent.length > 0 && !contentCoveredByTimeline;

  if (hasTimelineText) {
    return (
      <div className={`message-row ${role}`}>
        <div className="message-timeline">
          {renderTimelineEvents(visibleEvents, role, live)}
        </div>
        {showTrailingContent &&
          (role === "assistant" ? (
            <MarkdownBubble content={content} />
          ) : (
            <div className="message-bubble">{content}</div>
          ))}
        {images.length > 0 && (
          <div className="message-images">
            {images.map((url) => (
              <img key={url} src={url} alt="" />
            ))}
          </div>
        )}
      </div>
    );
  }

  return (
    <div className={`message-row ${role}`}>
      {toolEvents.length > 0 && (
        <div className="tool-events">
          <ToolTimeline events={toolEvents} live={live} />
        </div>
      )}
      {role === "user" && images.length > 0 && (
        <div className="message-images">
          {images.map((url) => (
            <img key={url} src={url} alt="" />
          ))}
        </div>
      )}
      {content.trim() &&
        (role === "assistant" ? (
          <MarkdownBubble content={content} />
        ) : (
          <div className="message-bubble">{content}</div>
        ))}
      {role !== "user" && images.length > 0 && (
        <div className="message-images">
          {images.map((url) => (
            <img key={url} src={url} alt="" />
          ))}
        </div>
      )}
    </div>
  );
}

export function MessageFromRecord({ message }: { message: Message }) {
  return (
    <MessageBubble
      role={message.role}
      content={message.content}
      images={message.images}
      toolEvents={message.tool_events}
    />
  );
}
