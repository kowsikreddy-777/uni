"""
HR industry-specific models.
SOW HR vertical: candidate pipeline, job posting tracker, interview scheduling.
"""
from sqlalchemy import Column, String, Text, ForeignKey, DateTime, Enum as SAEnum, Boolean
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
import enum
from app.db.base import BaseModel, TenantMixin


class CandidateStatus(str, enum.Enum):
    APPLIED = "applied"
    SCREENING = "screening"
    INTERVIEW = "interview"
    OFFERED = "offered"
    PLACED = "placed"
    REJECTED = "rejected"
    WITHDRAWN = "withdrawn"


class JobPostingStatus(str, enum.Enum):
    OPEN = "open"
    CLOSED = "closed"
    ON_HOLD = "on_hold"
    FILLED = "filled"


class JobPosting(TenantMixin, BaseModel):
    """Job posting tracker — SOW HR vertical."""
    __tablename__ = "job_postings"

    title = Column(String(255), nullable=False, index=True)
    client_id = Column(UUID(as_uuid=True), ForeignKey("clients.id"), nullable=True, index=True)  # employer
    description = Column(Text, nullable=True)
    department = Column(String(255), nullable=True)
    location = Column(String(255), nullable=True)
    employment_type = Column(String(50), nullable=True)   # full_time | part_time | contract | internship
    skills_required = Column(String(1000), nullable=True)
    experience_years = Column(String(50), nullable=True)
    salary_range = Column(String(100), nullable=True)
    status = Column(SAEnum(JobPostingStatus), default=JobPostingStatus.OPEN, nullable=False, index=True)
    posted_date = Column(DateTime(timezone=True), nullable=True)
    closing_date = Column(DateTime(timezone=True), nullable=True)
    created_by = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)

    client = relationship("Client", lazy="noload")
    candidates = relationship("Candidate", back_populates="job_posting", lazy="noload")


class Candidate(TenantMixin, BaseModel):
    """Candidate pipeline — SOW HR vertical."""
    __tablename__ = "candidates"

    full_name = Column(String(255), nullable=False, index=True)
    email = Column(String(255), nullable=True, index=True)
    phone = Column(String(20), nullable=True)
    job_posting_id = Column(UUID(as_uuid=True), ForeignKey("job_postings.id"), nullable=True, index=True)
    client_id = Column(UUID(as_uuid=True), ForeignKey("clients.id"), nullable=True, index=True)  # employer
    status = Column(SAEnum(CandidateStatus), default=CandidateStatus.APPLIED, nullable=False, index=True)
    resume_url = Column(String(1000), nullable=True)
    skills = Column(String(1000), nullable=True)
    experience_years = Column(String(50), nullable=True)
    current_ctc = Column(String(100), nullable=True)
    expected_ctc = Column(String(100), nullable=True)
    notice_period = Column(String(50), nullable=True)
    notes = Column(Text, nullable=True)
    assigned_to = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True)

    job_posting = relationship("JobPosting", back_populates="candidates")
    interviews = relationship("InterviewSchedule", back_populates="candidate", lazy="noload")


class InterviewSchedule(TenantMixin, BaseModel):
    """Interview scheduling — SOW HR vertical."""
    __tablename__ = "interview_schedules"

    candidate_id = Column(UUID(as_uuid=True), ForeignKey("candidates.id"), nullable=False, index=True)
    job_posting_id = Column(UUID(as_uuid=True), ForeignKey("job_postings.id"), nullable=True, index=True)
    interviewer_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True)
    scheduled_at = Column(DateTime(timezone=True), nullable=False)
    duration_minutes = Column(String(20), nullable=True)
    interview_type = Column(String(50), nullable=True)  # phone, video, in-person, technical
    location_or_link = Column(String(500), nullable=True)
    feedback = Column(Text, nullable=True)
    result = Column(String(50), nullable=True)  # pass, fail, hold
    is_completed = Column(Boolean, default=False)

    candidate = relationship("Candidate", back_populates="interviews")
