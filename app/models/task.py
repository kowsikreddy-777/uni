from sqlalchemy import Column, String, Text, ForeignKey, DateTime, Integer, Float, Enum as SAEnum, Boolean, JSON
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
import enum
from app.db.base import BaseModel, TenantMixin


class TaskStatus(str, enum.Enum):
    TODO = "TODO"
    IN_PROGRESS = "IN_PROGRESS"
    IN_REVIEW = "IN_REVIEW"
    HOLD = "HOLD"
    BLOCKED = "BLOCKED"
    COMPLETED = "COMPLETED"
    CANCELLED = "CANCELLED"


class TaskPriority(str, enum.Enum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    URGENT = "URGENT"


class Task(TenantMixin, BaseModel):
    __tablename__ = "tasks"

    title = Column(String(500), nullable=False, index=True)
    description = Column(Text, nullable=True)
    status = Column(SAEnum(TaskStatus), default=TaskStatus.TODO, nullable=False, index=True)
    priority = Column(SAEnum(TaskPriority), default=TaskPriority.MEDIUM, nullable=False)

    client_id = Column(UUID(as_uuid=True), ForeignKey("clients.id"), nullable=True, index=True)
    assigned_to = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True, index=True)
    created_by = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    parent_task_id = Column(UUID(as_uuid=True), ForeignKey("tasks.id"), nullable=True, index=True)

    due_date = Column(DateTime(timezone=True), nullable=True, index=True)
    target_date = Column(DateTime(timezone=True), nullable=True)
    completed_at = Column(DateTime(timezone=True), nullable=True)
    estimated_hours = Column(Integer, nullable=True)
    is_unbilled = Column(Boolean, default=False, nullable=False)
    reviewer_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True)
    is_verified = Column(Boolean, default=False, nullable=False)

    # Recurring
    is_recurring = Column(Boolean, default=False)
    recurrence_rule = Column(String(200), nullable=True)  # RRULE format
    next_occurrence = Column(DateTime(timezone=True), nullable=True)

    # Workflow
    workflow_stage = Column(String(100), nullable=True)
    tags = Column(String(500), nullable=True)

    # Relationships
    client = relationship("Client", back_populates="tasks")
    subtasks = relationship("Task", back_populates="parent_task", foreign_keys=[parent_task_id], lazy="noload")
    parent_task = relationship("Task", back_populates="subtasks", remote_side="Task.id", foreign_keys=[parent_task_id])
    time_entries = relationship("TimeEntry", back_populates="task", lazy="noload")
    comments = relationship("TaskComment", back_populates="task", lazy="noload")


class TaskComment(TenantMixin, BaseModel):
    __tablename__ = "task_comments"

    task_id = Column(UUID(as_uuid=True), ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    content = Column(Text, nullable=False)
    is_internal = Column(Boolean, default=True)

    task = relationship("Task", back_populates="comments")


class ChecklistItem(TenantMixin, BaseModel):
    """Checklist items within a task."""
    __tablename__ = "checklist_items"

    task_id = Column(UUID(as_uuid=True), ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False, index=True)
    title = Column(String(500), nullable=False)
    is_completed = Column(Boolean, default=False, nullable=False)
    completed_by = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True)
    completed_at = Column(DateTime(timezone=True), nullable=True)
    sort_order = Column(Integer, default=0)

    task = relationship("Task", lazy="noload")


# ── IT Industry Models ────────────────────────────────────────────────────────

class SprintStatus(str, enum.Enum):
    PLANNING = "planning"
    ACTIVE = "active"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class SprintBoard(TenantMixin, BaseModel):
    """Sprint board — SOW IT vertical."""
    __tablename__ = "sprint_boards"

    name = Column(String(255), nullable=False, index=True)
    client_id = Column(UUID(as_uuid=True), ForeignKey("clients.id"), nullable=True, index=True)
    goal = Column(String(1000), nullable=True)
    status = Column(SAEnum(SprintStatus), default=SprintStatus.PLANNING, nullable=False, index=True)
    start_date = Column(DateTime(timezone=True), nullable=True)
    end_date = Column(DateTime(timezone=True), nullable=True)
    created_by = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)

    client = relationship("Client", lazy="noload")


