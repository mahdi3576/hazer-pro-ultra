from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
import smtplib
import httpx
from fastapi import FastAPI, Depends, HTTPException, Body, status
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from .config import settings
from .database import Base, engine, get_db
from .deps import get_current_user, require_admin
from .models import User, Group, Poll, Schedule, Rule, ActivityLog, DeviceToken, Notification, PasswordResetToken
from .schemas import RegisterIn, LoginIn, UserOut, TokenOut, ForgotPasswordIn, ResetPasswordIn, DeviceTokenIn, NotificationOut
from .security import hash_password, verify_password, create_access_token, new_reset_token, hash_reset_token

@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    yield

app = FastAPI(title=settings.app_name, version="0.2.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware, allow_origins=settings.allowed_origins, allow_credentials=True,
    allow_methods=["*"], allow_headers=["*"],
)

@app.get("/health")
def health():
    return {"status": "ok", "service": "hazer-api"}

def token_response(user: User) -> TokenOut:
    return TokenOut(
        access_token=create_access_token(str(user.id)),
        expires_in=settings.access_token_minutes * 60,
        user=UserOut.model_validate(user),
    )

@app.post("/api/v1/auth/register", response_model=TokenOut, status_code=201)
def register(payload: RegisterIn, db: Session = Depends(get_db)):
    email = payload.email.lower()
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(409, "این ایمیل قبلاً ثبت شده است")
    is_first = db.scalar(select(func.count(User.id))) == 0
    user = User(email=email, display_name=payload.display_name.strip(), password_hash=hash_password(payload.password), role="admin" if is_first else "user")
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        # The unique partial admin index prevents two simultaneous first-admin registrations.
        user = User(email=email, display_name=payload.display_name.strip(), password_hash=hash_password(payload.password), role="user")
        db.add(user)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            raise HTTPException(409, "ثبت‌نام انجام نشد؛ ایمیل را بررسی کنید")
    db.refresh(user)
    return token_response(user)

@app.post("/api/v1/auth/login", response_model=TokenOut)
def login(payload: LoginIn, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == payload.email.lower()))
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(401, "ایمیل یا گذرواژه نادرست است")
    if not user.is_active:
        raise HTTPException(403, "حساب کاربری غیرفعال است")
    return token_response(user)

@app.get("/api/v1/auth/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return user

def send_reset_email(email: str, token: str):
    if not all([settings.smtp_host, settings.smtp_user, settings.smtp_password, settings.smtp_from]):
        return False
    message = EmailMessage()
    message["Subject"] = "بازیابی گذرواژه HAZER"
    message["From"] = settings.smtp_from
    message["To"] = email
    message.set_content(f"برای تغییر گذرواژه از توکن زیر در برنامه استفاده کنید:\n\n{token}\n\nاین توکن ۳۰ دقیقه اعتبار دارد.")
    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15) as server:
        if settings.smtp_starttls:
            server.starttls()
        server.login(settings.smtp_user, settings.smtp_password)
        server.send_message(message)
    return True

@app.post("/api/v1/auth/forgot-password")
def forgot_password(payload: ForgotPasswordIn, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == payload.email.lower()))
    if user:
        token = new_reset_token()
        db.add(PasswordResetToken(
            user_id=user.id, token_hash=hash_reset_token(token),
            expires_at=datetime.now(timezone.utc) + timedelta(minutes=30)
        ))
        db.commit()
        try:
            send_reset_email(user.email, token)
        except Exception:
            # Do not expose account existence or SMTP details to the caller.
            pass
    return {"message": "اگر حسابی با این ایمیل وجود داشته باشد، راهنمای بازیابی ارسال می‌شود."}

@app.post("/api/v1/auth/reset-password")
def reset_password(payload: ResetPasswordIn, db: Session = Depends(get_db)):
    row = db.scalar(select(PasswordResetToken).where(PasswordResetToken.token_hash == hash_reset_token(payload.token)))
    now = datetime.now(timezone.utc)
    if not row or row.used_at or row.expires_at.replace(tzinfo=timezone.utc) < now:
        raise HTTPException(400, "توکن بازیابی نامعتبر یا منقضی شده است")
    user = db.get(User, row.user_id)
    if not user:
        raise HTTPException(400, "توکن بازیابی معتبر نیست")
    user.password_hash = hash_password(payload.new_password)
    row.used_at = now
    db.commit()
    return {"message": "گذرواژه با موفقیت تغییر کرد"}

