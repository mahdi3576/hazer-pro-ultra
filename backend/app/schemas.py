from pydantic import BaseModel, ConfigDict, EmailStr, Field
from typing import Any

class RegisterIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=10, max_length=128)
    display_name: str = Field(default="", max_length=100)

class LoginIn(BaseModel):
    email: EmailStr
    password: str

class UserOut(BaseModel):
    id: int
    email: EmailStr
    display_name: str
    role: str
    created_at: Any
    model_config = ConfigDict(from_attributes=True)

class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserOut

class ForgotPasswordIn(BaseModel):
    email: EmailStr

class ResetPasswordIn(BaseModel):
    token: str = Field(min_length=32, max_length=256)
    new_password: str = Field(min_length=10, max_length=128)

class ResourceIn(BaseModel):
    data: dict[str, Any]

class DeviceTokenIn(BaseModel):
    token: str = Field(min_length=10, max_length=255)
    platform: str = Field(pattern="^(ios|android)$")

class NotificationOut(BaseModel):
    id: int
    title: str
    body: str
    read: bool
    created_at: Any
    model_config = ConfigDict(from_attributes=True)
