"""Version snapshots in the existing SQLite database, with ownership and CAS."""
from datetime import datetime, timezone
from .models import ItineraryPlan
from .validation import validate_plan


class Conflict(ValueError):
    pass


def connection():
    from app.database import get_db
    db = get_db()
    db.executescript("""
    CREATE TABLE IF NOT EXISTS tripmind_plans (
      plan_id TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
      current_version INTEGER NOT NULL, created_at TEXT NOT NULL
    );
    CREATE INDEX IF NOT EXISTS idx_tripmind_owner ON tripmind_plans(user_id);
    CREATE TABLE IF NOT EXISTS tripmind_versions (
      plan_id TEXT NOT NULL REFERENCES tripmind_plans(plan_id) ON DELETE CASCADE,
      version INTEGER NOT NULL, payload TEXT NOT NULL, change_summary TEXT NOT NULL,
      created_at TEXT NOT NULL, PRIMARY KEY(plan_id, version)
    );
    """)
    return db


def checked(plan):
    report = validate_plan(plan)
    if not report.passed:
        raise ValueError("方案未通过硬规则校验，不能保存：" + "；".join(issue.message for issue in report.issues))
    plan.validation = report
    return plan


class Store:
    def create(self, user_id, plan):
        plan = checked(plan.model_copy(deep=True))
        plan.version = 1
        db = connection()
        try:
            with db:
                db.execute("INSERT INTO tripmind_plans VALUES (?,?,?,?)", (plan.plan_id, user_id, 1, plan.created_at.isoformat()))
                self._insert(db, plan)
        finally:
            db.close()
        return plan

    @staticmethod
    def _insert(db, plan):
        db.execute("INSERT INTO tripmind_versions VALUES (?,?,?,?,?)", (plan.plan_id, plan.version, plan.model_dump_json(), plan.change_summary, plan.created_at.isoformat()))

    def get(self, user_id, plan_id, version=None):
        db = connection()
        try:
            row = db.execute("SELECT current_version FROM tripmind_plans WHERE plan_id=? AND user_id=?", (plan_id, user_id)).fetchone()
            if not row: raise LookupError("行程不存在")
            row = db.execute("SELECT payload FROM tripmind_versions WHERE plan_id=? AND version=?", (plan_id, version or row["current_version"])).fetchone()
            if not row: raise LookupError("历史版本不存在")
            return ItineraryPlan.model_validate_json(row["payload"])
        finally:
            db.close()

    def list(self, user_id):
        db = connection()
        try:
            rows = db.execute("SELECT v.payload FROM tripmind_plans p JOIN tripmind_versions v ON p.plan_id=v.plan_id AND p.current_version=v.version WHERE p.user_id=? ORDER BY p.created_at DESC", (user_id,)).fetchall()
            result = []
            for row in rows:
                plan = ItineraryPlan.model_validate_json(row["payload"])
                result.append({"plan_id": plan.plan_id, "version": plan.version, "destination": plan.request.destination,
                               "start_date": str(plan.request.start_date), "end_date": str(plan.request.end_date), "estimated_max": str(plan.costs.estimated_max), "created_at": plan.created_at.isoformat()})
            return result
        finally:
            db.close()

    def versions(self, user_id, plan_id):
        self.get(user_id, plan_id)
        db = connection()
        try:
            return [dict(row) for row in db.execute("SELECT version,change_summary,created_at FROM tripmind_versions WHERE plan_id=? ORDER BY version DESC", (plan_id,)).fetchall()]
        finally:
            db.close()

    def revise(self, user_id, plan, expected_version):
        plan = checked(plan.model_copy(deep=True))
        db = connection()
        try:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT current_version FROM tripmind_plans WHERE plan_id=? AND user_id=?", (plan.plan_id, user_id)).fetchone()
            if not row: raise LookupError("行程不存在")
            if row["current_version"] != expected_version:
                raise Conflict("行程已有更新，请刷新后再修改")
            plan.version = expected_version + 1
            plan.created_at = datetime.now(timezone.utc)
            self._insert(db, plan)
            db.execute("UPDATE tripmind_plans SET current_version=? WHERE plan_id=?", (plan.version, plan.plan_id))
            db.commit()
            return plan
        except Exception:
            db.rollback(); raise
        finally:
            db.close()

    def restore(self, user_id, plan_id, expected_version, target_version):
        plan = self.get(user_id, plan_id, target_version)
        plan.change_summary = f"恢复历史版本{target_version}；来源仍为历史快照，天气和价格需重新核实"
        return self.revise(user_id, plan, expected_version)

    def delete(self, user_id, plan_id):
        db = connection()
        try:
            with db:
                cur = db.execute("DELETE FROM tripmind_plans WHERE plan_id=? AND user_id=?", (plan_id, user_id))
                if not cur.rowcount: raise LookupError("行程不存在")
        finally:
            db.close()