RESOURCE_MODELS = {
    "groups": Group, "polls": Poll, "schedules": Schedule,
    "rules": Rule, "logs": ActivityLog,
}
READ_ONLY_FIELDS = {"id", "owner_id", "created_at"}
REQUIRED_FIELDS = {
    "groups": {"name"}, "polls": {"title"}, "schedules": {"title"},
    "rules": {"title"}, "logs": {"event"},
}

def validate_related_owner(resource: str, data: dict, user: User, db: Session):
    if resource in {"polls", "schedules"} and data.get("group_id") is not None:
        group = db.scalar(select(Group).where(Group.id == data["group_id"], Group.owner_id == user.id))
        if not group:
            raise HTTPException(404, "گروه پیدا نشد")

def normalize_keyword(value: str) -> str:
    return value.casefold().replace("ي", "ی").replace("ك", "ک").replace("\u200c", "").strip()

@app.post("/api/v1/rules/evaluate")
def evaluate_rule(payload: dict = Body(...), db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    rule_id = payload.get("rule_id")
    text_value = payload.get("text", "")
    if not isinstance(rule_id, int) or not isinstance(text_value, str) or len(text_value) > 5000:
        raise HTTPException(422, "شناسه قانون یا متن ورودی معتبر نیست")
    rule = db.scalar(select(Rule).where(Rule.id == rule_id, Rule.owner_id == user.id, Rule.enabled.is_(True)))
    if not rule:
        raise HTTPException(404, "قانون فعال پیدا نشد")
    normalized_text = normalize_keyword(text_value)
    excluded = [word for word in rule.exclude_keywords if normalize_keyword(word) and normalize_keyword(word) in normalized_text]
    included = [word for word in rule.include_keywords if normalize_keyword(word) and normalize_keyword(word) in normalized_text]
    eligible = bool(included) and not excluded
    return {
        "eligible": eligible,
        "mode": rule.mode,
        "decision": "excluded" if excluded else ("needs_confirmation" if eligible and rule.mode == "manual" else ("eligible" if eligible else "no_match")),
        "matched_include": included,
        "matched_exclude": excluded,
        "action_taken": False
    }

@app.get("/api/v1/notifications", response_model=list[NotificationOut])
def list_notifications_primary(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return db.scalars(select(Notification).where(Notification.owner_id == user.id).order_by(Notification.id.desc()).limit(100)).all()

@app.get("/api/v1/{resource}")
def list_resources(resource: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    model = RESOURCE_MODELS.get(resource)
    if not model:
        raise HTTPException(404, "مسیر پیدا نشد")
    rows = db.scalars(select(model).where(model.owner_id == user.id).order_by(model.id.desc()).limit(500)).all()
    return rows

@app.post("/api/v1/{resource}", status_code=201)
def create_resource(resource: str, payload: dict = Body(...), db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    model = RESOURCE_MODELS.get(resource)
    if not model:
        raise HTTPException(404, "مسیر پیدا نشد")
    allowed = set(model.__table__.columns.keys()) - READ_ONLY_FIELDS
    data = {k: v for k, v in payload.items() if k in allowed}
    if not REQUIRED_FIELDS[resource].issubset(data):
        raise HTTPException(422, "فیلدهای ضروری وارد نشده‌اند")
    validate_related_owner(resource, data, user, db)
    row = model(owner_id=user.id, **data)
    db.add(row)
    db.commit()
    db.refresh(row)
    return row

@app.patch("/api/v1/{resource}/{item_id}")
def update_resource(resource: str, item_id: int, payload: dict = Body(...), db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    model = RESOURCE_MODELS.get(resource)
    if not model:
        raise HTTPException(404, "مسیر پیدا نشد")
    row = db.scalar(select(model).where(model.id == item_id, model.owner_id == user.id))
    if not row:
        raise HTTPException(404, "مورد پیدا نشد")
    allowed = set(model.__table__.columns.keys()) - READ_ONLY_FIELDS
    data = {k: v for k, v in payload.items() if k in allowed}
    validate_related_owner(resource, data, user, db)
    for key, value in data.items():
        setattr(row, key, value)
    db.commit()
    db.refresh(row)
    return row

@app.delete("/api/v1/{resource}/{item_id}", status_code=204)
def delete_resource(resource: str, item_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    model = RESOURCE_MODELS.get(resource)
    if not model:
        raise HTTPException(404, "مسیر پیدا نشد")
    row = db.scalar(select(model).where(model.id == item_id, model.owner_id == user.id))
    if not row:
        raise HTTPException(404, "مورد پیدا نشد")
    db.delete(row)
    db.commit()

@app.get("/api/v1/analytics/summary")
def analytics(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    if user.role == "admin":
        return {
            "scope": "system",
            "users": db.scalar(select(func.count(User.id))) or 0,
            "groups": db.scalar(select(func.count(Group.id))) or 0,
            "polls": db.scalar(select(func.count(Poll.id))) or 0,
            "schedules": db.scalar(select(func.count(Schedule.id))) or 0,
        }
    return {
        "scope": "personal",
        "groups": db.scalar(select(func.count(Group.id)).where(Group.owner_id == user.id)) or 0,
        "polls": db.scalar(select(func.count(Poll.id)).where(Poll.owner_id == user.id)) or 0,
        "schedules": db.scalar(select(func.count(Schedule.id)).where(Schedule.owner_id == user.id)) or 0,
        "rules": db.scalar(select(func.count(Rule.id)).where(Rule.owner_id == user.id)) or 0,
    }

@app.get("/api/v1/backup/export")
def export_backup(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    backup = {}
    for key, model in RESOURCE_MODELS.items():
        backup[key] = [
            {c.name: getattr(row, c.name) for c in model.__table__.columns if c.name not in {"id", "owner_id"}}
            for row in db.scalars(select(model).where(model.owner_id == user.id)).all()
        ]
    backup["schema_version"] = 1
    return backup

@app.post("/api/v1/backup/import")
def import_backup(payload: dict = Body(...), db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    if payload.get("schema_version") != 1:
        raise HTTPException(400, "نسخه فایل پشتیبان پشتیبانی نمی‌شود")
    created = {}
    for resource, model in RESOURCE_MODELS.items():
        items = payload.get(resource, [])
        if not isinstance(items, list) or len(items) > 1000:
            raise HTTPException(400, "ساختار فایل پشتیبان معتبر نیست")
        created[resource] = 0
        allowed = set(model.__table__.columns.keys()) - READ_ONLY_FIELDS
        for item in items:
            if not isinstance(item, dict):
                continue
            data = {k: v for k, v in item.items() if k in allowed}
            if REQUIRED_FIELDS[resource].issubset(data):
                validate_related_owner(resource, data, user, db)
                db.add(model(owner_id=user.id, **data))
                created[resource] += 1
    db.commit()
    return {"created": created}

@app.post("/api/v1/notifications/device")
def register_device(payload: DeviceTokenIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    row = db.scalar(select(DeviceToken).where(DeviceToken.token == payload.token))
    if row and row.owner_id != user.id:
        raise HTTPException(409, "این دستگاه قبلاً به حساب دیگری متصل شده است")
    if not row:
        row = DeviceToken(owner_id=user.id, token=payload.token, platform=payload.platform, active=True)
        db.add(row)
    else:
        row.platform, row.active = payload.platform, True
    db.commit()
    return {"registered": True}

@app.get("/api/v1/notifications", response_model=list[NotificationOut])
def list_notifications(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return db.scalars(select(Notification).where(Notification.owner_id == user.id).order_by(Notification.id.desc()).limit(100)).all()

@app.post("/api/v1/notifications/test")
async def test_notification(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    devices = db.scalars(select(DeviceToken).where(DeviceToken.owner_id == user.id, DeviceToken.active.is_(True))).all()
    if not devices:
        raise HTTPException(404, "هیچ دستگاهی برای اعلان ثبت نشده است")
    messages = [{"to": d.token, "title": "HAZER Pro Ultra", "body": "اعلان آزمایشی با موفقیت ارسال شد.", "sound": "default"} for d in devices]
    headers = {"Authorization": f"Bearer {settings.expo_access_token}"} if settings.expo_access_token else {}
    async with httpx.AsyncClient(timeout=15) as client:
        response = await client.post("https://exp.host/--/api/v2/push/send", json=messages, headers=headers)
        response.raise_for_status()
        result = response.json()
    db.add(Notification(owner_id=user.id, title="اعلان آزمایشی", body="درخواست اعلان آزمایشی ارسال شد."))
    db.commit()
    return {"submitted": len(messages), "provider": result}

@app.post("/api/v1/notifications/{notification_id}/read")
def mark_notification_read(notification_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    row = db.scalar(select(Notification).where(Notification.id == notification_id, Notification.owner_id == user.id))
    if not row:
        raise HTTPException(404, "اعلان پیدا نشد")
    row.read = True
    db.commit()
    return {"read": True}

@app.get("/api/v1/admin/users")
def admin_users(db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    return [
        {"id": row.id, "email": row.email, "display_name": row.display_name,
         "role": row.role, "is_active": row.is_active, "created_at": row.created_at}
        for row in db.scalars(select(User).order_by(User.id.desc()).limit(500)).all()
    ]
