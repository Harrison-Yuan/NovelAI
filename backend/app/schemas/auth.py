from pydantic import BaseModel, EmailStr
from typing import Optional

class LoginRequest(BaseModel):
    email: EmailStr
    password: str
    recaptcha_token: str

class TokenResponse(BaseModel):
    access_token: str
    token_type: str
    recaptcha_success: Optional[bool] = None
    recaptcha_score: Optional[float] = None 