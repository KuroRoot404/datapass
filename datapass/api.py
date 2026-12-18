"""FastAPI service and web app.

    uvicorn datapass.api:app --reload --port 8765
    -> web app:        http://127.0.0.1:8765/
    -> API reference:  http://127.0.0.1:8765/docs

Demo mode (python scripts/run_demo.py) uses local-data/demo.db and enables POST /demo/reset.
"""
import asyncio
import os
from pathlib import Path
from typing import List, Optional, Union

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import db
from . import queries as Q
from .config import CONFIG, ROOT
from .content import get_content
from .service import SUS_QUESTIONS, Service

C = get_content()
WEB = ROOT / "web"


class NewLearner(BaseModel):
    name: str = Field(min_length=1, max_length=40)
    course: str = "Intro data science (Python)"
    target_level: int = Field(2, ge=1, le=4)
    minutes: int = Field(20, ge=5, le=120)


class Answer(BaseModel):
    item: Optional[str] = None
    answer: Union[int, float, str]
    hint: bool = False
    ctx: str = Field("train", pattern="^(train|review|check)$")


class Question(BaseModel):
    question: str = Field(min_length=1, max_length=500)
    pref_level: Optional[int] = Field(None, ge=1, le=4)
    learner: Optional[int] = None


class Explanation(BaseModel):
    task: str
    text: str = Field(min_length=1, max_length=2000)


class Rating(BaseModel):
    quality: int


class Preference(BaseModel):
    preference: str = Field(pattern="^(extractive|llm|equal)$")


class NudgeResponse(BaseModel):
    nudge: int
    response: str = Field(pattern="^(accepted|dismissed)$")


class GroupIn(BaseModel):
    name: str = Field(min_length=1, max_length=60)


class Join(BaseModel):
    learner: int
    consent: bool


class HelpIn(BaseModel):
    comp: str
    minutes: int = Field(15, ge=5, le=60)
    task: str = Field("", max_length=200)


class HelpAnswer(BaseModel):
    learner: int
    accept: bool


class Consent(BaseModel):
    agree: bool


class TestAnswers(BaseModel):
    answers: List[Union[int, float, str]]


class Sus(BaseModel):
    answers: List[int]
    satisfaction: int = Field(ge=1, le=5)


