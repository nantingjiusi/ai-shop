import sqlite3
from pathlib import Path
conn=sqlite3.connect(str(Path('douyin_uploader/data.db')))
conn.row_factory=sqlite3.Row
rows=conn.execute("SELECT task_id,error,created_at,completed_at FROM tasks WHERE status='failed' ORDER BY completed_at DESC LIMIT 20").fetchall()
for row in rows:
    err=(row['error'] or '').replace('\n',' ')[:160]
    print(f"{row['task_id']}\t{row['completed_at']}\t{err}")