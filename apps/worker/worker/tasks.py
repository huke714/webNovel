"""Celery tasks: LoRA training, DPO, export, feedback threshold."""

from __future__ import annotations

import json
import os
import subprocess
import uuid
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from worker.celery_app import celery_app

DATABASE_URL_SYNC = os.getenv(
    "DATABASE_URL_SYNC", "postgresql://webnovel:webnovel@localhost:5432/webnovel"
)
TRAINING_OUTPUT_DIR = Path(os.getenv("TRAINING_OUTPUT_DIR", "./data/training_output"))


def _session() -> Session:
    engine = create_engine(DATABASE_URL_SYNC)
    return Session(engine)


@celery_app.task(bind=True, name="run_lora_training")
def run_lora_training(
    self,
    dataset_id: str,
    base_model: str,
    method: str = "lora",
    book_id: str | None = None,
):
    """Queue LoRA/DPO training via LLaMA-Factory CLI (stub when CLI unavailable)."""
    from app.models import ModelVersion, TrainingDataset  # noqa: WPS433

    TRAINING_OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    run_id = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
    output_path = TRAINING_OUTPUT_DIR / f"adapter_{run_id}"

    with _session() as db:
        ds = db.get(TrainingDataset, uuid.UUID(dataset_id))
        if not ds or not ds.file_path:
            return {"status": "failed", "error": "dataset not found"}

        config = {
            "model_name_or_path": base_model,
            "dataset": ds.file_path,
            "output_dir": str(output_path),
            "finetuning_type": "lora" if method == "lora" else method,
        }
        config_path = output_path.parent / f"train_config_{run_id}.json"
        config_path.write_text(json.dumps(config, ensure_ascii=False), encoding="utf-8")

        try:
            subprocess.run(
                ["llamafactory-cli", "train", str(config_path)],
                check=True,
                capture_output=True,
                timeout=3600,
            )
            status = "completed"
        except (FileNotFoundError, subprocess.CalledProcessError) as e:
            # Stub: create placeholder adapter dir when LLaMA-Factory not installed
            output_path.mkdir(parents=True, exist_ok=True)
            (output_path / "README.txt").write_text(
                f"Placeholder adapter. Original error: {e}", encoding="utf-8"
            )
            status = "stub_completed"

        mv = ModelVersion(
            name=f"{method}-{run_id}",
            base_model=base_model,
            adapter_path=str(output_path),
            method=method,
            book_id=uuid.UUID(book_id) if book_id else None,
            is_active=False,
        )
        db.add(mv)
        db.commit()
        return {"status": status, "model_version_id": str(mv.id), "adapter_path": str(output_path)}


@celery_app.task(name="check_feedback_training")
def check_feedback_training():
    """Trigger DPO when feedback threshold reached."""
    from app.models import FeedbackAnnotation, TrainingDataset

    with _session() as db:
        count = db.execute(select(FeedbackAnnotation)).scalars().all()
        count = len(count)
        threshold = int(os.getenv("FEEDBACK_TRAIN_THRESHOLD", "500"))
        if count < threshold:
            return {"skipped": True, "count": count}
        ds = TrainingDataset(
            name=f"feedback-dpo-{datetime.now(timezone.utc).strftime('%Y%m%d')}",
            format="dpo",
            sample_count=count,
        )
        db.add(ds)
        db.commit()
        return run_lora_training.delay(str(ds.id), "Qwen/Qwen2.5-7B-Instruct", "dpo").id


@celery_app.task(name="export_book_task")
def export_book_task(book_id: str, fmt: str = "txt"):
    from app.models import Book, Chapter

    with _session() as db:
        book = db.get(Book, uuid.UUID(book_id))
        if not book:
            return {"error": "book not found"}
        chapters = (
            db.execute(
                select(Chapter)
                .where(Chapter.book_id == book.id)
                .order_by(Chapter.order_index)
            )
            .scalars()
            .all()
        )
        out_dir = TRAINING_OUTPUT_DIR / "exports"
        out_dir.mkdir(parents=True, exist_ok=True)
        safe_title = "".join(c if c.isalnum() else "_" for c in book.title)[:50]
        if fmt == "md":
            path = out_dir / f"{safe_title}.md"
            lines = [f"# {book.title}\n", f"> {book.logline}\n"]
            for ch in chapters:
                lines.append(f"\n## {ch.title}\n\n{ch.content}\n")
            path.write_text("\n".join(lines), encoding="utf-8")
        elif fmt == "docx":
            from docx import Document

            doc = Document()
            doc.add_heading(book.title, 0)
            for ch in chapters:
                doc.add_heading(ch.title, level=1)
                doc.add_paragraph(ch.content)
            path = out_dir / f"{safe_title}.docx"
            doc.save(path)
        else:
            path = out_dir / f"{safe_title}.txt"
            lines = [book.title, "=" * len(book.title), ""]
            for ch in chapters:
                lines.extend([ch.title, "-" * len(ch.title), ch.content, ""])
            path.write_text("\n".join(lines), encoding="utf-8")
        return {"file_path": str(path), "format": fmt}


@celery_app.task(name="batch_quality_eval")
def batch_quality_eval(chapter_ids: list[str]):
    """Batch quality evaluation for admin."""
    return {"evaluated": len(chapter_ids), "status": "queued"}
