"""Training data factory, style bootstrap, export."""

from __future__ import annotations

import json
import uuid
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from webnovel_prompts import PromptTemplate, render_template
from webnovel_shared.constants import TaskType
from webnovel_model_router import ModelRouter

from app.models import ExampleFragment, StyleProfile, TrainingDataset, TrainingSample
from app.services.router_factory import get_model_router
from app.vector_store import get_vector_store
from app.config import get_settings


class TrainingService:
    def __init__(self, db: AsyncSession, router: ModelRouter | None = None):
        self.db = db
        settings = get_settings()
        self.router = router or get_model_router()
        self.vector = get_vector_store()
        self.output_dir = Path(settings.training_output_dir)

    async def create_fragment(self, data: dict, book_id: uuid.UUID | None = None) -> ExampleFragment:
        frag = ExampleFragment(
            content=data["content"],
            scene_tags=data.get("scene_tags", []),
            emotion_tags=data.get("emotion_tags", []),
            word_count=data.get("word_count") or len(data["content"]),
            technique_annotation=data.get("technique_annotation", ""),
            book_id=book_id,
        )
        self.db.add(frag)
        await self.db.flush()
        emb_id = await self.vector.upsert_example_fragment_async(
            str(frag.id),
            frag.content,
            frag.scene_tags,
            str(book_id) if book_id else None,
        )
        frag.embedding_id = emb_id
        return frag

    async def generate_training_sample(self, fragment_id: uuid.UUID) -> TrainingSample:
        result = await self.db.execute(
            select(ExampleFragment).where(ExampleFragment.id == fragment_id)
        )
        frag = result.scalar_one()
        prompt = render_template(
            PromptTemplate.TRAINING_DATA_GEN,
            fragment=frag.content,
            technique_annotation=frag.technique_annotation,
        )
        resp = await self.router.complete(
            TaskType.TRAINING_DATA_GEN,
            [{"role": "user", "content": prompt}],
            temperature=0.7,
            response_format={"type": "json_object"},
        )
        data = json.loads(resp.content)
        sample = TrainingSample(
            dataset_id=uuid.uuid4(),  # placeholder until dataset created
            fragment_id=fragment_id,
            instruction=data.get("instruction", ""),
            input_text=data.get("input", ""),
            output_text=data.get("output", frag.content),
            bad_output=data.get("bad_output", ""),
        )
        return sample

    async def export_jsonl(
        self,
        dataset_name: str,
        fragment_ids: list[uuid.UUID],
    ) -> TrainingDataset:
        samples: list[dict] = []
        for fid in fragment_ids:
            result = await self.db.execute(
                select(ExampleFragment).where(ExampleFragment.id == fid)
            )
            frag = result.scalar_one_or_none()
            if not frag:
                continue
            prompt = render_template(
                PromptTemplate.TRAINING_DATA_GEN,
                fragment=frag.content,
                technique_annotation=frag.technique_annotation,
            )
            try:
                resp = await self.router.complete(
                    TaskType.TRAINING_DATA_GEN,
                    [{"role": "user", "content": prompt}],
                    response_format={"type": "json_object"},
                )
                data = json.loads(resp.content)
            except Exception:
                data = {
                    "instruction": "根据设定续写网文章节，注重爽点与节奏。",
                    "input": "",
                    "output": frag.content,
                    "bad_output": frag.content[:100] + "（平淡流水账版本）",
                }
            samples.append(
                {
                    "instruction": data.get("instruction", ""),
                    "input": data.get("input", ""),
                    "output": data.get("output", frag.content),
                }
            )

        self.output_dir.mkdir(parents=True, exist_ok=True)
        file_path = self.output_dir / f"{dataset_name}.jsonl"
        with file_path.open("w", encoding="utf-8") as f:
            for s in samples:
                f.write(json.dumps(s, ensure_ascii=False) + "\n")

        dataset = TrainingDataset(
            name=dataset_name,
            format="llamafactory",
            file_path=str(file_path),
            sample_count=len(samples),
        )
        self.db.add(dataset)
        await self.db.flush()
        return dataset

    async def bootstrap_style(self, book_id: uuid.UUID, fragments: list[str]) -> StyleProfile:
        prompt = render_template(PromptTemplate.STYLE_EXTRACT, fragments=fragments)
        resp = await self.router.complete(
            TaskType.STYLE_EXTRACT,
            [{"role": "user", "content": prompt}],
            response_format={"type": "json_object"},
        )
        constraints = json.loads(resp.content)
        for i, frag in enumerate(fragments):
            ex = ExampleFragment(
                content=frag,
                scene_tags=["style_bootstrap"],
                technique_annotation=constraints.get("style_summary", ""),
                book_id=book_id,
                word_count=len(frag),
            )
            self.db.add(ex)
            await self.db.flush()
            await self.vector.upsert_example_fragment_async(
                str(ex.id), frag, ["style_bootstrap"], str(book_id)
            )

        result = await self.db.execute(select(StyleProfile).where(StyleProfile.book_id == book_id))
        profile = result.scalar_one_or_none()
        if profile:
            profile.constraints = constraints
        else:
            profile = StyleProfile(book_id=book_id, constraints=constraints)
            self.db.add(profile)
        await self.db.flush()
        return profile
