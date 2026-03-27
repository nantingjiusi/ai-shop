from typing import Dict, List, Any, Optional
from database import KnowledgeNoteDAO, KnowledgeCategoryDAO


class KnowledgeManager:
    """Business logic for knowledge base."""

    @staticmethod
    def list_notes(category: str = None, keyword: str = None) -> List[Dict[str, Any]]:
        """List all notes with optional filtering."""
        return KnowledgeNoteDAO.list_all(category=category, keyword=keyword)

    @staticmethod
    def get_note(note_id: int) -> Optional[Dict[str, Any]]:
        """Get a single note by ID."""
        return KnowledgeNoteDAO.get(note_id)

    @staticmethod
    def create_note(data: Dict[str, Any]) -> Dict[str, Any]:
        """Create a new note."""
        return KnowledgeNoteDAO.create(data)

    @staticmethod
    def update_note(note_id: int, data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Update an existing note."""
        return KnowledgeNoteDAO.update(note_id, data)

    @staticmethod
    def delete_note(note_id: int) -> bool:
        """Delete a note."""
        return KnowledgeNoteDAO.delete(note_id)

    @staticmethod
    def toggle_pin(note_id: int) -> Optional[Dict[str, Any]]:
        """Toggle pin status of a note."""
        return KnowledgeNoteDAO.toggle_pin(note_id)

    @staticmethod
    def export_note(note_id: int) -> Optional[Dict[str, Any]]:
        """Export a note as Markdown file content."""
        note = KnowledgeNoteDAO.get(note_id)
        if not note:
            return None
        lines = [
            f"# {note['title']}",
            "",
            f"**分类**: {note['category'] or '未分类'}",
            f"**标签**: {note['tags'] or '无'}",
            f"**创建时间**: {note['created_at']}",
            f"**更新时间**: {note['updated_at']}",
            "",
            "---",
            "",
            note['content'],
        ]
        return {
            'filename': f"{note['title']}.md",
            'content': '\n'.join(lines),
        }


class KnowledgeCategoryManager:
    """Business logic for knowledge categories."""

    @staticmethod
    def list_categories() -> List[Dict[str, Any]]:
        """List all categories."""
        return KnowledgeCategoryDAO.list_all()

    @staticmethod
    def create_category(data: Dict[str, Any]) -> Dict[str, Any]:
        """Create a new category."""
        return KnowledgeCategoryDAO.create(data)

    @staticmethod
    def update_category(category_id: int, data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Update an existing category."""
        return KnowledgeCategoryDAO.update(category_id, data)

    @staticmethod
    def delete_category(category_id: int) -> bool:
        """Delete a category."""
        return KnowledgeCategoryDAO.delete(category_id)


knowledge_manager = KnowledgeManager()
knowledge_category_manager = KnowledgeCategoryManager()
