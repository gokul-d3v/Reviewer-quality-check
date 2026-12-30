import os
import tempfile

_tmp = tempfile.mkdtemp(prefix="evaltest-")
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp}/test.db"
os.environ["RUN_JOBS_INLINE"] = "true"
os.environ["TEMP_DIR"] = f"{_tmp}/media"
os.environ["SECRET_KEY"] = "test-secret"
os.environ["GEMINI_API_KEY"] = ""

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.ai.providers.base import AIProvider, ProviderNotConfigured  # noqa: E402
from app.core.config import settings  # noqa: E402
from app.core.db import Base, SessionLocal, engine  # noqa: E402
from app.core.security import hash_password  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Reviewer, Role, User  # noqa: E402
from app.services import pipeline  # noqa: E402

MP4 = b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 2000

SEGMENTS = [
    {"start": 0, "end": 10, "speaker": "Speaker 1", "text": "Hello welcome today we will discuss Python and backend development"},
    {"start": 10, "end": 20, "speaker": "Speaker 2", "text": "Thank you happy to be here"},
    {"start": 30, "end": 40, "speaker": "Speaker 1", "text": "Can you explain Python decorators and how they work"},
    {"start": 43, "end": 50, "speaker": "Speaker 2", "text": "A decorator modifies another function"},
    {"start": 70, "end": 78, "speaker": "Speaker 1", "text": "Can you give a practical example of using a decorator"},
    {"start": 80, "end": 90, "speaker": "Speaker 2", "text": "We can use decorators for authentication"},
    {"start": 100, "end": 110, "speaker": "Speaker 1", "text": "Why would you choose a decorator instead of middleware here"},
    {"start": 150, "end": 160, "speaker": "Speaker 1", "text": "Thank you that concludes the interview do you have any questions"},
]


class FakeProvider(AIProvider):
    name, model = "fake", "fake-1"
    configured = True
    role_conf = 0.95
    bad_evidence = False

    def check_configured(self):
        if not self.configured:
            raise ProviderNotConfigured("GEMINI_API_KEY is not configured.")

    def transcribe(self, media_path, language_hint, part=1, known_roles=""):
        return {"language": "english", "segments": [dict(s) for s in SEGMENTS],
                "speaker_roles": [
                    {"label": "Speaker 1", "role": "reviewer", "confidence": self.role_conf, "reason": "asks questions"},
                    {"label": "Speaker 2", "role": "candidate", "confidence": self.role_conf, "reason": "answers"}]}

    def generate_json(self, prompt, schema=None):
        if "STAGE A" in prompt:
            return {"items": [{"type": "question", "timestamp_sec": 30, "quote": "Can you explain Python decorators", "note": "q"}]}
        from app.ai.rubric import RUBRIC
        cats = []
        for i, c in enumerate(RUBRIC):
            quote = "Can you explain Python decorators and how they work"
            if self.bad_evidence and i == 0:
                quote = "completely invented sentence about kubernetes clusters"
            cats.append({"key": c["key"], "assessable": True, "score": 4, "explanation": "ok",
                         "strengths": ["clear"], "improvements": ["more depth"], "confidence": "high",
                         "evidence": [{"timestamp_sec": 30, "quote": quote, "note": "question"}]})
        return {"summary": "Solid interview.", "strengths": ["structured"], "improvements": ["probe more"], "categories": cats}


@pytest.fixture(autouse=True)
def db_reset(monkeypatch):
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    FakeProvider.configured, FakeProvider.role_conf, FakeProvider.bad_evidence = True, 0.95, False
    monkeypatch.setattr(pipeline, "get_provider", lambda: FakeProvider())
    monkeypatch.setattr(pipeline, "get_stt_provider", lambda: FakeProvider())
    monkeypatch.setattr(pipeline.media, "extract_audio_chunks", lambda src, workdir, cs: [(src, 0.0)])
    monkeypatch.setattr(settings, "run_jobs_inline", True)
    db = SessionLocal()
    db.add(User(email="admin@test.com", full_name="Admin", password_hash=hash_password("pass1234"), role=Role.ADMIN))
    db.add(User(email="mgmt@test.com", full_name="Mgmt", password_hash=hash_password("pass1234"), role=Role.MANAGEMENT))
    db.add(Reviewer(reviewer_code="R1", full_name="Asha Nair", email="asha@x.com", department="Eng", designation="Sr"))
    db.commit()
    db.close()
    yield


def make_client(email="admin@test.com"):
    c = TestClient(app)
    r = c.post("/api/auth/login", json={"email": email, "password": "pass1234"})
    assert r.status_code == 200, r.text
    return c


@pytest.fixture
def admin():
    return make_client()


@pytest.fixture
def mgmt():
    return make_client("mgmt@test.com")


def upload(c, code="INT-1", name="a.mp4", content=MP4, **kw):
    data = {"reviewer_id": 1, "interview_code": code, "candidate_ref": "CAND-1", "job_role": "Python Developer",
            "language": "english"}
    data.update(kw)
    return c.post("/api/recordings/upload", data=data, files={"file": (name, content, "video/mp4")})
