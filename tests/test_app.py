"""The whole server, with the AI replaced by a fake."""
import io
import time
from concurrent.futures import ThreadPoolExecutor

from docx import Document
from fastapi.testclient import TestClient

from app import agent, ai, db, jobs
from app.main import app
from tests.conftest import HEADERS, person


def add(client, text, kind="work"):
    return client.post("/api/facts", json={"kind": kind, "text": text}).json()["id"]


def test_everything_private_needs_sign_in():
    nobody = TestClient(app, headers=HEADERS)
    for path in ("me", "facts", "chat", "jobs"):
        assert nobody.get(f"/api/{path}").status_code == 401
    assert nobody.post("/api/say", json={"words": "hello"}).status_code == 401


def test_requests_from_other_websites_are_refused(asha):
    assert asha.post("/api/agree", json={}, headers={"X-Career-App": ""}).status_code == 403


def test_ai_needs_the_privacy_note_first(fake):
    assert person(agree=False).post("/api/say", json={"words": "hello"}).status_code == 403


def test_wrong_passwords_are_limited(asha):
    stranger = TestClient(app, headers=HEADERS)
    body = {"email": "asha@example.com", "password": "wrong"}
    codes = [stranger.post("/api/signin", json=body).status_code for _ in range(9)]
    assert codes == [401] * 8 + [429]


def test_people_cannot_touch_each_others_data(asha):
    fact = add(asha, "Asha's private work")
    ravi = person("Ravi Nair", "ravi@example.com")
    assert ravi.get("/api/facts").json() == []
    assert ravi.put(f"/api/facts/{fact}", json={"kind": "work", "text": "x1"}).status_code == 404
    ravi.delete(f"/api/facts/{fact}")
    assert len(asha.get("/api/facts").json()) == 1


def test_deleting_an_account_removes_everything(asha):
    add(asha, "Something I did")
    assert asha.post("/api/account/delete", json={"password": "wrong"}).status_code == 400
    assert asha.post("/api/account/delete",
                     json={"password": "made-up-for-tests"}).status_code == 200
    with db.connect() as conn:
        for table in ("users", "profiles", "facts"):
            assert conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] == 0
    assert asha.get("/api/me").status_code == 401


def test_say_it_hides_contacts_and_flags_new_numbers(asha, fake):
    fake.answer = {"text": "Mail me at [EMAIL_1] by 5 PM.", "input_language": "English",
                   "missing": [], "promises": []}
    result = asha.post("/api/say", json={"words": "mail me at asha@example.com"}).json()
    assert "asha@example.com" not in fake.data
    assert result["text"] == "Mail me at asha@example.com by 5 PM."
    assert result["check_numbers"] == ["5"]


def test_meeting_warns_when_the_script_is_too_long(asha, fake):
    fake.answer = {"opening": "word " * 200, "points": ["b"], "closing": "c", "meaning": "m",
                   "questions": []}
    body = {"who": "My manager", "minutes": 1, "notes": "project update"}
    assert asha.post("/api/meeting", json=body).json()["too_long"] is True


def upload(client, text, **data):
    doc = Document()
    doc.add_paragraph(text)
    out = io.BytesIO()
    doc.save(out)
    return client.post("/api/resume/read", files={"file": ("cv.docx", out.getvalue())}, data=data)


def test_resume_facts_need_a_real_quote_and_confirmation(asha, fake):
    fake.answer = {"facts": [
        {"kind": "work", "text": "Built a chat app at Acme", "quote": "built a chat app at Acme"},
        {"kind": "work", "text": "Led 20 engineers", "quote": "led 20 engineers"}]}
    assert upload(asha, "Asha Rao. I built a chat app at Acme.").json() == \
        {"found": 1, "rejected": 1}
    assert "Asha Rao" not in fake.data
    me = asha.get("/api/me").json()
    assert (me["facts"], me["waiting"]) == (0, 1)
    asha.post("/api/facts/confirm", json={})
    assert asha.get("/api/me").json()["facts"] == 1


def test_bad_files_get_a_clear_answer(asha, fake):
    for name in ("cv.exe", "cv.pdf", "cv.docx"):
        reply = asha.post("/api/resume/read", files={"file": (name, b"not a real file")})
        assert reply.status_code == 400 and reply.json()["detail"]


