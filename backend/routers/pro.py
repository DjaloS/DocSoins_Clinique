"""Espace professionnel : inscription d'un médecin (compte dormant jusqu'à validation admin)."""
import uuid
import asyncio
from datetime import datetime, timezone

from fastapi import APIRouter, Request, Response, HTTPException, UploadFile, File, Form, Depends
from pydantic import EmailStr, TypeAdapter, ValidationError

from database import db, serialize_user
from auth import hash_password, create_access_token, create_refresh_token, _set_auth_cookies, require_roles
from storage import put_object, get_object, APP_NAME
from password_policy import check_password
from bot_guard import verify_turnstile

router = APIRouter(prefix="/api/pro", tags=["pro"])
v1_router = APIRouter(prefix="/api/v1/auth", tags=["auth-v1"])

ALLOWED = {"image/jpeg": "jpg", "image/png": "png", "application/pdf": "pdf"}
MAX_BYTES = 10 * 1024 * 1024


@router.post("/register")
async def register_doctor(
    request: Request, response: Response,
    first_name: str = Form(..., min_length=1), last_name: str = Form(..., min_length=1),
    phone: str = Form(..., min_length=6), email: str = Form(...), password: str = Form(...),
    specialty: str = Form(..., min_length=2), onmg_number: str = Form(..., min_length=2),
    clinic_name: str = Form(..., min_length=2), commune: str = Form(..., min_length=2), address: str = Form(..., min_length=2), city: str = Form("Conakry"),
    license_file: UploadFile = File(...), turnstile_token: str | None = Form(None),
):
    await verify_turnstile(turnstile_token, request.client.host if request.client else None)
    check_password(password)
    try:
        email = TypeAdapter(EmailStr).validate_python(email).lower()
    except ValidationError:
        raise HTTPException(422, "E-mail invalide")
    if await db.users.find_one({"email": email}):
        raise HTTPException(400, "Cet e-mail est déjà utilisé")
    ctype = license_file.content_type or ""
    if ctype not in ALLOWED:
        raise HTTPException(400, "Justificatif : photo (JPG/PNG) ou PDF uniquement")
    data = await license_file.read()
    if not data or len(data) > MAX_BYTES:
        raise HTTPException(400, "Justificatif vide ou trop volumineux (10 Mo max)")

    from routers.doctors import CITIES
    if city not in CITIES:
        raise HTTPException(400, "Choisissez la ville dans la liste")
    now = datetime.now(timezone.utc).isoformat()
    name = f"Dr {first_name.strip()} {last_name.strip().upper()}"
    user_doc = {"email": email, "password_hash": hash_password(password), "name": name, "phone": phone,
                "role": "doctor", "account_status": "PENDING", "token_version": 0, "created_at": now}
    res = await db.users.insert_one(user_doc)
    uid = str(res.inserted_id)

    path = f"{APP_NAME}/licenses/{uid}/{uuid.uuid4()}.{ALLOWED[ctype]}"
    try:
        stored = await asyncio.to_thread(put_object, path, data, ctype)
    except Exception:
        await db.users.delete_one({"_id": res.inserted_id})
        raise HTTPException(502, "Échec du téléversement du justificatif, réessayez")
    file_id = str(uuid.uuid4())
    await db.files.insert_one({"id": file_id, "storage_path": stored["path"], "original_filename": license_file.filename,
                               "content_type": ctype, "size": len(data), "owner_id": uid, "is_deleted": False, "created_at": now})
    clinic_id = str(uuid.uuid4())
    await db.clinics.insert_one({"id": clinic_id, "name": clinic_name, "quartier": address, "commune": commune,
                                 "ville": city, "phone": phone, "email": email, "approval_number": "", "created_at": now})
    from routers.search import _data as _sdata
    specialty = {v: s["values"][0] for s in (await _sdata())["specs"] if s.get("values") for v in s["values"]}.get(specialty, specialty)  # nom officiel
    await db.doctors.insert_one({
        "id": str(uuid.uuid4()), "user_id": uid, "name": name, "specialty": specialty, "district": commune, "city": city,
        "address": f"{clinic_name}, {address}, {commune}", "bio": "", "photo_url": None, "consultation_fee_gnf": 0,
        "languages": [], "rating_avg": None, "review_count": 0, "is_telemed_approved": False, "telemed_active_by_user": False,
        "onmg_number": onmg_number, "clinic_id": clinic_id, "status": "PENDING", "is_verified_by_admin": False, "license_file_id": file_id, "created_at": now,
    })
    _set_auth_cookies(response, create_access_token(uid, email, "doctor"), create_refresh_token(uid))
    user_doc["_id"] = res.inserted_id
    return serialize_user(user_doc)


v1_router.add_api_route("/register-doctor", register_doctor, methods=["POST"])


@router.get("/files/{file_id}")
async def download_file(file_id: str, user: dict = Depends(require_roles("admin", "doctor"))):
    rec = await db.files.find_one({"id": file_id, "is_deleted": False})
    if not rec or (user["role"] != "admin" and rec["owner_id"] != str(user["_id"])):
        raise HTTPException(404, "Fichier introuvable")
    content, _ = await asyncio.to_thread(get_object, rec["storage_path"])
    return Response(content=content, media_type=rec["content_type"])
