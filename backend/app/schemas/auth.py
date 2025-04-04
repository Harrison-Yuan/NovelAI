from pydantic import BaseModel, EmailStr
from typing import Optional

class LoginRequest(BaseModel):
    email: EmailStr
    password: str
    recaptcha_token: str
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "email": "user@example.com",
                "password": "strongpassword",
                "recaptcha_token": "token123"
            }
        }
    }

class TokenResponse(BaseModel):
    access_token: str
    token_type: str
    recaptcha_success: Optional[bool] = None
    recaptcha_score: Optional[float] = None
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "access_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
                "token_type": "bearer",
                "recaptcha_success": True,
                "recaptcha_score": 0.9
            }
        }
    } 