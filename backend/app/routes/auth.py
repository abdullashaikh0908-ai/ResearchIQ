from datetime import datetime, timezone
from fastapi import APIRouter, HTTPException, Depends
from pymongo.errors import DuplicateKeyError
from ..database import users
from ..schemas import RegisterRequest, LoginRequest
from ..auth import hash_password, verify_password, create_access_token, public_user, current_user

router = APIRouter(prefix="/api/auth", tags=["authentication"])

def session_payload(user):
    return {"access_token": create_access_token(str(user["_id"])), "token_type": "bearer", "user": public_user(user)}

@router.post("/register", status_code=201)
def register(body: RegisterRequest):
    email = body.email.strip().lower()
    if users.find_one({"email": email}):
        raise HTTPException(409, "An account with this email already exists. Sign in instead.")
    user = {"name": body.name.strip(), "email": email, "password_hash": hash_password(body.password), "created_at": datetime.now(timezone.utc).isoformat()}
    try:
        result = users.insert_one(user)
    except DuplicateKeyError:
        raise HTTPException(409, "An account with this email already exists.")
    user["_id"] = result.inserted_id
    return session_payload(user)

@router.post("/login")
def login(body: LoginRequest):
    user = users.find_one({"email": body.email.strip().lower()})
    if not user or not verify_password(body.password, user.get("password_hash", "")):
        raise HTTPException(401, "Email or password is incorrect.")
    return session_payload(user)

@router.get("/me")
def me(user=Depends(current_user)):
    return public_user(user)