class BugSeverity(str, enum.Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class BugReport(TenantMixin, BaseModel):
    """Bug tracker — SOW IT vertical."""
    __tablename__ = "bug_reports"

    title = Column(String(500), nullable=False, index=True)
    description = Column(Text, nullable=True)
    severity = Column(SAEnum(BugSeverity), default=BugSeverity.MEDIUM, nullable=False, index=True)
    priority = Column(String(20), default="medium", nullable=True)   # low | medium | high | urgent
    status = Column(SAEnum(TaskStatus), default=TaskStatus.TODO, nullable=False, index=True)
    client_id = Column(UUID(as_uuid=True), ForeignKey("clients.id"), nullable=True, index=True)
    sprint_id = Column(UUID(as_uuid=True), ForeignKey("sprint_boards.id"), nullable=True, index=True)
    reported_by = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    assigned_to = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True)
    steps_to_reproduce = Column(Text, nullable=True)
    expected_behavior = Column(Text, nullable=True)
    actual_behavior = Column(Text, nullable=True)
    resolved_at = Column(DateTime(timezone=True), nullable=True)

    client = relationship("Client", lazy="noload")
    sprint = relationship("SprintBoard", lazy="noload")


class SLAConfig(TenantMixin, BaseModel):
    """SLA tracking configuration — SOW IT vertical."""
    __tablename__ = "sla_configs"

    name = Column(String(255), nullable=False)
    client_id = Column(UUID(as_uuid=True), ForeignKey("clients.id"), nullable=True, index=True)
    priority = Column(SAEnum(TaskPriority), default=TaskPriority.MEDIUM, nullable=False)
    response_time_hours = Column(Integer, nullable=False, default=4)   # first response SLA
    resolution_time_hours = Column(Integer, nullable=False, default=24) # resolution SLA
    is_active = Column(Boolean, default=True)
    created_by = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)

    client = relationship("Client", lazy="noload")


# ── To-Do Management (Module 13) ──────────────────────────────────────────────

class TodoRepeat(str, enum.Enum):
    NONE = "none"
    DAILY = "daily"
    WEEKLY = "weekly"
    MONTHLY = "monthly"


class Todo(TenantMixin, BaseModel):
    """Standalone to-dos — separate from tasks (Module 13)."""
    __tablename__ = "todos"

    title = Column(String(500), nullable=False)
    description = Column(Text, nullable=True)
    is_completed = Column(Boolean, default=False, nullable=False)
    completed_at = Column(DateTime(timezone=True), nullable=True)
    due_date = Column(DateTime(timezone=True), nullable=True, index=True)
    repeat_rule = Column(SAEnum(TodoRepeat), default=TodoRepeat.NONE, nullable=False)
    category = Column(String(100), nullable=True)
    assigned_to = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True, index=True)
    created_by = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    priority = Column(SAEnum(TaskPriority), default=TaskPriority.MEDIUM, nullable=False)
    task_id = Column(UUID(as_uuid=True), ForeignKey("tasks.id", ondelete="SET NULL"), nullable=True, index=True)

    assigned_user = relationship("User", foreign_keys=[assigned_to], lazy="noload")
    task = relationship("Task", foreign_keys=[task_id], lazy="noload")


class TaskAuditLog(TenantMixin, BaseModel):
    """Audit trail for task changes — who changed what, when."""
    __tablename__ = "task_audit_logs"

    task_id = Column(UUID(as_uuid=True), ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    action = Column(String(100), nullable=False)   # e.g. "status_changed", "assigned", "verified"
    field_name = Column(String(100), nullable=True)
    old_value = Column(Text, nullable=True)
    new_value = Column(Text, nullable=True)

    task = relationship("Task", lazy="noload")
    user = relationship("User", lazy="noload")


class TaskCustomField(TenantMixin, BaseModel):
    """Firm-configurable custom fields per task."""
    __tablename__ = "task_custom_fields"

    name = Column(String(255), nullable=False)
    field_type = Column(String(50), nullable=False, default="text")  # text, number, date, select
    options = Column(JSON, nullable=True)  # for select type
    is_required = Column(Boolean, default=False)
    sort_order = Column(Integer, default=0)


class TaskCustomFieldValue(TenantMixin, BaseModel):
    """Values for custom fields on specific tasks."""
    __tablename__ = "task_custom_field_values"

    task_id = Column(UUID(as_uuid=True), ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False, index=True)
    field_id = Column(UUID(as_uuid=True), ForeignKey("task_custom_fields.id", ondelete="CASCADE"), nullable=False)
    value = Column(Text, nullable=True)

    task = relationship("Task", lazy="noload")
    field = relationship("TaskCustomField", lazy="noload")


class TaskTemplate(TenantMixin, BaseModel):
    """Reusable task templates — SOW: task templates."""
    __tablename__ = "task_templates"

    name = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    default_priority = Column(String(20), default="medium", nullable=False)
    default_status = Column(String(30), default="todo", nullable=False)
    estimated_hours = Column(Float, nullable=True)
    checklist = Column(JSON, nullable=True)   # list[str]
    tags = Column(String(500), nullable=True)
    created_by = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
