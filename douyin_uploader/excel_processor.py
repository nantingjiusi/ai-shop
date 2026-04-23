import json
import os
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from config_manager import config_manager

try:
    import openpyxl
except ImportError:
    openpyxl = None


class ExcelProcessor:
    def __init__(self):
        self.upload_dir = Path("uploads/excel")
        self.upload_dir.mkdir(parents=True, exist_ok=True)

    def save_upload(self, file_content: bytes, original_filename: str) -> str:
        file_id = str(uuid.uuid4())[:8]
        ext = Path(original_filename).suffix or ".xlsx"
        saved_path = self.upload_dir / f"{file_id}{ext}"
        with open(saved_path, "wb") as f:
            f.write(file_content)
        return str(saved_path)

    def read_excel(self, file_path: str, header_row: int = 1) -> Tuple[List[str], List[Dict[str, Any]]]:
        if not openpyxl:
            raise ImportError("openpyxl is not installed")

        wb = openpyxl.load_workbook(file_path, data_only=True)
        ws = wb.active

        max_row = ws.max_row
        max_col = ws.max_column

        if header_row < 1 or header_row > max_row:
            raise ValueError(f"header_row {header_row} is out of range (1-{max_row})")

        headers = []
        for col in range(1, max_col + 1):
            cell = ws.cell(row=header_row, column=col)
            val = cell.value
            headers.append(str(val) if val is not None else f"列{col}")

        data = []
        for row in range(header_row + 1, max_row + 1):
            row_data = {}
            has_value = False
            for col in range(1, max_col + 1):
                header = headers[col - 1]
                cell = ws.cell(row=row, column=col)
                val = cell.value
                row_data[header] = val
                if val is not None and str(val).strip():
                    has_value = True
            if has_value:
                data.append(row_data)

        wb.close()
        return headers, data

    def write_excel(
        self,
        file_path: str,
        data: List[Dict[str, Any]],
        headers: List[str],
        original_path: str,
        header_row: int = 1,
        title_column: str = "",
        update_rows: List[Dict[str, Any]] = None,
        existing_output_path: str = None,
    ) -> str:
        if not openpyxl:
            raise ImportError("openpyxl is not installed")

        import shutil
        file_id = str(uuid.uuid4())[:8]
        output_path = self.upload_dir / f"result_{file_id}.xlsx"

        if existing_output_path and Path(existing_output_path).exists():
            shutil.copy2(existing_output_path, output_path)
        else:
            shutil.copy2(original_path, output_path)

        wb = openpyxl.load_workbook(output_path)
        ws = wb.active

        header_to_col = {}
        for col_idx, header in enumerate(headers, 1):
            header_to_col[header] = col_idx

        data_start_row = header_row + 1

        rows_to_update = update_rows if update_rows is not None else []

        for row_update in rows_to_update:
            idx = row_update.get("index")
            if idx is None:
                continue
            actual_row = data_start_row + idx
            for header in headers:
                if header == title_column and title_column:
                    new_value = row_update.get(header, "")
                    if new_value:
                        ws.cell(row=actual_row, column=header_to_col[header]).value = new_value

        if not update_rows:
            for row_idx, row_data in enumerate(data):
                actual_row = data_start_row + row_idx
                for col_idx, header in enumerate(headers, 1):
                    cell = ws.cell(row=actual_row, column=col_idx)
                    if header == title_column and title_column:
                        cell.value = row_data.get(header, "")
                    else:
                        cell.value = row_data.get(header, "")

        wb.save(output_path)
        wb.close()
        return str(output_path)

    def process_data(
        self,
        data: List[Dict[str, Any]],
        prompt: str,
        title_column: str,
        data_columns: List[str],
        retry_indices: List[int] = None,
    ) -> Tuple[List[Dict[str, Any]], List[Dict[str, str]]]:
        import logging
        logger = logging.getLogger(__name__)

        from title_generator import DoubanTitleGenerator

        generator = DoubanTitleGenerator()
        results = []
        errors = []

        indices_to_process = retry_indices if retry_indices is not None else list(range(len(data)))
        logger.info(f"[Excel] process_data: {len(indices_to_process)} rows to process")

        for idx in indices_to_process:
            if idx >= len(data):
                continue
            row = data[idx]
            combined_texts = []
            for col in data_columns:
                val = row.get(col, "")
                if val is not None and str(val).strip():
                    combined_texts.append(str(val))

            if not combined_texts:
                errors.append({"row": idx + 1, "error": "No data in selected columns"})
                continue

            source_text = "\n".join(combined_texts)
            logger.info(f"[Excel] Processing row {idx}: source_text={source_text[:50]}...")

            try:
                new_title = generator.generate_title_simple(
                    source_text=source_text,
                    price=str(row.get("价格", "")),
                    sizes=[],
                    user_prompt=prompt,
                )
                logger.info(f"[Excel] Row {idx} generated title: {new_title}")
                results.append({"index": idx, title_column: new_title})
            except Exception as e:
                logger.error(f"[Excel] Row {idx} failed: {str(e)}")
                errors.append({"row": idx + 1, "error": str(e)})

        return results, errors


excel_processor = ExcelProcessor()