def test_resume_drops_lines_the_record_does_not_support(asha, fake):
    one = add(asha, "Built a chat app at Acme")
    add(asha, "Python", "skill")
    fake.answer = {"headline": "Developer", "summary": "Built apps.", "missing": [], "bullets": [
        {"fact_ids": [one], "text": "Built a chat app at Acme"},
        {"fact_ids": [one], "text": "Built a chat app used by 5000 people"},
        {"fact_ids": [999], "text": "Won an award"}]}
    draft = asha.post("/api/resume/draft", json={}).json()
    assert [b["text"] for b in draft["bullets"]] == ["Built a chat app at Acme"]
    assert draft["removed"] == 2 and draft["skills"] == ["Python"]
    word = asha.post("/api/resume/word", json={k: draft[k] for k in (
        "headline", "summary", "skills", "education")} | {"bullets": [
            {"text": b["text"], "kind": b["kind"]} for b in draft["bullets"]]})
    text = "\n".join(p.text for p in Document(io.BytesIO(word.content)).paragraphs)
    assert "Built a chat app at Acme" in text and "Asha Rao" in text


AD = "We need strong Python skills. You have built APIs. Experience with Kubernetes. " * 4


def test_job_fit_rejects_fake_quotes_and_fake_proof(asha, fake):
    python = add(asha, "Python", "skill")
    base = {"importance": "must", "shown": "yes"}
    fake.answer = {"next_step": "Learn Kubernetes.", "needs": [
        base | {"need": "Python", "job_quote": "strong Python skills", "fact_id": python},
        base | {"need": "Kubernetes", "job_quote": "Experience with Kubernetes", "fact_id": 999},
        base | {"need": "Rust", "job_quote": "expert in Rust", "fact_id": python}]}
    fit = asha.post("/api/jobs/compare-text", json={"ad": AD}).json()
    assert [(n["need"], n["shown"]) for n in fit["needs"]] == [("Python", "yes"),
                                                              ("Kubernetes", "no")]
    assert fit["removed"] == 1


def put_job(job_id, title, place="Bengaluru, India", years=None):
    with db.connect() as conn:
        conn.execute("INSERT INTO jobs VALUES (?,?,?,?,?,?,?,?,?)",
                     (job_id, "Acme", title, place, "https://example.com", "Uses Python.",
                      years, db.now(), db.now()))


def test_job_list_follows_the_users_settings(asha):
    put_job("a", "AI Engineer")
    put_job("b", "Senior AI Engineer")
    put_job("c", "AI Engineer", "Berlin")
    put_job("d", "AI Engineer", years=8)
    put_job("e", "Chef")
    asha.post("/api/profile", json={"job_search": True, "job_roles": "ai engineer",
                                    "job_places": "India", "max_years": 2})
    assert [j["id"] for j in asha.get("/api/jobs").json()["jobs"]] == ["a"]
    asha.post("/api/jobs/mark", json={"job_id": "a", "status": "hidden"})
    assert asha.get("/api/jobs").json()["jobs"] == []


def test_one_broken_company_does_not_stop_the_rest(monkeypatch):
    def read(kind, token, company):
        if company != "Stripe":
            raise ValueError("broken")
        return [{"id": "greenhouse:stripe:1", "company": company, "title": "T", "location": "L",
                 "url": "https://example.com", "description": "D"}]
    monkeypatch.setattr(jobs, "_read_board", read)
    result = jobs.refresh()
    assert result["jobs"] == 1 and len(result["failed"]) == len(jobs.BOARDS) - 1


def test_chat_can_only_suggest_saving(asha, monkeypatch):
    def run(user_id, task, history, tools, max_rounds=5):
        assert "asha@example.com" not in str(history)
        tools["suggest_saving"][1](kind="work", fact="Finished the report")
        return "Well done."
    monkeypatch.setattr(agent.ai, "run_agent", run)
    reply = asha.post("/api/chat", json={"text": "I finished it, asha@example.com"}).json()
    assert reply["suggestions"] == [{"kind": "work", "text": "Finished the report"}]
    assert asha.get("/api/facts").json() == []
    assert len(asha.get("/api/chat").json()) == 2


def test_daily_ai_limit(asha, monkeypatch):
    monkeypatch.setattr(ai, "DAILY_LIMIT", 2)
    ai.count_call(1)
    ai.count_call(1)
    try:
        ai.count_call(1)
        raise AssertionError("the limit was ignored")
    except ai.AIProblem as problem:
        assert "limit" in str(problem)


