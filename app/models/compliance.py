from sqlalchemy import Column, String, Text, ForeignKey, DateTime, Boolean, Enum as SAEnum, Integer, Numeric
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
import enum
from app.db.base import BaseModel, TenantMixin


class ComplianceFrequency(str, enum.Enum):
    MONTHLY = "monthly"
    QUARTERLY = "quarterly"
    HALF_YEARLY = "half_yearly"
    ANNUALLY = "annually"
    ONE_TIME = "one_time"


class ComplianceStatus(str, enum.Enum):
    UPCOMING = "upcoming"
    DUE_TODAY = "due_today"
    OVERDUE = "overdue"
    COMPLETED = "completed"
    NOT_APPLICABLE = "not_applicable"


class ComplianceCalendar(TenantMixin, BaseModel):
    """
    Pre-loaded statutory due dates per industry.
    Auto-generates tasks when due date approaches.
    """
    __tablename__ = "compliance_calendar"

    title = Column(String(500), nullable=False, index=True)
    description = Column(Text, nullable=True)
    industry = Column(String(50), nullable=False, index=True)   # ca, law, cs, etc.
    form_type = Column(String(100), nullable=True)              # GSTR-1, ITR-1, etc.
    frequency = Column(SAEnum(ComplianceFrequency), nullable=False)
    due_date = Column(DateTime(timezone=True), nullable=False, index=True)
    status = Column(SAEnum(ComplianceStatus), default=ComplianceStatus.UPCOMING, nullable=False, index=True)

    client_id = Column(UUID(as_uuid=True), ForeignKey("clients.id"), nullable=True, index=True)
    assigned_to = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True, index=True)
    task_id = Column(UUID(as_uuid=True), ForeignKey("tasks.id"), nullable=True)  # auto-generated task

    # Government API sync
    govt_api_ref = Column(String(200), nullable=True)
    last_synced_at = Column(DateTime(timezone=True), nullable=True)
    auto_task_generated = Column(Boolean, default=False)
    reminder_days_before = Column(Integer, default=7)

    notes = Column(Text, nullable=True)

    # Relationships
    client = relationship("Client", lazy="noload")
    assigned_user = relationship("User", lazy="noload")


# ── CS Industry Models ────────────────────────────────────────────────────────

class BoardMeetingStatus(str, enum.Enum):
    SCHEDULED = "scheduled"
    COMPLETED = "completed"
    CANCELLED = "cancelled"
    POSTPONED = "postponed"


class BoardMeeting(TenantMixin, BaseModel):
    """Board meeting management — SOW CS vertical."""
    __tablename__ = "board_meetings"

    client_id = Column(UUID(as_uuid=True), ForeignKey("clients.id", ondelete="CASCADE"), nullable=True, index=True)
    meeting_type = Column(String(100), nullable=False)  # Board Meeting, AGM, EGM, Committee Meeting
    meeting_number = Column(String(50), nullable=True)
    scheduled_at = Column(DateTime(timezone=True), nullable=False, index=True)
    venue = Column(String(500), nullable=True)
    agenda = Column(Text, nullable=True)
    minutes = Column(Text, nullable=True)
    status = Column(SAEnum(BoardMeetingStatus), default=BoardMeetingStatus.SCHEDULED, nullable=False, index=True)
    quorum_met = Column(Boolean, nullable=True)
    created_by = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    notice_sent_at = Column(DateTime(timezone=True), nullable=True)

    client = relationship("Client", lazy="noload")


# ── Law Industry Models ───────────────────────────────────────────────────────

class CaseStage(TenantMixin, BaseModel):
    """
    Case stage workflow — SOW Law vertical.
    Tracks legal matter stages: Filing → Hearing → Judgment → Appeal.
    """
    __tablename__ = "case_stages"

    task_id = Column(UUID(as_uuid=True), ForeignKey("tasks.id"), nullable=True, index=True)  # linked matter/task (optional)
    client_id = Column(UUID(as_uuid=True), ForeignKey("clients.id"), nullable=True, index=True)
    stage_name = Column(String(255), nullable=False)   # Filing, Hearing, Judgment, Appeal, Closed
    court_name = Column(String(255), nullable=True)
    case_number = Column(String(100), nullable=True, index=True)
    opposing_counsel = Column(String(255), nullable=True)  # SOW: opposing counsel tracking
    next_hearing_date = Column(DateTime(timezone=True), nullable=True, index=True)
    hearing_notes = Column(Text, nullable=True)
    is_active = Column(Boolean, default=True)
    created_by = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)

    client = relationship("Client", lazy="noload")


class ShareRegistry(TenantMixin, BaseModel):
    """Share registry — SOW CS vertical."""
    __tablename__ = "share_registry"

    client_id = Column(UUID(as_uuid=True), ForeignKey("clients.id"), nullable=True, index=True)
    shareholder_name = Column(String(255), nullable=False)
    folio_number = Column(String(100), nullable=True)
    share_class = Column(String(50), default="equity", nullable=False)  # equity | preference | debenture
    shares_held = Column(Integer, nullable=False, default=0)
    face_value = Column(Numeric(10, 2), default=10)
    date_of_allotment = Column(String(30), nullable=True)
    pan = Column(String(20), nullable=True)
    address = Column(Text, nullable=True)
    email = Column(String(255), nullable=True)
    phone = Column(String(20), nullable=True)
    is_promoter = Column(Boolean, default=False)

    client = relationship("Client", lazy="noload")
