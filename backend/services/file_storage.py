import os
import uuid
from fastapi import UploadFile
import aiofiles

from utils.config import settings


async def save_upload(file: UploadFile, subfolder: str = "") -> str:
    base = settings.UPLOAD_DIR
    dest_dir = os.path.join(base, subfolder) if subfolder else base
    os.makedirs(dest_dir, exist_ok=True)

    ext = os.path.splitext(file.filename or "file")[1] or ".bin"
    filename = f"{uuid.uuid4()}{ext}"
    dest_path = os.path.join(dest_dir, filename)

    async with aiofiles.open(dest_path, "wb") as f:
        content = await file.read()
        await f.write(content)

    # Return web-accessible relative path
    rel = dest_path.replace(base, "").lstrip("/\\").replace("\\", "/")
    return f"/uploads/{rel}"
