import os

from app.core.config import settings
from app.services import pipeline
from app.services.evidence import verify_quote
from app.services.scoring import totals
from tests.conftest import MP4, SEGMENTS, FakeProvider, make_client, upload
from fastapi.testclient import TestClient
from app.main import app


# ---------- auth / RBAC ----------
def test_login_and_me(admin):
    assert admin.get("/api/auth/me").json()["role"] == "admin"


def test_bad_login():
    r = TestClient(app).post("/api/auth/login", json={"email": "admin@test.com", "password": "nope"})
    assert r.status_code == 401


def test_protected_routes_require_auth():
    c = TestClient(app)
    assert c.get("/api/reviewers").status_code == 401
    assert c.get("/api/recordings").status_code == 401


def test_logout_clears_session(admin):
    admin.post("/api/auth/logout")
    admin.cookies.clear()
    assert admin.get("/api/auth/me").status_code == 401


def test_management_cannot_mutate(mgmt):
    r = mgmt.post("/api/reviewers", json={"reviewer_code": "R9", "full_name": "X", "email": "x@x.com"})
    assert r.status_code == 403
    assert mgmt.get("/api/reviewers").status_code == 200
    assert upload(mgmt).status_code == 403


# ---------- reviewers / interviews ----------
def test_reviewer_crud(admin):
    body = {"reviewer_code": "R2", "full_name": "Ben Joseph", "email": "ben@x.com", "department": "Eng"}
    r = admin.post("/api/reviewers", json=body)
    assert r.status_code == 201
    rid = r.json()["id"]
    assert admin.post("/api/reviewers", json=body).status_code == 409
    assert admin.get("/api/reviewers", params={"q": "ben"}).json()[0]["id"] == rid
    body["designation"] = "Lead"
    assert admin.put(f"/api/reviewers/{rid}", json=body).json()["designation"] == "Lead"
    assert admin.delete(f"/api/reviewers/{rid}").json()["status"] == "inactive"
    assert admin.get("/api/reviewers", params={"status": "inactive"}).json()[0]["id"] == rid


def test_interview_crud(admin):
    body = {"interview_code": "I-1", "reviewer_id": 1, "candidate_ref": "C1", "job_role": "Python"}
    r = admin.post("/api/interviews", json=body)
    assert r.status_code == 201
    iid = r.json()["id"]
    assert admin.post("/api/interviews", json=body).status_code == 409
    assert admin.put(f"/api/interviews/{iid}", json={"notes": "hi"}).json()["notes"] == "hi"
    assert admin.put(f"/api/interviews/{iid}", json={"archived": True}).json()["archived"] is True
    assert admin.get("/api/interviews").json() == []
    assert len(admin.get("/api/interviews", params={"archived": True}).json()) == 1
    assert admin.post("/api/interviews", json={**body, "interview_code": "I-2", "reviewer_id": 99}).status_code == 422


# ---------- upload validation ----------
def test_upload_rejects_bad_extension(admin):
    assert upload(admin, name="a.exe").status_code == 415


def test_upload_rejects_non_video_content(admin):
    assert upload(admin, content=b"this is not a video at all").status_code == 415


def test_upload_size_limit(admin, monkeypatch):
    monkeypatch.setattr(settings, "max_upload_mb", 0)
    assert upload(admin).status_code == 413
    assert os.listdir(settings.temp_dir) == []  # temp cleaned


def test_missing_api_key_gives_clear_message(admin):
    FakeProvider.configured = False
    r = upload(admin)
    assert r.status_code == 503 and "GEMINI_API_KEY" in r.json()["detail"]


# ---------- full pipeline ----------
def test_full_pipeline_and_cleanup(admin):
    r = upload(admin)
    assert r.status_code == 201, r.text
    rid = r.json()["id"]
    d = admin.get(f"/api/recordings/{rid}").json()
    assert d["status"] == "completed"
    assert len(d["segments"]) == len(SEGMENTS)
    ev = d["evaluation"]
    assert ev["final_normalized_score"] == 80.0  # 4/5 on every category
    assert len(ev["categories"]) == 7 and sum(c["max_score"] for c in ev["categories"]) == 100
    assert all(c["evidence"] and c["evidence"][0]["verified"] for c in ev["categories"])
    assert {s["role"] for s in d["speakers"]} == {"reviewer", "candidate"}
    # video is never kept
    assert os.listdir(settings.temp_dir) == []


