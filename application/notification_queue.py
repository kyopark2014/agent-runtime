"""Notification sinks for agent streaming output."""

from __future__ import annotations

import logging

logger = logging.getLogger("notification_queue")


class QueueNotificationSink:
    """Same API as the former Streamlit NotificationQueue, but forwards to a queue.

    Used by FastAPI SSE to stream agent output to the browser.
    """

    def __init__(self, message_queue):
        self._q = message_queue
        self._streaming_slot = None
        self._tool_slots: dict[str, object] = {}
        self._tool_names: dict[str, str] = {}

    def reset(self):
        self._streaming_slot = None
        self._tool_slots = {}
        self._tool_names = {}

    def notify(self, message: str):
        self._streaming_slot = None
        self._q.put({"type": "info", "data": message})

    def respond(self, message: str):
        self._streaming_slot = None
        self._q.put({"type": "markdown", "data": message})

    def stream(self, message: str):
        if self._streaming_slot is None:
            self._streaming_slot = object()
        self._q.put({"type": "markdown", "data": message})

    def result(self, message: str):
        self._streaming_slot = None
        self._q.put({"type": "markdown", "data": message})

    def tool_update(self, tool_use_id: str, message: str):
        self._streaming_slot = None
        if tool_use_id not in self._tool_slots:
            self._tool_slots[tool_use_id] = object()
        self._q.put({"type": "info", "data": message, "toolUseId": tool_use_id})

    def register_tool(self, tool_use_id: str, name: str):
        self._tool_names[tool_use_id] = name

    def get_tool_name(self, tool_use_id: str) -> str:
        return self._tool_names.get(tool_use_id, "")


# Backward-compatible alias used by older callers / tests.
NotificationQueue = QueueNotificationSink
