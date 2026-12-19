from typing import Dict, List
from sqlalchemy.orm import Session
from app.models.entities import AgentRun, ApprovalRequest, TaskItem
from app.research.service import run_deep_research
from app.services.llm_providers import generate_complete

SPECIALIZED_AGENTS: List[Dict] = [
    {"id": "research", "name": "Research Agent", "description": "Web search, source verification, deep research reports & citations.", "requires_approval": False},
    {"id": "coding", "name": "Coding Agent", "description": "Inspects projects, scaffolds apps, generates & debugs multi-file code.", "requires_approval": False},
    {"id": "data_analyst", "name": "Data Analyst Agent", "description": "Cleans CSV/Excel datasets, runs statistical scripts & builds charts.", "requires_approval": False},
    {"id": "writing", "name": "Writing Agent", "description": "Drafts docs, articles, reports, summaries, and multilingual emails.", "requires_approval": False},
    {"id": "browser", "name": "Browser Agent", "description": "Prepares safe browser navigation/actions with user confirmation before changes.", "requires_approval": True},
    {"id": "personal_assistant", "name": "Personal Assistant Agent", "description": "Daily planning, reminders, priority triage, and memory-aware assistance.", "requires_approval": False},
    {"id": "file_management", "name": "File Management Agent", "description": "Organizes folders & files with confirmation before deletions.", "requires_approval": True},
    {"id": "calendar", "name": "Calendar Agent", "description": "Schedules events, checks conflicts, and prepares meeting briefs.", "requires_approval": False},
    {"id": "automation", "name": "Automation Agent", "description": "Orchestrates multi-step workflows across JARVIS modules.", "requires_approval": True},
    {"id": "image_generation", "name": "Image Generation Agent", "description": "Designs prompts and invokes configured image providers.", "requires_approval": False},
]

SENSITIVE_KEYWORDS = ("send email", "delete", "remove file", "create repo", "github repo", "deploy", "publish", "payment", "buy ")


def route_objective_to_agents(objective: str) -> List[str]:
    low = objective.lower()
    selected: List[str] = []
    if any(k in low for k in ("research", "search", "latest", "news", "compare", "sources")):
        selected.append("research")
    if any(k in low for k in ("code", "website", "app", "react", "python", "debug", "bug", "api", "build")):
        selected.append("coding")
    if any(k in low for k in ("csv", "excel", "dataset", "chart", "analyze data", "statistics")):
        selected.append("data_analyst")
    if any(k in low for k in ("email", "write", "article", "blog", "draft", "essay", "summary")):
        selected.append("writing")
    if any(k in low for k in ("browser", "github", "open site", "fill form", "navigate")):
        selected.append("browser")
    if any(k in low for k in ("file", "folder", "downloads", "rename", "organize", "delete")):
        selected.append("file_management")
    if any(k in low for k in ("calendar", "meeting", "schedule", "remind")):
        selected.append("calendar")
    if any(k in low for k in ("image", "poster", "logo", "illustration", "draw")):
        selected.append("image_generation")
    if any(k in low for k in ("automate", "workflow", "every day", "pipeline")):
        selected.append("automation")
    if not selected:
        selected.append("personal_assistant")
    return selected[:3]


async def run_orchestrator(
    db: Session,
    user_id: str,
    objective: str,
    requested_agent: str = "auto",
    provider: str = "",
    model: str = "",
) -> AgentRun:
    agents = route_objective_to_agents(objective) if requested_agent == "auto" else [requested_agent]
    run = AgentRun(
        user_id=user_id,
        agent_type=",".join(agents),
        objective=objective,
        status="running",
        steps=[{"agent": "orchestrator", "status": "ok", "detail": f"Routed objective to: {', '.join(agents)}"}],
    )
    db.add(run)
    db.commit()
    db.refresh(run)

    steps = list(run.steps or [])
    low = objective.lower()

    # Safety gate for external or sensitive actions
    if any(k in low for k in SENSITIVE_KEYWORDS):
        approval = ApprovalRequest(
            user_id=user_id,
            action_type="sensitive_agent_action",
            title=f"Approve agent action: {objective[:90]}",
            details={"objective": objective, "agents": agents, "agent_run_id": run.id},
            status="pending",
        )
        db.add(approval)
        steps.append(
            {
                "agent": "security_gate",
                "status": "awaiting_approval",
                "detail": "Sensitive or external action detected. Paused pending explicit user confirmation.",
            }
        )
        run.steps = steps
        run.status = "awaiting_approval"
        run.result = (
            "Paused before executing an external or sensitive action. "
            "Review and approve/reject it in Security → Pending Approvals before JARVIS proceeds."
        )
        db.commit()
        db.refresh(run)
        return run

    outputs: List[str] = []
    for ag in agents:
        if ag == "research":
            try:
                res = await run_deep_research(db, user_id, objective, mode="quick", provider=provider, model=model)
                steps.append({"agent": ag, "status": "ok", "detail": f"Collected {len(res['sources'])} verified web sources via {res['search_engine']}."})
                outputs.append(res["report_markdown"])
            except Exception as exc:
                steps.append({"agent": ag, "status": "error", "detail": str(exc)})
                outputs.append(f"Research Agent error: {exc}")
        elif ag == "personal_assistant":
            pending_tasks = db.query(TaskItem).filter(TaskItem.user_id == user_id, TaskItem.completed == False).limit(5).all()  # noqa: E712
            task_ctx = "\n".join(f"- {t.title} ({t.due_time or 'no time'})" for t in pending_tasks) or "No pending tasks."
            resp = await generate_complete(
                db,
                user_id,
                provider or None,
                model or None,
                [
                    {"role": "system", "content": "You are the JARVIS Personal Assistant Agent. Create clear, actionable steps."},
                    {"role": "user", "content": f"Objective: {objective}\n\nOpen tasks:\n{task_ctx}"},
                ],
            )
            status = "ok" if resp["content"] else "error"
            steps.append({"agent": ag, "status": status, "detail": f"Processed via {resp['provider'] or 'unconfigured'}" if resp["content"] else resp["error"]})
            outputs.append(resp["content"] or resp["error"])
        else:
            agent_meta = next((a for a in SPECIALIZED_AGENTS if a["id"] == ag), {"name": ag, "description": ""})
            resp = await generate_complete(
                db,
                user_id,
                provider or None,
                model or None,
                [
                    {"role": "system", "content": f"You are JARVIS {agent_meta['name']}. Role: {agent_meta['description']}. Return a concrete plan and deliverable. Never claim external actions ran unless confirmed."},
                    {"role": "user", "content": objective},
                ],
            )
            status = "ok" if resp["content"] else "error"
            steps.append({"agent": ag, "status": status, "detail": f"Completed via {resp['provider']}/{resp['model']}" if resp["content"] else resp["error"]})
            outputs.append(resp["content"] or resp["error"])

    has_ok = any(s["status"] == "ok" for s in steps[1:])
    run.steps = steps
    run.result = "\n\n---\n\n".join(outputs)
    run.status = "completed" if has_ok else "failed"
    db.commit()
    db.refresh(run)
    return run
