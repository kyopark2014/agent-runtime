import { useEffect, useRef, useState } from "react";
import type { ToolEvent } from "../types";
import {
  detailForEvent,
  progressForTool,
  toDoneLabel,
} from "../utils/agentActivity";
import {
  formatToolInput,
  formatToolPayload,
  skillNameFromEvent,
} from "./ToolCallCard";

interface Props {
  events: ToolEvent[];
  /** True while the run is still streaming; unfinished calls show a spinner. */
  live?: boolean;
}

interface TimelineStep {
  key: string;
  call?: ToolEvent;
  result?: ToolEvent;
  info?: ToolEvent;
}

/** Merge tool / tool_result pairs (by toolUseId, else by name) into one row each. */
export function buildTimelineSteps(events: ToolEvent[]): TimelineStep[] {
  const steps: TimelineStep[] = [];
  const byId = new Map<string, TimelineStep>();

  events.forEach((event, index) => {
    if (event.type === "text") return;
    if (event.type === "info") {
      steps.push({ key: `info-${index}`, info: event });
      return;
    }
    if (event.type === "tool") {
      const step: TimelineStep = {
        key: event.toolUseId || `tool-${index}`,
        call: event,
      };
      if (event.toolUseId) byId.set(event.toolUseId, step);
      steps.push(step);
      return;
    }
    // tool_result
    let target = event.toolUseId ? byId.get(event.toolUseId) : undefined;
    if (!target && !event.toolUseId) {
      target = [...steps]
        .reverse()
        .find((s) => s.call && !s.result && s.call.tool === event.tool);
    }
    if (target) {
      target.result = event;
    } else {
      steps.push({ key: event.toolUseId || `result-${index}`, result: event });
    }
  });
  return steps;
}

function stepLabel(step: TimelineStep): string {
  if (step.info) return detailForEvent(step.info) ?? "정보";
  const base = step.call ?? step.result!;
  const label = progressForTool(base);
  return step.result ? toDoneLabel(label) : label;
}

function StepIcon({ kind }: { kind: "skill" | "tool" }) {
  return kind === "skill" ? (
    <svg width="14" height="14" viewBox="0 0 16 16" aria-hidden="true">
      <path
        d="M9 1.5 3.5 9H8l-1 5.5L12.5 7H8z"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.2"
        strokeLinejoin="round"
      />
    </svg>
  ) : (
    <svg width="14" height="14" viewBox="0 0 16 16" aria-hidden="true">
      <path
        d="M10.5 2a3.5 3.5 0 0 0-3.3 4.6L2.5 11.3a1.4 1.4 0 0 0 2 2l4.7-4.7A3.5 3.5 0 0 0 13.8 5l-2 2-1.8-.5-.5-1.8 2-2A3.5 3.5 0 0 0 10.5 2z"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.2"
        strokeLinejoin="round"
      />
    </svg>
  );
}

function TimelineRow({ step, live }: { step: TimelineStep; live: boolean }) {
  const [open, setOpen] = useState(false);
  const base = step.call ?? step.result ?? step.info!;
  const skill = skillNameFromEvent(base);
  const done = Boolean(step.result) || Boolean(step.info);
  const state = done ? "done" : live ? "pending" : "idle";
  const expandable = Boolean(step.call || step.result || step.info?.data);
  const detail = step.info ? undefined : detailForEvent(base);

  return (
    <li className={`tool-timeline-row is-${state}`}>
      <span className="tool-timeline-dot" aria-hidden="true" />
      <button
        type="button"
        className="tool-timeline-line"
        aria-expanded={expandable ? open : undefined}
        disabled={!expandable}
        onClick={() => expandable && setOpen((v) => !v)}
      >
        <span className="tool-timeline-icon">
          <StepIcon kind={skill ? "skill" : "tool"} />
        </span>
        <span className="tool-timeline-label">{stepLabel(step)}</span>
        {detail ? <span className="tool-timeline-detail">{detail}</span> : null}
        {state === "pending" ? (
          <span className="tool-timeline-spinner" aria-hidden="true" />
        ) : null}
        {expandable ? (
          <span
            className={`tool-timeline-chevron${open ? " is-open" : ""}`}
            aria-hidden="true"
          >
            <svg width="12" height="12" viewBox="0 0 12 12">
              <path
                d="M4.5 3 7.5 6 4.5 9"
                fill="none"
                stroke="currentColor"
                strokeWidth="1.4"
                strokeLinecap="round"
                strokeLinejoin="round"
              />
            </svg>
          </span>
        ) : null}
      </button>
      {open ? (
        <div className="tool-timeline-body">
          {step.call ? (
            <>
              <div className="tool-timeline-body-title">
                {step.call.tool}
                {step.call.mcpServer ? ` (${step.call.mcpServer})` : ""} — 입력
              </div>
              <pre>{formatToolInput(step.call.input)}</pre>
            </>
          ) : null}
          {step.result ? (
            <>
              <div className="tool-timeline-body-title">결과</div>
              <pre>{formatToolPayload(step.result.data)}</pre>
            </>
          ) : null}
          {step.info ? <pre>{formatToolPayload(step.info.data)}</pre> : null}
        </div>
      ) : null}
    </li>
  );
}

function summaryText(steps: TimelineStep[]): string {
  const tools = steps.filter((s) => s.call || s.result).length;
  const skills = steps.filter((s) => {
    const base = s.call ?? s.result;
    return base ? Boolean(skillNameFromEvent(base)) : false;
  }).length;
  const parts = [`${tools}개의 도구`];
  if (skills > 0) parts.push(`${skills}개의 스킬`);
  return `${parts.join(" · ")} 사용됨`;
}

export function ToolTimeline({ events, live = false }: Props) {
  // Expanded while the run is streaming; folds into a one-line summary once done.
  const [open, setOpen] = useState(live);
  const wasLive = useRef(live);
  useEffect(() => {
    if (wasLive.current && !live) setOpen(false);
    wasLive.current = live;
  }, [live]);

  const steps = buildTimelineSteps(events);
  if (steps.length === 0) return null;
  return (
    <div className="tool-timeline-wrap">
      <div className={`tool-timeline${live ? " is-live" : " is-summary"}`}>
        <button
          type="button"
          className="tool-timeline-header"
          aria-expanded={open}
          onClick={() => setOpen((v) => !v)}
        >
          {live ? (
            <>
              <span
                className={`tool-timeline-chevron${open ? " is-open" : ""}`}
                aria-hidden="true"
              >
                <Chevron />
              </span>
              <span>도구 실행 {steps.length}단계</span>
            </>
          ) : (
            <>
              <span className="tool-timeline-summary-text">
                {summaryText(steps)}
              </span>
              <span
                className={`tool-timeline-chevron${open ? " is-open" : ""}`}
                aria-hidden="true"
              >
                <Chevron />
              </span>
            </>
          )}
        </button>
        {open ? (
          <ol className="tool-timeline-list">
            {steps.map((step) => (
              <TimelineRow key={step.key} step={step} live={live} />
            ))}
          </ol>
        ) : null}
      </div>
    </div>
  );
}

function Chevron() {
  return (
    <svg width="12" height="12" viewBox="0 0 12 12">
      <path
        d="M4.5 3 7.5 6 4.5 9"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.4"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}
