from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class UserOut(ORM):
    id: int
    email: str
    full_name: str
    role: str
    reviewer_id: int | None = None


class ReviewerIn(BaseModel):
    reviewer_code: str = Field(min_length=1, max_length=50)
    full_name: str = Field(min_length=1, max_length=255)
    email: EmailStr
    department: str = ""
    designation: str = ""
    status: Literal["active", "inactive"] = "active"


class ReviewerOut(ORM):
    id: int
    reviewer_code: str
    full_name: str
    email: str
    department: str
    designation: str
    status: str
    created_at: datetime


Lang = Literal["english", "malayalam", "auto"]


class InterviewIn(BaseModel):
    interview_code: str = Field(min_length=1, max_length=100)
    reviewer_id: int
    candidate_ref: str = Field(min_length=1, max_length=120)
    job_role: str = Field(min_length=1, max_length=160)
    interview_date: date | None = None
    language: Lang = "auto"
    recording_url: str | None = None
    notes: str = ""


class InterviewUpdate(BaseModel):
    reviewer_id: int | None = None
    candidate_ref: str | None = None
    job_role: str | None = None
    interview_date: date | None = None
    language: Lang | None = None
    recording_url: str | None = None
    notes: str | None = None
    archived: bool | None = None


class RecordingBrief(ORM):
    id: int
    status: str
    status_message: str | None = None


class InterviewOut(ORM):
    id: int
    interview_code: str
    reviewer_id: int
    reviewer_name: str | None = None
    candidate_ref: str
    job_role: str
    interview_date: date | None
    language: str
    recording_url: str | None
    notes: str
    archived: bool
    created_at: datetime
    recording: RecordingBrief | None = None
    score: float | None = None


class ImportLinkIn(BaseModel):
    reviewer_id: int | None = None
    reviewer_name: str | None = None
    interview_code: str | None = Field(default=None, max_length=100)
    candidate_ref: str = Field(default="N/A", max_length=120)
    job_role: str = Field(default="Technical Interview", max_length=160)
    language: Lang = "auto"
    interview_date: date | None = None
    url: str


class RecordingOut(ORM):
    id: int
    interview_id: int
    source: str
    source_url: str | None
    original_filename: str | None
    size_bytes: int | None
    status: str
    status_message: str | None
    duration_seconds: float | None
    language_detected: str | None
    created_at: datetime
    updated_at: datetime
    interview_code: str | None = None
    reviewer_name: str | None = None
    job_role: str | None = None
    score: float | None = None
    needs_upload: bool = False


class SpeakerOut(ORM):
    id: int
    label: str
    role: str
    suggested_role: str | None
    confidence: float | None
    reason: str | None
    confirmed: bool


class SpeakerConfirmIn(BaseModel):
    mapping: dict[str, Literal["reviewer", "candidate", "other"]]


class EvidenceOut(ORM):
    timestamp_sec: float
    speaker: str
    quote: str
    note: str
    verified: bool


class CategoryOut(ORM):
    id: int
    key: str
    name: str
    max_score: int
    score: float | None
    weighted_score: float | None
    assessable: bool
    explanation: str
    strengths: list
    improvements: list
    confidence: str
    human_score: float | None
    override_reason: str | None
    evidence: list[EvidenceOut]


class EvaluationOut(ORM):
    id: int
    ai_raw_score: float | None
    ai_normalized_score: float | None
    final_raw_score: float | None
    final_normalized_score: float | None
    coverage: float
    summary: str
    strengths: list
    improvements: list
    needs_human_review: bool
    review_reasons: list
    review_status: str
    human_notes: str
    model: str
    prompt_version: str
    categories: list[CategoryOut]


class CategoryOverride(BaseModel):
    key: str
    human_score: float | None = Field(default=None, ge=0, le=5)
    override_reason: str | None = None


class ReviewIn(BaseModel):
    overrides: list[CategoryOverride] = []
    human_notes: str = ""
    mark_reviewed: bool = True


class SegmentOut(BaseModel):
    start: float
    end: float
    speaker: str
    text: str


class RecordingDetail(RecordingOut):
    interview: InterviewOut | None = None
    speakers: list[SpeakerOut] = []
    segments: list[SegmentOut] = []
    evaluation: EvaluationOut | None = None
