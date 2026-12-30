from datetime import date, datetime, timezone

from sqlalchemy import (JSON, Boolean, Date, DateTime, Float, ForeignKey, Index, Integer,
                        String, Text, UniqueConstraint)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base


def now():
    return datetime.now(timezone.utc)


class Role:
    ADMIN = "admin"
    MANAGEMENT = "management"
    REVIEWER = "reviewer"
    ALL = (ADMIN, MANAGEMENT, REVIEWER)


class RecStatus:
    SUBMITTED = "submitted"
    VALIDATING = "validating"
    DOWNLOADING = "downloading"
    UPLOADED = "uploaded"
    TRANSCRIBING = "transcribing"
    IDENTIFYING = "identifying_speakers"
    EVALUATING = "evaluating"
    COMPLETED = "completed"
    NEEDS_REVIEW = "needs_human_review"
    NEEDS_UPLOAD = "needs_upload"
    FAILED = "failed"
    ALL = (SUBMITTED, VALIDATING, DOWNLOADING, UPLOADED, TRANSCRIBING, IDENTIFYING,
           EVALUATING, COMPLETED, NEEDS_REVIEW, NEEDS_UPLOAD, FAILED)


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    full_name: Mapped[str] = mapped_column(String(255))
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(20), default=Role.REVIEWER)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    reviewer_id: Mapped[int | None] = mapped_column(ForeignKey("reviewers.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Reviewer(Base):
    __tablename__ = "reviewers"
    id: Mapped[int] = mapped_column(primary_key=True)
    reviewer_code: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    full_name: Mapped[str] = mapped_column(String(255), index=True)
    email: Mapped[str] = mapped_column(String(255), unique=True)
    department: Mapped[str] = mapped_column(String(120), default="")
    designation: Mapped[str] = mapped_column(String(120), default="")
    status: Mapped[str] = mapped_column(String(20), default="active", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)
    interviews = relationship("Interview", back_populates="reviewer")


class Interview(Base):
    __tablename__ = "interviews"
    id: Mapped[int] = mapped_column(primary_key=True)
    interview_code: Mapped[str] = mapped_column(String(100), unique=True, index=True)
    reviewer_id: Mapped[int] = mapped_column(ForeignKey("reviewers.id"), index=True)
    candidate_ref: Mapped[str] = mapped_column(String(120))
    job_role: Mapped[str] = mapped_column(String(160), index=True)
    interview_date: Mapped[date | None] = mapped_column(Date, nullable=True, index=True)
    language: Mapped[str] = mapped_column(String(20), default="auto")
    recording_url: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    notes: Mapped[str] = mapped_column(Text, default="")
    archived: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)
    reviewer = relationship("Reviewer", back_populates="interviews")
    recording = relationship("Recording", back_populates="interview", uselist=False)


class Recording(Base):
    """Metadata only. The media file is deleted right after processing."""
    __tablename__ = "recordings"
    __table_args__ = (UniqueConstraint("interview_id", name="uq_recording_interview"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    interview_id: Mapped[int] = mapped_column(ForeignKey("interviews.id"), index=True)
    source: Mapped[str] = mapped_column(String(10))  # link | upload
    source_url: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    url_hash: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    file_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    original_filename: Mapped[str | None] = mapped_column(String(255), nullable=True)
    size_bytes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(String(30), default=RecStatus.SUBMITTED, index=True)
    status_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    duration_seconds: Mapped[float | None] = mapped_column(Float, nullable=True)
    language_detected: Mapped[str | None] = mapped_column(String(30), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)
    interview = relationship("Interview", back_populates="recording")
    transcript = relationship("Transcript", back_populates="recording", uselist=False, cascade="all, delete-orphan")
    speakers = relationship("Speaker", back_populates="recording", cascade="all, delete-orphan")
    evaluation = relationship("Evaluation", back_populates="recording", uselist=False, cascade="all, delete-orphan")
    jobs = relationship("ProcessingJob", back_populates="recording", cascade="all, delete-orphan")


class Transcript(Base):
    __tablename__ = "transcripts"
    id: Mapped[int] = mapped_column(primary_key=True)
    recording_id: Mapped[int] = mapped_column(ForeignKey("recordings.id"), unique=True)
    segments: Mapped[list] = mapped_column(JSON)  # [{start,end,speaker,text}]
    full_text: Mapped[str] = mapped_column(Text, default="")
    language: Mapped[str | None] = mapped_column(String(30), nullable=True)
    provider: Mapped[str] = mapped_column(String(40), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    recording = relationship("Recording", back_populates="transcript")


class Speaker(Base):
    __tablename__ = "speakers"
    __table_args__ = (UniqueConstraint("recording_id", "label", name="uq_speaker_label"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    recording_id: Mapped[int] = mapped_column(ForeignKey("recordings.id"), index=True)
    label: Mapped[str] = mapped_column(String(50))
    role: Mapped[str] = mapped_column(String(20), default="unknown")  # reviewer|candidate|other|unknown
    suggested_role: Mapped[str | None] = mapped_column(String(20), nullable=True)
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    confirmed: Mapped[bool] = mapped_column(Boolean, default=False)
    recording = relationship("Recording", back_populates="speakers")


class Evaluation(Base):
    __tablename__ = "evaluations"
    id: Mapped[int] = mapped_column(primary_key=True)
    recording_id: Mapped[int] = mapped_column(ForeignKey("recordings.id"), unique=True)
    interview_id: Mapped[int] = mapped_column(ForeignKey("interviews.id"), index=True)
    reviewer_id: Mapped[int] = mapped_column(ForeignKey("reviewers.id"), index=True)
    ai_raw_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    ai_normalized_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    final_raw_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    final_normalized_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    coverage: Mapped[float] = mapped_column(Float, default=0)  # share of rubric weight assessable
    summary: Mapped[str] = mapped_column(Text, default="")
    strengths: Mapped[list] = mapped_column(JSON, default=list)
    improvements: Mapped[list] = mapped_column(JSON, default=list)
    needs_human_review: Mapped[bool] = mapped_column(Boolean, default=False)
    review_reasons: Mapped[list] = mapped_column(JSON, default=list)
    review_status: Mapped[str] = mapped_column(String(20), default="pending")  # pending|reviewed
    human_notes: Mapped[str] = mapped_column(Text, default="")
    model: Mapped[str] = mapped_column(String(80), default="")
    prompt_version: Mapped[str] = mapped_column(String(20), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, index=True)
    recording = relationship("Recording", back_populates="evaluation")
    categories = relationship("EvaluationCategory", back_populates="evaluation",
                              cascade="all, delete-orphan", order_by="EvaluationCategory.id")


class EvaluationCategory(Base):
    __tablename__ = "evaluation_categories"
    __table_args__ = (UniqueConstraint("evaluation_id", "key", name="uq_eval_category"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    evaluation_id: Mapped[int] = mapped_column(ForeignKey("evaluations.id"), index=True)
    key: Mapped[str] = mapped_column(String(50))
    name: Mapped[str] = mapped_column(String(120))
    max_score: Mapped[int] = mapped_column(Integer)  # rubric weight
    score: Mapped[float | None] = mapped_column(Float, nullable=True)  # 0-5, None = Not Assessable
    weighted_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    assessable: Mapped[bool] = mapped_column(Boolean, default=True)
    explanation: Mapped[str] = mapped_column(Text, default="")
    strengths: Mapped[list] = mapped_column(JSON, default=list)
    improvements: Mapped[list] = mapped_column(JSON, default=list)
    confidence: Mapped[str] = mapped_column(String(10), default="medium")
    human_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    override_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    evaluation = relationship("Evaluation", back_populates="categories")
    evidence = relationship("EvaluationEvidence", back_populates="category",
                            cascade="all, delete-orphan", order_by="EvaluationEvidence.timestamp_sec")


class EvaluationEvidence(Base):
    __tablename__ = "evaluation_evidence"
    id: Mapped[int] = mapped_column(primary_key=True)
    category_id: Mapped[int] = mapped_column(ForeignKey("evaluation_categories.id"), index=True)
    timestamp_sec: Mapped[float] = mapped_column(Float)
    speaker: Mapped[str] = mapped_column(String(20), default="reviewer")
    quote: Mapped[str] = mapped_column(Text)
    note: Mapped[str] = mapped_column(Text, default="")
    verified: Mapped[bool] = mapped_column(Boolean, default=False)
    category = relationship("EvaluationCategory", back_populates="evidence")


class ProcessingJob(Base):
    __tablename__ = "processing_jobs"
    id: Mapped[int] = mapped_column(primary_key=True)
    recording_id: Mapped[int] = mapped_column(ForeignKey("recordings.id"), index=True)
    kind: Mapped[str] = mapped_column(String(30))  # pipeline | evaluate
    status: Mapped[str] = mapped_column(String(20), default="queued")  # queued|running|done|failed
    stage: Mapped[str | None] = mapped_column(String(30), nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    recording = relationship("Recording", back_populates="jobs")


class AuditLog(Base):
    __tablename__ = "audit_logs"
    __table_args__ = (Index("ix_audit_entity", "entity_type", "entity_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    action: Mapped[str] = mapped_column(String(60), index=True)
    entity_type: Mapped[str] = mapped_column(String(40))
    entity_id: Mapped[str | None] = mapped_column(String(40), nullable=True)
    detail: Mapped[dict] = mapped_column(JSON, default=dict)
    ip: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, index=True)
