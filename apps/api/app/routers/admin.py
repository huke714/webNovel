import uuid

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import get_current_user, require_trainer
from app.database import get_db
from app.models import ExampleFragment, ModelVersion, TrainingDataset, User
from app.services.training import TrainingService
from webnovel_shared.schemas import (
    ExampleFragmentCreate,
    ExampleFragmentOut,
    ModelTrainRequest,
    ModelVersionOut,
    TrainingExportRequest,
)

router = APIRouter(prefix="/admin", tags=["admin"])


@router.post("/examples", response_model=ExampleFragmentOut)
async def create_example(
    body: ExampleFragmentCreate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    svc = TrainingService(db)
    frag = await svc.create_fragment(body.model_dump())
    return _frag_out(frag)


@router.get("/examples", response_model=list[ExampleFragmentOut])
async def list_examples(db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    result = await db.execute(select(ExampleFragment).order_by(ExampleFragment.created_at.desc()).limit(100))
    return [_frag_out(f) for f in result.scalars().all()]


@router.post("/training/export")
async def export_training(
    body: TrainingExportRequest,
    user: User = Depends(require_trainer),
    db: AsyncSession = Depends(get_db),
):
    svc = TrainingService(db)
    dataset = await svc.export_jsonl(body.dataset_name, body.fragment_ids)
    return {"dataset_id": str(dataset.id), "file_path": dataset.file_path, "sample_count": dataset.sample_count}


class TrainJobResponse(BaseModel):
    task_id: str
    message: str


@router.post("/models/train", response_model=TrainJobResponse)
async def train_model(
    body: ModelTrainRequest,
    user: User = Depends(require_trainer),
    db: AsyncSession = Depends(get_db),
):
    try:
        from celery import Celery
        import os

        broker = os.getenv("CELERY_BROKER_URL", "redis://localhost:6379/0")
        celery_client = Celery("webnovel", broker=broker)
        task = celery_client.send_task(
            "run_lora_training",
            args=[
                str(body.dataset_id),
                body.base_model,
                body.method,
                str(body.book_id) if body.book_id else None,
            ],
        )
        return TrainJobResponse(task_id=task.id, message="Training job queued")
    except Exception as e:
        return TrainJobResponse(task_id="local-stub", message=f"Queue unavailable: {e}")


@router.get("/models/versions", response_model=list[ModelVersionOut])
async def list_model_versions(db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    result = await db.execute(select(ModelVersion).order_by(ModelVersion.created_at.desc()))
    return [
        ModelVersionOut(
            id=m.id,
            name=m.name,
            base_model=m.base_model,
            adapter_path=m.adapter_path,
            method=m.method,
            book_id=m.book_id,
            is_active=m.is_active,
            created_at=m.created_at,
        )
        for m in result.scalars().all()
    ]


def _frag_out(f: ExampleFragment) -> ExampleFragmentOut:
    return ExampleFragmentOut(
        id=f.id,
        content=f.content,
        scene_tags=f.scene_tags or [],
        emotion_tags=f.emotion_tags or [],
        word_count=f.word_count,
        technique_annotation=f.technique_annotation,
        created_at=f.created_at,
    )
