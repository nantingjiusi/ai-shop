# Tasks

- [ ] Task 1: Create database module and schema
  - [ ] SubTask 1.1: Create `database.py` module with SQLite connection management
  - [ ] SubTask 1.2: Define database schema (config, tasks, processed_tasks tables)
  - [ ] SubTask 1.3: Create table initialization function
  - [ ] SubTask 1.4: Add connection pooling for thread safety

- [ ] Task 2: Implement data migration from JSON to SQLite
  - [ ] SubTask 2.1: Create migration detection logic (check `.migrated` file)
  - [ ] SubTask 2.2: Implement config.json migration to database
  - [ ] SubTask 2.3: Implement task queue JSON migration
  - [ ] SubTask 2.4: Implement processed tasks JSON migration
  - [ ] SubTask 2.5: Create `.migrated` marker file after successful migration
  - [ ] SubTask 2.6: Add rollback functionality (export database to JSON)

- [ ] Task 3: Refactor ConfigManager to use database
  - [ ] SubTask 3.1: Modify `config_manager.py` to use SQLite instead of JSON
  - [ ] SubTask 3.2: Maintain backward compatible API (get/set methods)
  - [ ] SubTask 3.3: Add transaction support for batch updates
  - [ ] SubTask 3.4: Test configuration persistence across restarts

- [ ] Task 4: Refactor TaskQueue to use database
  - [ ] SubTask 4.1: Modify `task_queue/__init__.py` to use SQLite
  - [ ] SubTask 4.2: Implement CRUD operations for tasks table
  - [ ] SubTask 4.3: Update task status management (pending/processing/completed/failed)
  - [ ] SubTask 4.4: Implement automatic reset of processing tasks on startup
  - [ ] SubTask 4.5: Add database transaction support for atomic operations
  - [ ] SubTask 4.6: Test concurrent task operations

- [ ] Task 5: Update API endpoints
  - [ ] SubTask 5.1: Verify `/api/config` endpoints work with new storage
  - [ ] SubTask 5.2: Verify `/api/task-queue/*` endpoints work with new storage
  - [ ] SubTask 5.3: Add new endpoint `/api/database/export` for backup
  - [ ] SubTask 5.4: Add new endpoint `/api/database/stats` for database statistics

- [ ] Task 6: Testing and validation
  - [ ] SubTask 6.1: Test fresh installation (no existing JSON files)
  - [ ] SubTask 6.2: Test migration from existing JSON files
  - [ ] SubTask 6.3: Test concurrent task queue operations
  - [ ] SubTask 6.4: Test system restart recovery
  - [ ] SubTask 6.5: Test configuration persistence
  - [ ] SubTask 6.6: Performance comparison (JSON vs SQLite)

- [ ] Task 7: Documentation
  - [ ] SubTask 7.1: Update README with database information
  - [ ] SubTask 7.2: Document migration process
  - [ ] SubTask 7.3: Document backup/restore procedures
  - [ ] SubTask 7.4: Update API documentation

# Task Dependencies

- Task 2 depends on Task 1 (need database schema first)
- Task 3 depends on Task 1 and Task 2 (need database and migration)
- Task 4 depends on Task 1 and Task 2 (need database and migration)
- Task 5 depends on Task 3 and Task 4 (need refactored managers)
- Task 6 depends on Task 5 (need complete implementation)
- Task 7 depends on Task 6 (need testing complete)

# Parallelizable Work

- Task 1 can be done independently
- Task 3 and Task 4 can be done in parallel after Task 2
- SubTask 6.x tests can be parallelized
