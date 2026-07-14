"""Material routes — upload, list, detail, vectorize, delete."""

from fastapi import APIRouter, Depends, UploadFile, File, Form, Query
from fastapi.responses import FileResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.middleware.auth import get_current_user
from app.models.user import User
from app.schemas.common import success_response, paginated_response
from app.services.material_service import MaterialService

router = APIRouter(prefix="/courses/{course_id}/materials", tags=["资料"])


@router.post("", status_code=201)
async def upload_material(
    course_id: int,
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Upload a course material file (PDF/DOCX/PPTX/TXT/MD).

    The file is parsed, chunked, and saved. Call the vectorize endpoint
    separately to generate embeddings and store in ChromaDB.
    """
    result = await MaterialService(db).upload(
        course_id, current_user.id, file
    )
    return success_response(result, "资料上传成功", 201)


@router.get("")
async def list_materials(
    course_id: int,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """List materials for a course (paginated)."""
    items, total = await MaterialService(db).list_materials(
        course_id, current_user.id, page, page_size
    )
    return paginated_response(items, total, page, page_size)


# ── Material-specific routes (use /materials/{id} for singleton ops) ──

material_router = APIRouter(prefix="/materials", tags=["资料"])


@material_router.get("/{material_id}")
async def get_material(
    material_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get material detail including all text chunks."""
    result = await MaterialService(db).get_detail(material_id)
    return success_response(result)


@material_router.get("/{material_id}/preview")
async def preview_material(
    material_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Return an inline PDF preview, generating it lazily for legacy files."""
    path, filename = await MaterialService(db).get_preview_file(material_id, current_user.id)
    return FileResponse(path, media_type="application/pdf", filename=filename,
                        content_disposition_type="inline")


@material_router.get("/{material_id}/download")
async def download_material(
    material_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Return the original uploaded file."""
    path, filename, media_type = await MaterialService(db).get_original_file(material_id, current_user.id)
    return FileResponse(path, media_type=media_type, filename=filename)


@material_router.post("/{material_id}/vectorize")
async def vectorize_material(
    material_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Trigger embedding generation and ChromaDB storage for a material."""
    result = await MaterialService(db).vectorize(material_id)
    return success_response(result, "向量化完成")


@material_router.delete("/{material_id}")
async def delete_material(
    material_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Delete a material, its chunks, ChromaDB vectors, and the file on disk."""
    await MaterialService(db).delete(material_id)
    return success_response(None, "资料已删除")