def test_duplicate_processing_blocked(admin):
    assert upload(admin).status_code == 201
    assert upload(admin).status_code == 409  # same interview
    assert upload(admin, code="INT-2").status_code == 409  # same file hash


def test_uncertain_speakers_require_confirmation_before_evaluation(admin):
    FakeProvider.role_conf = 0.5
    rid = upload(admin).json()["id"]
    d = admin.get(f"/api/recordings/{rid}").json()
    assert d["status"] == "needs_human_review" and d["evaluation"] is None
    assert admin.post(f"/api/recordings/{rid}/evaluate").status_code == 409
    assert admin.post(f"/api/recordings/{rid}/identify-speakers",
                      json={"mapping": {"Speaker 1": "candidate", "Speaker 2": "candidate"}}).status_code == 422
    r = admin.post(f"/api/recordings/{rid}/identify-speakers",
                   json={"mapping": {"Speaker 1": "reviewer", "Speaker 2": "candidate"}})
    assert r.status_code == 200
    d = admin.get(f"/api/recordings/{rid}").json()
    assert d["evaluation"]["final_normalized_score"] == 80.0


def test_hallucinated_evidence_is_rejected(admin):
    FakeProvider.bad_evidence = True
    rid = upload(admin).json()["id"]
    d = admin.get(f"/api/recordings/{rid}").json()
    cat = d["evaluation"]["categories"][0]
    assert cat["assessable"] is False and cat["score"] is None  # Not Assessable, not zero
    assert d["evaluation"]["needs_human_review"] is True
    assert d["status"] == "needs_human_review"
    # normalized over the remaining 80 points
    assert d["evaluation"]["final_normalized_score"] == 80.0
    assert d["evaluation"]["coverage"] == 0.8


def test_human_override_recomputes(admin):
    rid = upload(admin).json()["id"]
    r = admin.put(f"/api/recordings/{rid}/review", json={
        "overrides": [{"key": "question_quality", "human_score": 5, "override_reason": "excellent"}],
        "human_notes": "checked"})
    assert r.status_code == 200
    ev = r.json()["evaluation"]
    assert ev["ai_normalized_score"] == 80.0 and ev["final_normalized_score"] == 84.0
    assert ev["review_status"] == "reviewed"
    bad = admin.put(f"/api/recordings/{rid}/review", json={"overrides": [{"key": "structure", "human_score": 1}]})
    assert bad.status_code == 422  # reason required


# ---------- link import ----------
def _link_body(url):
    return {"reviewer_id": 1, "interview_code": "L-1", "candidate_ref": "C", "job_role": "Py", "url": url}


def test_link_rejects_bad_hosts(admin):
    for u in ["http://connect.brototype.com/v1/share/x/play", "https://evil.com/v1/share/x/play",
              "https://localhost/x", "https://user:pw@connect.brototype.com/x", "ftp://connect.brototype.com/x"]:
        assert admin.post("/api/recordings/import-link", json=_link_body(u)).status_code == 422, u


def test_link_protected_page_falls_back_to_upload(admin, monkeypatch):
    import httpx
    from app.services import url_safety
    monkeypatch.setattr(url_safety, "_check_ip", lambda h: None)
    real = url_safety.probe
    transport = httpx.MockTransport(lambda req: httpx.Response(200, headers={"content-type": "text/html"}, text="<html/>"))
    monkeypatch.setattr("app.api.recordings.probe", lambda u: real(u, transport=transport))
    r = admin.post("/api/recordings/import-link",
                   json=_link_body("https://connect.brototype.com/v1/share/abc/play"))
    assert r.status_code == 201
    d = r.json()
    assert d["status"] == "needs_upload" and d["needs_upload"] is True
    assert "upload the video file here" in d["status_message"]
    # manual upload for the same interview replaces the placeholder
    assert upload(admin, code="L-1").status_code == 201


