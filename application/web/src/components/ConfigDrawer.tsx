import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";

interface Props {
  title: string;
  options: string[];
  selected: string[];
  anchorEl: HTMLElement | null;
  mode?: "multi" | "single";
  onChange: (next: string[]) => void;
  onClose: () => void;
}

function samePosition(
  prev: {
    left: number;
    top: number;
    width: number;
    maxHeight: number;
    placement: "right" | "left";
  } | null,
  next: {
    left: number;
    top: number;
    width: number;
    maxHeight: number;
    placement: "right" | "left";
  },
): boolean {
  return Boolean(
    prev &&
      prev.left === next.left &&
      prev.top === next.top &&
      prev.width === next.width &&
      prev.maxHeight === next.maxHeight &&
      prev.placement === next.placement,
  );
}

export function ConfigDrawer({
  title,
  options,
  selected,
  anchorEl,
  mode = "multi",
  onChange,
  onClose,
}: Props) {
  const menuRef = useRef<HTMLDivElement>(null);
  const [position, setPosition] = useState<{
    left: number;
    top: number;
    width: number;
    maxHeight: number;
    placement: "right" | "left";
  } | null>(null);

  function toggle(option: string) {
    if (mode === "single") {
      onChange([option]);
      onClose();
      return;
    }
    if (selected.includes(option)) {
      onChange(selected.filter((s) => s !== option));
    } else {
      onChange([...selected, option]);
    }
  }

  function updatePosition() {
    if (!anchorEl) return;
    const rect = anchorEl.getBoundingClientRect();
    const preferredWidth = Math.max(rect.width, 280);
    const preferred = Math.min(720, Math.floor(window.innerHeight - 16));
    const gap = 8;
    const pad = 8;

    const spaceRight = Math.max(0, window.innerWidth - rect.right - gap - pad);
    const spaceLeft = Math.max(0, rect.left - gap - pad);
    const placement: "right" | "left" =
      spaceRight >= Math.min(preferredWidth, 200) || spaceRight >= spaceLeft
        ? "right"
        : "left";
    const sideSpace = placement === "right" ? spaceRight : spaceLeft;
    const width = Math.min(preferredWidth, Math.max(220, sideSpace || preferredWidth));
    const left =
      placement === "right"
        ? Math.min(rect.right + gap, window.innerWidth - width - pad)
        : Math.max(pad, rect.left - gap - width);

    const measuredHeight = menuRef.current?.offsetHeight ?? 0;
    const estimatedHeight = Math.min(
      preferred,
      56 + Math.max(options.length, 1) * 36,
    );
    const layoutHeight = measuredHeight > 0 ? measuredHeight : estimatedHeight;

    let top = rect.top;
    const overflowBottom = top + layoutHeight - (window.innerHeight - pad);
    if (overflowBottom > 0) top -= overflowBottom;
    top = Math.max(pad, top);

    const maxHeight = Math.min(
      preferred,
      Math.max(120, window.innerHeight - top - pad),
    );

    const next = { left, top, width, maxHeight, placement };
    setPosition((prev) => (samePosition(prev, next) ? prev : next));
  }

  useLayoutEffect(() => {
    updatePosition();
  }, [anchorEl, options.length, position]);

  useEffect(() => {
    if (!anchorEl) return;

    updatePosition();
    window.addEventListener("resize", updatePosition);
    window.addEventListener("scroll", updatePosition, true);

    function onPointerDown(e: MouseEvent) {
      const target = e.target as Node;
      if (menuRef.current?.contains(target)) return;
      if (anchorEl?.contains(target)) return;
      onClose();
    }

    function onKeyDown(e: KeyboardEvent) {
      if (e.key === "Escape") onClose();
    }

    document.addEventListener("mousedown", onPointerDown);
    window.addEventListener("keydown", onKeyDown);
    return () => {
      window.removeEventListener("resize", updatePosition);
      window.removeEventListener("scroll", updatePosition, true);
      document.removeEventListener("mousedown", onPointerDown);
      window.removeEventListener("keydown", onKeyDown);
    };
  }, [anchorEl, onClose]);

  if (!position) return null;

  return createPortal(
    <div
      ref={menuRef}
      className={`config-popover is-side is-${position.placement}`}
      role="dialog"
      aria-label={title}
      style={{
        left: position.left,
        top: position.top,
        width: position.width,
        maxHeight: position.maxHeight,
      }}
    >
      <div className="config-popover-header">{title}</div>
      <div className="config-popover-list">
        {options.length === 0 ? (
          <div className="config-popover-empty">선택할 항목이 없습니다.</div>
        ) : (
          options.map((option) => {
            const isSelected = selected.includes(option);
            if (mode === "single") {
              return (
                <button
                  key={option}
                  type="button"
                  className={`config-popover-item config-popover-choice${isSelected ? " is-selected" : ""}`}
                  role="menuitemradio"
                  aria-checked={isSelected}
                  onClick={() => toggle(option)}
                >
                  <span>{option}</span>
                  {isSelected && <span className="config-popover-check" aria-hidden="true">✓</span>}
                </button>
              );
            }
            return (
              <label key={option} className="config-popover-item">
                <input
                  type="checkbox"
                  checked={isSelected}
                  onChange={() => toggle(option)}
                />
                <span>{option}</span>
              </label>
            );
          })
        )}
      </div>
    </div>,
    document.body,
  );
}