def create_app(db_file: Optional[Path] = None, demo: Optional[bool] = None) -> FastAPI:
    app = FastAPI(title="DataPass API", version="0.2.0")
    app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
                       allow_methods=["*"], allow_headers=["*"])
    con = db.connect(db_file)
    if con.execute("SELECT COUNT(*) FROM sections").fetchone()[0] == 0:
        db.load_content(con)
    S = Service(con)
    demo_mode = (os.environ.get("DATAPASS_DEMO") == "1") if demo is None else demo

    # All requests share one SQLite connection, and FastAPI runs them in
    # parallel threads. SQLite fails when two threads use one connection at
    # the same time, so API requests take turns.
    db_turn = asyncio.Lock()

    @app.middleware("http")
    async def one_request_at_a_time(request, call_next):
        if not request.url.path.startswith("/api"):
            return await call_next(request)
        async with db_turn:
            return await call_next(request)

    def need(lid: int):
        if not Q.get_learner(con, lid):
            raise HTTPException(404, "learner not found")

    @app.get("/api/health")
    def health():
        return {"ok": True, "sections": len(C.bank.SECTIONS), "items": len(C.bank.ITEMS), "demo": demo_mode,
                "today": db.today(),
                "llm_provider": os.environ.get("DATAPASS_LLM", CONFIG["llm"]["provider"])}

    # ---------------- content
    @app.get("/api/meta")
    def meta():
        return {"competencies": {k: v.model_dump() for k, v in C.bank.COMPS.items()}, "levels": C.bank.LEVELS,
                "sus_questions": SUS_QUESTIONS}

    @app.get("/api/sections")
    def sections(comp: Optional[str] = None, level: Optional[int] = None):
        return [section_view(s.id) for s in C.bank.SECTIONS
                if (not comp or s.comp == comp) and (not level or s.level == level)]

    def section_view(sid):
        s = C.sections[sid]
        return {**s.model_dump(), "misconceptions": [{"id": k, "label": m.label} for k, m in C.misconceptions.items()
                                                      if m.section == sid],
                "practice_item": first_item(sid, "practice"), "transfer_item": first_item(sid, "transfer")}

    def first_item(sid, role):
        found = C.items_for(sid, role)
        return found[0].id if found else None

    @app.get("/api/sections/{sid}")
    def section(sid: str):
        if sid not in C.sections:
            raise HTTPException(404, "section not found")
        return section_view(sid)

    @app.get("/api/items")
    def items(comp: Optional[str] = None, level: Optional[int] = None, role: Optional[str] = "practice"):
        return [Q.public_item(i.id) for i in C.bank.ITEMS
                if (not comp or C.comp_of(i.id) == comp) and (not level or C.level_of(i.id) == level)
                and (not role or i.role == role)]

    @app.get("/api/items/{iid}")
    def item(iid: str):
        if iid not in C.items:
            raise HTTPException(404, "item not found")
        return Q.public_item(iid)

    @app.get("/api/items/{iid}/hint")
    def hint(iid: str):
        it = C.items.get(iid)
        if not it or not it.hint:
            raise HTTPException(404, "no hint for this item")
        return {"hint": it.hint}

    @app.get("/api/tasks")
    def tasks():
        return [{k: v for k, v in t.model_dump().items() if k not in ("elements", "misconceptions")}
                | {"rubric": [e.label for e in t.elements]} for t in C.bank.TASKS]

    # ---------------- learners
    @app.get("/api/learners")
    def learners():
        return S.list_learners()

    @app.post("/api/learners")
    def new_learner(body: NewLearner):
        return S.create_learner(body.name, body.course, body.target_level, body.minutes)

    @app.get("/api/learners/{lid}")
    def learner(lid: int):
        need(lid)
        return Q.get_learner(con, lid)

    @app.get("/api/learners/{lid}/today")
    def today(lid: int):
        need(lid)
        return S.today(lid)

    @app.post("/api/learners/{lid}/nudge")
    def nudge(lid: int, body: NudgeResponse):
        need(lid)
        S.nudge_response(lid, body.nudge, body.response)
        return {"ok": True}

    @app.post("/api/learners/{lid}/answers")
    def answer(lid: int, body: Answer):
        need(lid)
        if body.item not in C.items:
            raise HTTPException(404, "item not found")
        return S.submit_answer(lid, body.item, body.answer, body.hint, body.ctx)

    @app.post("/api/learners/{lid}/diagnostic")
    def diag_start(lid: int):
        need(lid)
        return S.diagnostic_start(lid)

    @app.get("/api/learners/{lid}/diagnostic")
    def diag_get(lid: int):
        need(lid)
        return S.diagnostic_get(lid) or {"done": False, "competencies": None, "current_item": None, "started": False}

    @app.post("/api/learners/{lid}/diagnostic/answer")
    def diag_answer(lid: int, body: Answer):
        need(lid)
        try:
            return S.diagnostic_answer(lid, body.answer)
        except ValueError as e:
            raise HTTPException(409, str(e))

    @app.post("/api/learners/{lid}/explanations")
    def explanation(lid: int, body: Explanation):
        need(lid)
        if body.task not in C.tasks:
            raise HTTPException(404, "task not found")
        return S.submit_explanation(lid, body.task, body.text)

    @app.get("/api/learners/{lid}/explanations/{tid}")
    def explanation_history(lid: int, tid: str):
        need(lid)
        return S.explanation_history(lid, tid)

    @app.get("/api/learners/{lid}/reviews")
    def reviews(lid: int):
        need(lid)
        return {"due": S.due_reviews(lid), "upcoming": S.upcoming_reviews(lid), "today": db.today()}

    @app.post("/api/learners/{lid}/reviews/{sid}")
    def rate(lid: int, sid: str, body: Rating):
        need(lid)
        try:
            return S.rate_review(lid, sid, body.quality)
        except ValueError as e:
            raise HTTPException(422, str(e))

    @app.get("/api/learners/{lid}/path")
    def path(lid: int):
        need(lid)
        return S.path(lid)

    @app.get("/api/learners/{lid}/analytics")
    def analytics(lid: int):
        need(lid)
        return S.analytics(lid)

    @app.get("/api/learners/{lid}/events")
    def events(lid: int, limit: int = 30):
        need(lid)
        return S.events(lid, limit)

    @app.get("/api/agents")
    def agents(learner: Optional[int] = None):
        return S.agents_overview(learner)

    # ---------------- tutor
    @app.post("/api/tutor")
    def tutor(body: Question):
        return S.ask_tutor(body.learner, body.question, body.pref_level)

    @app.post("/api/tutor/{log_id}/llm")
    def tutor_llm(log_id: int):
        try:
            return S.ask_llm(log_id)
        except KeyError:
            raise HTTPException(404, "question not found")

    @app.post("/api/tutor/{log_id}/preference")
    def tutor_pref(log_id: int, body: Preference):
        S.tutor_preference(log_id, body.preference)
        return {"ok": True}

    # ---------------- peer help
    @app.get("/api/groups")
    def groups(learner: Optional[int] = None):
        return S.list_groups(learner)

    @app.post("/api/groups")
    def new_group(body: GroupIn):
        return S.create_group(body.name)

    @app.post("/api/groups/{gid}/join")
    def join(gid: int, body: Join):
        need(body.learner)
        S.join_group(gid, body.learner, body.consent)
        return {"ok": True}

    @app.get("/api/learners/{lid}/help")
    def help_list(lid: int):
        need(lid)
        return S.help_requests(lid)

    @app.post("/api/learners/{lid}/help")
    def help_request(lid: int, body: HelpIn):
        need(lid)
        if body.comp not in C.bank.COMPS:
            raise HTTPException(404, "competency not found")
        return S.request_help(lid, body.comp, body.minutes, body.task)

    @app.post("/api/help/{rid}/respond")
    def help_respond(rid: int, body: HelpAnswer):
        need(body.learner)
        return S.respond_help(body.learner, rid, body.accept)

    # ---------------- evaluation study
    @app.get("/api/learners/{lid}/study")
    def study(lid: int):
        need(lid)
        return S.study_status(lid)

    @app.post("/api/learners/{lid}/study/consent")
    def consent(lid: int, body: Consent):
        need(lid)
        return S.consent(lid, body.agree)

    @app.get("/api/study/forms/{test}")
    def form(test: str):
        if test not in ("pre", "post", "ret"):
            raise HTTPException(404, "unknown test")
        return S.study_form(test)

    @app.post("/api/learners/{lid}/study/{test}")
    def study_test(lid: int, test: str, body: TestAnswers):
        need(lid)
        if test not in ("pre", "post", "ret"):
            raise HTTPException(404, "unknown test")
        return S.submit_study_test(lid, test, body.answers)

    @app.post("/api/learners/{lid}/sus")
    def sus(lid: int, body: Sus):
        need(lid)
        try:
            return S.submit_sus(lid, body.answers, body.satisfaction)
        except ValueError as e:
            raise HTTPException(422, str(e))

    @app.get("/api/learners/{lid}/export")
    def export(lid: int):
        need(lid)
        return S.aggregated_export(lid)

    # ---------------- demo
    @app.post("/api/demo/reset")
    def demo_reset():
        if not demo_mode:
            raise HTTPException(403, "reset is only available in demo mode")
        from .demo import seed_demo
        return seed_demo(con)

    # ---------------- web app
    if WEB.exists():
        app.mount("/app", StaticFiles(directory=WEB, html=True), name="web")

        @app.get("/", include_in_schema=False)
        def root():
            return RedirectResponse("/app/")

    return app


app = create_app()
