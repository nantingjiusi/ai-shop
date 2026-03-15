# Checklist

## Database Schema

- [ ] Database file is created on first startup
- [ ] All tables are created with correct schema
- [ ] Table indexes are created for performance
- [ ] Connection pooling is implemented for thread safety

## Data Migration

- [ ] Migration detection works (checks `.migrated` file)
- [ ] Config migration from JSON to SQLite works
- [ ] Task queue migration from JSON to SQLite works
- [ ] Processed tasks migration from JSON to SQLite works
- [ ] `.migrated` marker file is created after successful migration
- [ ] Original JSON files are preserved as backup
- [ ] Rollback functionality works (export database to JSON)

## ConfigManager Refactor

- [ ] ConfigManager uses SQLite instead of JSON
- [ ] `get()` method works with database
- [ ] `set()` method works with database
- [ ] `save_config()` method works with database
- [ ] Backward compatible API is maintained
- [ ] Transaction support works for batch updates
- [ ] Configuration persists across restarts

## TaskQueue Refactor

- [ ] TaskQueue uses SQLite instead of JSON
- [ ] `add_task()` works with database
- [ ] `get_next_task()` works with database
- [ ] `mark_completed()` works with database
- [ ] `mark_failed()` works with database
- [ ] `remove_task()` works with database
- [ ] `get_all_tasks()` works with database
- [ ] `get_processed_tasks()` works with database
- [ ] `reset_processed_record()` works with database
- [ ] `clear_queue()` works with database
- [ ] Processing tasks are reset to pending on startup
- [ ] Concurrent operations work correctly

## API Endpoints

- [ ] `GET /api/config` works with database
- [ ] `POST /api/config` works with database
- [ ] `GET /api/config/price-strategy` works with database
- [ ] `POST /api/config/price-strategy` works with database
- [ ] `GET /api/config/douban` works with database
- [ ] `POST /api/config/douban` works with database
- [ ] `GET /api/task-queue/status` works with database
- [ ] `POST /api/task-queue/auto-upload` works with database
- [ ] `POST /api/task-queue/clear` works with database
- [ ] `POST /api/task-queue/reset-processed` works with database
- [ ] `GET /api/task-queue/processed-count` works with database
- [ ] `GET /api/task-queue/processed-tasks` works with database
- [ ] `POST /api/task-queue/remove-task` works with database
- [ ] `POST /api/task-queue/reset-processed-by-id` works with database
- [ ] `POST /api/task-queue/add-to-queue` works with database
- [ ] `POST /api/task-queue/start-worker` works with database
- [ ] `POST /api/task-queue/stop-worker` works with database
- [ ] `GET /api/database/export` (new) works
- [ ] `GET /api/database/stats` (new) works

## Testing

- [ ] Fresh installation test passes (no existing JSON)
- [ ] Migration test passes (with existing JSON)
- [ ] Concurrent operations test passes
- [ ] System restart recovery test passes
- [ ] Configuration persistence test passes
- [ ] Performance is acceptable (comparable or better than JSON)

## Documentation

- [ ] README is updated with database information
- [ ] Migration process is documented
- [ ] Backup/restore procedures are documented
- [ ] API documentation is updated