def test_the_website_cannot_serve_private_files(asha):
    for path in ("/../../.env", "/..%2f..%2f.env", "/%2e%2e/%2e%2e/requirements.txt"):
        assert "fastapi" not in asha.get(path).text


def test_the_meaning_check_never_sees_the_original(asha, monkeypatch):
    seen = []

    def ask(user_id, task, data, shape, files=None, names=None):
        seen.append(data)
        return shape.model_validate({"text": "I need one more day.", "missing": [], "promises": [],
                                     "input_language": "Hindi", "meaning": "एक दिन और चाहिए"})

    monkeypatch.setattr(ai, "ask", ask)
    result = asha.post("/api/say", json={"words": "ORIGINAL WORDS"}).json()
    assert result["meaning"] == "एक दिन और चाहिए"
    assert "ORIGINAL WORDS" in seen[0] and "ORIGINAL WORDS" not in seen[1]


def test_phone_apps_sign_in_with_a_token_and_no_cookie():
    phone = TestClient(app, headers={"X-Career-App": "1", "X-Career-Phone": "1",
                                     "Origin": "capacitor://localhost"})
    made = phone.post("/api/signup", json={"name": "Asha", "email": "a@example.com",
                                           "password": "made-up-for-tests"})
    assert not made.cookies and phone.get("/api/me").status_code == 401
    token = made.json()["token"]
    ok = phone.get("/api/me", headers={"Authorization": f"Bearer {token}"})
    assert ok.status_code == 200
    assert ok.headers["access-control-allow-origin"] == "capacitor://localhost"
    assert phone.get("/api/me", headers={"Authorization": f"Bearer {token}x"}).status_code == 401


def test_only_the_phone_apps_may_call_from_elsewhere(asha):
    asked = {"Access-Control-Request-Method": "POST",
             "Access-Control-Request-Headers": "x-career-app"}
    for origin, allowed in (("https://localhost", True), ("https://evil.test", False)):
        got = asha.options("/api/signin", headers={"Origin": origin} | asked)
        assert ("access-control-allow-origin" in got.headers) == allowed
        assert "access-control-allow-credentials" not in got.headers


def join(code="", email="b@example.com", ip="1.1.1.1"):
    client = TestClient(app, headers=HEADERS | {"X-Real-IP": ip})
    return client.post("/api/signup", json={"name": "Binu", "email": email, "invite": code,
                                            "password": "made-up-for-tests"})


def go_online(monkeypatch):
    monkeypatch.setenv("RAILWAY_ENVIRONMENT_NAME", "production")
    monkeypatch.setenv("RAILWAY_VOLUME_MOUNT_PATH", "/store")
    monkeypatch.setenv("CAREER_INVITE_CODE", "Made-up-code")


def test_online_sign_up_needs_the_invite_code(monkeypatch):
    go_online(monkeypatch)
    assert join().status_code == join("wrong").status_code == 403
    assert join(" made-up-CODE ").status_code == 200
    assert TestClient(app).get("/api/health").json()["invite"] is True


def test_online_sign_up_stays_closed_until_it_is_safe(monkeypatch):
    for name in ("CAREER_INVITE_CODE", "CAREER_SESSION_SECRET", "RAILWAY_VOLUME_MOUNT_PATH"):
        go_online(monkeypatch)
        monkeypatch.setenv("CAREER_SESSION_SECRET", "made-up-for-tests-only")
        monkeypatch.delenv(name)
        assert join("made-up-code").status_code == 503


def test_one_persons_wrong_codes_do_not_lock_out_others(monkeypatch):
    go_online(monkeypatch)
    for _ in range(8):
        join("wrong", ip="1.1.1.1")
    assert join("made-up-code", ip="1.1.1.1").status_code == 429
    assert join("made-up-code", ip="2.2.2.2").status_code == 200


def test_first_questions_at_the_same_time_share_one_connection(monkeypatch):
    """A second client would close itself in the middle of its request."""
    made = []
    monkeypatch.setenv("GOOGLE_API_KEY", "made-up")
    monkeypatch.setattr(ai.genai, "Client",
                        lambda **_: (time.sleep(0.05), made.append(1), made)[2])
    ai._open_client.cache_clear()
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(lambda _: ai._client(), range(4)))
    ai._open_client.cache_clear()
    assert len(made) == 1
