from __future__ import annotations


class AiOSError(Exception):
    """Base exception for expected AI OS failures."""


class WorkspaceError(AiOSError):
    """Raised when workspace storage cannot be safely read or written."""


class TaskGraphError(AiOSError):
    """Raised when a task graph is invalid or cannot be executed."""


class ApprovalError(AiOSError):
    """Raised when permission approval cannot be applied."""


class ToolExecutionError(AiOSError):
    """Raised when a tool fails in an expected, reportable way."""

