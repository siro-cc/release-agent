from datetime import datetime, timezone
import json
import os
import sqlite3
from typing import Any


DB_PATH = os.getenv("AUDIT_DB_PATH", "data/audit.db")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _connect() -> sqlite3.Connection:
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row

    return conn


def init_db() -> None:
    with _connect() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS release_runs (
                run_id TEXT PRIMARY KEY,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                status TEXT NOT NULL,
                namespace TEXT NOT NULL,
                deployment TEXT NOT NULL,
                target_image TEXT NOT NULL,
                previous_image TEXT,
                requested_by TEXT,
                approved_by TEXT,
                executed_by TEXT,
                rollback_by TEXT,
                plan_json TEXT NOT NULL,
                final_message TEXT
            )            
            """
        )

        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS release_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                run_id TEXT NOT NULL,
                created_at TEXT NOT NULL,
                event_type TEXT NOT NULL,
                payload_json TEXT NOT NULL
            )            
            """
        )


def create_run(
    *,
    run_id: str,
    status: str,
    namespace: str,
    deployment: str,
    target_image: str,
    previous_image: str | None,
    requested_by: str,
    plan: dict[str, Any],
) -> dict[str, Any]:
    init_db()

    now = _now()

    with _connect() as conn:
        conn.execute(
            """
            INSERT INTO release_runs (
                run_id,
                created_at,
                updated_at,
                status,
                namespace,
                deployment,
                target_image,
                previous_image,
                requested_by,
                plan_json
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)            
            """,
            (
                run_id,
                now,
                now,
                status,
                namespace,
                deployment,
                target_image,
                previous_image,
                requested_by,
                json.dumps(plan, ensure_ascii=False),
            ),
        )

    append_event(
        run_id=run_id,
        event_type="run_created",
        payload={
            "status": status,
            "namespace": namespace,
            "deployment": deployment,
            "target_image": target_image,
            "previous_image": previous_image,
            "requested_by": requested_by,
        },
    )

    return get_run(run_id)


def get_run(run_id: str) -> dict[str, Any]:
    init_db()
    with _connect() as conn:
        row = conn.execute(
            "SELECT * FROM release_runs WHERE run_id=?",
            (run_id,),
        ).fetchone()

    if row is None:
        raise ValueError(f"release run not found:{run_id}")

    data = dict(row)
    data["plan"] = json.loads(data.pop("plan_json"))
    return data


def update_run(run_id: str, **fields: Any) -> dict[str, Any]:
    init_db()

    if not fields:
        return get_run(run_id)

    fields["updated_at"] = _now()

    columns = ", ".join([f"{key} = ?" for key in fields.keys()])
    values = list(fields.values())
    values.append(run_id)

    with _connect() as conn:
        conn.execute(
            f"UPDATE release_runs SET {columns} WHERE run_id = ?",
            values,
        )

    return get_run(run_id)


def append_event(
    *,
    run_id: str,
    event_type: str,
    payload: dict[str, Any],
) -> None:
    init_db()

    with _connect() as conn:
        conn.execute(
            """
            INSERT INTO release_events (
                run_id,
                created_at,
                event_type,
                payload_json
            )
            VALUES (?, ?, ?, ?)            
            """,
            (
                run_id,
                _now(),
                event_type,
                json.dumps(payload, ensure_ascii=False),
            ),
        )


def list_events(run_id: str) -> list[dict[str, Any]]:
    init_db()

    with _connect() as conn:
        rows = conn.execute(
            """
            SELECT created_at, event_type, payload_json
            FROM release_events
            WHERE run_id = ?
            ORDER BY id ASC            
            """,
            (run_id,),
        ).fetchall()

    events: list[dict[str, Any]] = []
    for row in rows:
        events.append(
            {
                "created_at": row["created_at"],
                "event_type": row["event_type"],
                "payload": json.loads(row["payload_json"]),
            }
        )

    return events
