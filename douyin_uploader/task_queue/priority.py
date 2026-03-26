from datetime import datetime, timedelta

from database import db


def prioritize_pending_task(task_id: str) -> bool:
    """Move a pending task to the front of the pending queue."""
    task = db.fetchone(
        "SELECT task_id, status FROM tasks WHERE task_id = ?",
        (task_id,),
    )
    if not task or task.get("status") != "pending":
        return False

    first_pending = db.fetchone(
        """
        SELECT task_id, created_at
        FROM tasks
        WHERE status = 'pending'
        ORDER BY created_at ASC, task_id ASC
        LIMIT 1
        """
    )
    if not first_pending:
        return False

    if first_pending.get("task_id") == task_id:
        return True

    first_created_at = first_pending.get("created_at")
    try:
        new_created_at = (
            datetime.fromisoformat(first_created_at) - timedelta(microseconds=1)
        ).isoformat()
    except Exception:
        new_created_at = datetime.now().isoformat()

    db.execute(
        "UPDATE tasks SET created_at = ? WHERE task_id = ?",
        (new_created_at, task_id),
    )
    return True
