"""Demo data: two teams, four demo users, three applications. Identities are DEMO ONLY."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Application, Team, User


def seed(db: Session) -> None:
    if db.scalar(select(Team).limit(1)):
        return
    pay = Team(name="payments", cost_center="cc-100", monthly_budget_usd=5000, request_cost_limit_usd=1000,
               increase_approval_threshold_usd=100, ai_daily_token_limit=100_000, ai_monthly_budget_usd=50)
    data = Team(name="data", cost_center="cc-200", monthly_budget_usd=2000, request_cost_limit_usd=500,
                increase_approval_threshold_usd=50, ai_daily_token_limit=100_000, ai_monthly_budget_usd=50)
    db.add_all([pay, data])
    db.flush()
    db.add_all([
        User(username="alice", display_name="Alice (developer, payments)", team_id=pay.id, role="developer"),
        User(username="bob", display_name="Bob (approver, payments)", team_id=pay.id, role="approver"),
        User(username="carol", display_name="Carol (developer, data)", team_id=data.id, role="developer"),
        User(username="dave", display_name="Dave (approver, data)", team_id=data.id, role="approver"),
        Application(name="payments-api", team_id=pay.id),
        Application(name="ledger", team_id=pay.id),
        Application(name="etl-pipeline", team_id=data.id),
    ])
    db.commit()
