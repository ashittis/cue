import uuid
from typing import List

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from db.database import get_db
from models.project import Project, ProjectVideo, ProjectBible, CreativeBrief

router = APIRouter(prefix="/projects", tags=["projects"])


class ProjectCreate(BaseModel):
    name: str
    pipeline_type: str = "B"
    video_count: int = 1
    archetype: str | None = None
    source_mode: str | None = None


class ProjectOut(BaseModel):
    id: uuid.UUID
    name: str
    pipeline_type: str
    status: str
    thumbnail_url: str | None
    video_count: int

    model_config = {"from_attributes": True}


@router.get("", response_model=List[ProjectOut])
async def list_projects(db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(Project).options(selectinload(Project.videos)).order_by(Project.created_at.desc())
    )
    projects = result.scalars().all()
    return [
        ProjectOut(
            id=p.id,
            name=p.name,
            pipeline_type=p.pipeline_type,
            status=p.status,
            thumbnail_url=p.thumbnail_url,
            video_count=len(p.videos),
        )
        for p in projects
    ]


@router.post("", response_model=ProjectOut, status_code=201)
async def create_project(body: ProjectCreate, db: AsyncSession = Depends(get_db)):
    project = Project(name=body.name, pipeline_type=body.pipeline_type)
    db.add(project)
    await db.flush()

    # Create video slots
    for i in range(body.video_count):
        video = ProjectVideo(
            project_id=project.id,
            position=i,
            title=f"Video {i + 1}" if body.video_count > 1 else "Video",
        )
        db.add(video)

    # Create bible
    bible = ProjectBible(project_id=project.id)
    db.add(bible)

    # Create the Creative Brief (Layer 0). Defaults source_mode from pipeline type.
    default_source = {"A": "generate", "C": "sequence"}.get(body.pipeline_type, "mine")
    brief = CreativeBrief(
        project_id=project.id,
        archetype=body.archetype or "brand_marketing",
        source_mode=body.source_mode or default_source,
    )
    db.add(brief)

    await db.commit()
    await db.refresh(project)

    return ProjectOut(
        id=project.id,
        name=project.name,
        pipeline_type=project.pipeline_type,
        status=project.status,
        thumbnail_url=project.thumbnail_url,
        video_count=body.video_count,
    )


@router.get("/{project_id}", response_model=ProjectOut)
async def get_project(project_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(Project).options(selectinload(Project.videos)).where(Project.id == project_id)
    )
    project = result.scalar_one_or_none()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    return ProjectOut(
        id=project.id,
        name=project.name,
        pipeline_type=project.pipeline_type,
        status=project.status,
        thumbnail_url=project.thumbnail_url,
        video_count=len(project.videos),
    )


@router.get("/{project_id}/detail")
async def get_project_detail(project_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(Project).options(selectinload(Project.videos)).where(Project.id == project_id)
    )
    project = result.scalar_one_or_none()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    return {
        "id": project.id,
        "name": project.name,
        "pipeline_type": project.pipeline_type,
        "status": project.status,
        "thumbnail_url": project.thumbnail_url,
        "videos": [
            {
                "id": v.id,
                "project_id": v.project_id,
                "title": v.title,
                "position": v.position,
                "status": v.status,
                "source_file_path": v.source_file_path,
                "preview_url": v.preview_url,
                "transcript": v.transcript,
                "segments": v.segments,
                "render_spec": v.render_spec,
                # Lets the studio open generated (cinematic) content in the Timeline
                # NLE once its EDL has been built at render time.
                "has_edl": v.edl is not None,
            }
            # Discovered Sequence clips (parent_video_id set) are not top-level
            # slots — they surface through the Sequence clip gallery, not here.
            for v in sorted(project.videos, key=lambda v: v.position)
            if v.parent_video_id is None
        ],
    }


@router.delete("/{project_id}", status_code=204)
async def delete_project(project_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Project).where(Project.id == project_id))
    project = result.scalar_one_or_none()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    await db.delete(project)
    await db.commit()
