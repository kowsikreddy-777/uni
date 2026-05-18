from sqlalchemy import Column, String, Integer, ForeignKey, DateTime, Boolean, Numeric, Enum as SAEnum, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
import enum
from app.db.base import BaseModel, TenantMixin


class TimerStatus(str, enum.Enum):
    RUNNING = "running"
    PAUSED = "paused"
    STOPPED = "stopped"


class ApprovalStatus(str, enum.Enum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"


class TimeEntry(TenantMixin, BaseModel):
    __tablename__ = "time_entries"

    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False, index=True)
    task_id = Column(UUID(as_uuid=True), ForeignKey("tasks.id"), nullable=True, index=True)
    client_id = Column(UUID(as_uuid=True), ForeignKey("clients.id"), nullable=True, index=True)

    description = Column(Text, nullable=True)
    started_at = Column(DateTime(timezone=True), nullable=False)
    ended_at = Column(DateTime(timezone=True), nullable=True)
    duration_minutes = Column(Integer, nullable=True)  # computed on stop

    is_billable = Column(Boolean, default=True)
    hourly_rate = Column(Numeric(10, 2), nullable=True)
    timer_status = Column(SAEnum(TimerStatus), default=TimerStatus.STOPPED)
    paused_at = Column(DateTime(timezone=True), nullable=True)   # set when timer is paused
    approval_status = Column(SAEnum(ApprovalStatus), default=ApprovalStatus.PENDING)
    approved_by = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True)

    task = relationship("Task", back_populates="time_entries")


class AttendanceRecord(TenantMixin, BaseModel):
    __tablename__ = "attendance_records"

    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False, index=True)
    date = Column(String(20), nullable=False, index=True)  # YYYY-MM-DD
    clock_in = Column(DateTime(timezone=True), nullable=True)
    clock_out = Column(DateTime(timezone=True), nullable=True)
    work_mode = Column(String(20), default="office")  # office | wfh | field
    total_hours = Column(Numeric(5, 2), nullable=True)
    overtime_hours = Column(Numeric(5, 2), nullable=True)
    notes = Column(String(500), nullable=True)
    is_leave = Column(Boolean, default=False)
    leave_type = Column(String(50), nullable=True)  # casual | sick | pl
    leave_approved = Column(Boolean, nullable=True)
