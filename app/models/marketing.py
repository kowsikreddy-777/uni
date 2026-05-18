"""
Marketing industry-specific models.
SOW Marketing vertical: campaign management, content approval workflows.
"""
from sqlalchemy import Column, String, Text, ForeignKey, DateTime, Enum as SAEnum, Boolean, Numeric, Integer
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
import enum
from app.db.base import BaseModel, TenantMixin


class CampaignStatus(str, enum.Enum):
    PLANNING = "planning"
    ACTIVE = "active"
    PAUSED = "paused"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class ContentStatus(str, enum.Enum):
    DRAFT = "draft"
    IN_REVIEW = "in_review"
    APPROVED = "approved"
    REJECTED = "rejected"
    PUBLISHED = "published"


class Campaign(TenantMixin, BaseModel):
    """Campaign management — SOW Marketing vertical."""
    __tablename__ = "campaigns"

    name = Column(String(255), nullable=False, index=True)
    client_id = Column(UUID(as_uuid=True), ForeignKey("clients.id"), nullable=True, index=True)
    description = Column(Text, nullable=True)
    campaign_type = Column(String(100), nullable=True)  # social, email, SEO, PPC, etc.
    status = Column(SAEnum(CampaignStatus), default=CampaignStatus.PLANNING, nullable=False, index=True)
    start_date = Column(DateTime(timezone=True), nullable=True)
    end_date = Column(DateTime(timezone=True), nullable=True)
    budget = Column(Numeric(12, 2), nullable=True)
    spent = Column(Numeric(12, 2), default=0)
    target_audience = Column(String(500), nullable=True)
    goals = Column(Text, nullable=True)
    created_by = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    assigned_to = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True)

    client = relationship("Client", lazy="noload")
    content_items = relationship("ContentItem", back_populates="campaign", lazy="noload")


class ContentItem(TenantMixin, BaseModel):
    """Content approval workflow — SOW Marketing vertical."""
    __tablename__ = "content_items"

    campaign_id = Column(UUID(as_uuid=True), ForeignKey("campaigns.id"), nullable=True, index=True)
    title = Column(String(255), nullable=False)
    content_type = Column(String(100), nullable=True)  # post, blog, video, banner, email
    platform = Column(String(100), nullable=True)       # Instagram, LinkedIn, Facebook, etc.
    body = Column(Text, nullable=True)
    media_url = Column(String(1000), nullable=True)
    status = Column(SAEnum(ContentStatus), default=ContentStatus.DRAFT, nullable=False, index=True)
    scheduled_publish_at = Column(DateTime(timezone=True), nullable=True)
    published_at = Column(DateTime(timezone=True), nullable=True)
    created_by = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    reviewed_by = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True)
    review_notes = Column(Text, nullable=True)

    campaign = relationship("Campaign", back_populates="content_items")


class MediaPlan(TenantMixin, BaseModel):
    """Media plan — SOW Marketing vertical."""
    __tablename__ = "media_plans"

    campaign_id = Column(UUID(as_uuid=True), ForeignKey("campaigns.id"), nullable=True, index=True)
    client_id = Column(UUID(as_uuid=True), ForeignKey("clients.id"), nullable=True, index=True)
    title = Column(String(255), nullable=False)
    channel = Column(String(100), nullable=False)       # TV, Digital, Print, OOH, Radio, Social
    platform = Column(String(100), nullable=True)       # YouTube, Instagram, Google Ads, etc.
    start_date = Column(DateTime(timezone=True), nullable=True)
    end_date = Column(DateTime(timezone=True), nullable=True)
    budget = Column(Numeric(12, 2), nullable=True)
    spent = Column(Numeric(12, 2), default=0)
    impressions_target = Column(Integer, nullable=True)
    actual_impressions = Column(Integer, nullable=True)
    reach_target = Column(Integer, nullable=True)
    actual_reach = Column(Integer, nullable=True)
    status = Column(String(50), default="planning")
    notes = Column(Text, nullable=True)
    created_by = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)


class BrandAsset(TenantMixin, BaseModel):
    """Brand asset library — SOW Marketing vertical."""
    __tablename__ = "brand_assets"

    client_id = Column(UUID(as_uuid=True), ForeignKey("clients.id"), nullable=True, index=True)
    name = Column(String(255), nullable=False)
    asset_type = Column(String(100), nullable=False)    # logo | color_palette | font | template | banner | video
    file_url = Column(String(1000), nullable=True)
    description = Column(Text, nullable=True)
    tags = Column(String(500), nullable=True)
    version = Column(String(50), nullable=True)
    created_by = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