def test_ssrf_private_ip_blocked(monkeypatch):
    import socket
    from app.services import url_safety
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **k: [(2, 1, 6, "", ("127.0.0.1", 443))])
    try:
        url_safety.validate_url("https://connect.brototype.com/x")
        assert False, "should block"
    except url_safety.UnsafeURL:
        pass


def test_probe_detects_media_and_blocks_redirect_to_other_host(monkeypatch):
    import httpx
    from app.services import url_safety
    monkeypatch.setattr(url_safety, "_check_ip", lambda h: None)
    ok = httpx.MockTransport(lambda req: httpx.Response(206, headers={"content-type": "video/mp4"}))
    assert url_safety.probe("https://connect.brototype.com/a.mp4", transport=ok).kind == "media"
    redir = httpx.MockTransport(lambda req: httpx.Response(302, headers={"location": "https://169.254.169.254/x"}))
    assert url_safety.probe("https://connect.brototype.com/a", transport=redir).kind == "error"


# ---------- scoring / evidence ----------
def test_scoring_formula():
    t = totals([(5, 20), (4, 20), (3, 15), (None, 15), (5, 10), (5, 10), (4, 10)])
    assert t["raw"] == 20 + 16 + 9 + 10 + 10 + 8  # 73
    assert t["normalized"] == round(73 / 85 * 100, 1)
    assert t["coverage"] == 0.85
    assert totals([(None, 20)])["normalized"] is None  # never auto-zero


def test_verify_quote():
    assert verify_quote(SEGMENTS, 30, "Can you explain Python decorators")
    assert not verify_quote(SEGMENTS, 30, "tell me about kubernetes operators")
    assert not verify_quote(SEGMENTS, 500, "Can you explain Python decorators")  # wrong time


# ---------- reports / analytics ----------
def test_reports_and_analytics(admin):
    assert admin.get("/api/analytics/overview").json()["kpis"]["total_interviews"] == 0
    rid = upload(admin).json()["id"]
    pdf = admin.get(f"/api/reports/{rid}/pdf")
    assert pdf.status_code == 200 and pdf.content[:4] == b"%PDF"
    xl = admin.get(f"/api/reports/{rid}/excel")
    assert xl.status_code == 200 and xl.content[:2] == b"PK"
    assert admin.get("/api/reports/export/excel").content[:2] == b"PK"
    k = admin.get("/api/analytics/overview").json()
    assert k["kpis"]["total_interviews"] == 1 and k["kpis"]["average_score"] == 80.0
    revs = admin.get("/api/analytics/reviewers").json()["reviewers"]
    assert revs[0]["sample_sufficient"] is False  # 1 < 5, no ranking
    prof = admin.get("/api/analytics/reviewers/1").json()
    assert prof["highest_score"] == 80.0 and len(prof["history"]) == 1


def test_report_needs_evaluation(admin):
    FakeProvider.role_conf = 0.1
    rid = upload(admin).json()["id"]
    assert admin.get(f"/api/reports/{rid}/pdf").status_code == 409


def test_delete_recording_data(admin):
    rid = upload(admin).json()["id"]
    assert admin.delete(f"/api/recordings/{rid}").status_code == 200
    assert admin.get(f"/api/recordings/{rid}").status_code == 404


def test_upload_with_name_only_autocreates_reviewer(admin):
    r = admin.post("/api/recordings/upload", data={"reviewer_name": "New Person"},
                   files={"file": ("a.mp4", MP4, "video/mp4")})
    assert r.status_code == 201, r.text
    assert r.json()["reviewer_name"] == "New Person"
    r2 = admin.post("/api/recordings/upload", data={"reviewer_name": "new person"},
                    files={"file": ("b.mp4", MP4 + b"x", "video/mp4")})
    assert r2.status_code == 201
    assert len(admin.get("/api/reviewers").json()) == 2  # seed reviewer + one auto-created


def test_whisper_hf_provider_uses_cloud_api(monkeypatch, tmp_path):
    import httpx
    from app.ai.providers.whisper_hf import WhisperHFProvider
    monkeypatch.setattr(settings, "hf_token", "hf_test_token")
    audio = tmp_path / "a.mp3"
    audio.write_bytes(b"fake-audio")
    transport = httpx.MockTransport(lambda req: httpx.Response(200, json={
        "text": "Can you explain decorators?",
        "chunks": [{"timestamp": [0.0, 4.0], "text": "Can you explain decorators?"}],
    }))
    class StubLLM(FakeProvider):
        def generate_json(self, prompt, schema=None):
            return {"language": "english",
                    "segments": [{"start": 0.0, "end": 4.0, "speaker": "Speaker 1", "text": "Can you explain decorators?"}],
                    "speaker_roles": [{"label": "Speaker 1", "role": "reviewer", "confidence": 0.9, "reason": "asks"}]}
    out = WhisperHFProvider(llm=StubLLM(), transport=transport).transcribe(str(audio), "english")
    assert out["segments"][0]["speaker"] == "Speaker 1"
    assert out["speaker_roles"][0]["role"] == "reviewer"


def test_groq_whisper_provider_uses_cloud_api(monkeypatch, tmp_path):
    import httpx
    from app.ai.providers.groq_whisper import GroqWhisperProvider
    monkeypatch.setattr(settings, "groq_api_key", "gsk_test_token")
    audio = tmp_path / "a.mp3"
    audio.write_bytes(b"fake-audio")
    transport = httpx.MockTransport(lambda req: httpx.Response(200, json={
        "language": "english",
        "segments": [{"start": 0.0, "end": 4.0, "text": "Can you explain decorators?"}],
    }))
    class StubLLM(FakeProvider):
        def generate_json(self, prompt, schema=None):
            return {"language": "english",
                    "segments": [{"start": 0.0, "end": 4.0, "speaker": "Speaker 1", "text": "Can you explain decorators?"}],
                    "speaker_roles": [{"label": "Speaker 1", "role": "reviewer", "confidence": 0.9, "reason": "asks"}]}
    out = GroqWhisperProvider(llm=StubLLM(), transport=transport).transcribe(str(audio), "english")
    assert out["segments"][0]["speaker"] == "Speaker 1"
    assert out["speaker_roles"][0]["role"] == "reviewer"


def test_cohere_transcribe_provider_uses_cloud_api(monkeypatch, tmp_path):
    import httpx
    from app.ai.providers.cohere_transcribe import CohereTranscribeProvider
    monkeypatch.setattr(settings, "cohere_api_key", "co_test_token")
    audio = tmp_path / "a.mp3"
    audio.write_bytes(b"fake-audio")
    transport = httpx.MockTransport(lambda req: httpx.Response(200, json={
        "text": "Can you explain decorators?",
        "segments": [{"start": 0.0, "end": 4.0, "text": "Can you explain decorators?"}],
    }))
    class StubLLM(FakeProvider):
        def generate_json(self, prompt, schema=None):
            return {"language": "english",
                    "segments": [{"start": 0.0, "end": 4.0, "speaker": "Speaker 1", "text": "Can you explain decorators?"}],
                    "speaker_roles": [{"label": "Speaker 1", "role": "reviewer", "confidence": 0.9, "reason": "asks"}]}
    out = CohereTranscribeProvider(llm=StubLLM(), transport=transport).transcribe(str(audio), "english")
    assert out["segments"][0]["speaker"] == "Speaker 1"
    assert out["speaker_roles"][0]["role"] == "reviewer"


def test_delete_interview_removes_linked_recording(admin):
    rid = upload(admin, code="DEL-1").json()["id"]
    iid = admin.get(f"/api/recordings/{rid}").json()["interview_id"]
    assert admin.delete(f"/api/interviews/{iid}").status_code == 200
    assert admin.get(f"/api/interviews/{iid}").status_code == 404
    assert admin.get(f"/api/recordings/{rid}").status_code == 404

