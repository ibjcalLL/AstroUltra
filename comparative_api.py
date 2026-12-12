"""Authenticated customer API for the comparative prediction workspace."""
from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, Field
from typing import Optional

from comparative_engine import comparative_reading

class ComparativeRequest(BaseModel):
    full_name: str = Field(min_length=1, max_length=120)
    birth_date: str = Field(min_length=10, max_length=10)
    birth_time: str = Field(min_length=8, max_length=8)
    timezone: str = Field(min_length=3, max_length=64)
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    target_year: Optional[int] = Field(default=None, ge=1800, le=2200)
    fold: int = Field(default=0, ge=0, le=1)
    palmistry: dict = Field(default_factory=dict)

def create_comparative_router(validate_customer_session, require_premium=None):
    router = APIRouter(prefix="/comparative", tags=["comparative readings"])

    def authorize(authorization):
        try:
            _, customer = validate_customer_session(authorization)
            return int(customer["customer_id"])
        except PermissionError as exc:
            raise HTTPException(status_code=401, detail="Customer authentication required.") from exc

    @router.get("/methods")
    def methods(authorization: str = Header(default="")):
        authorize(authorization)
        return {
            "astrology": [
                "Parashari Vedic (Lahiri sidereal, whole-sign houses)",
                "Jaimini Chara Karaka and Rashi Drishti",
                "Tajika Varshaphala (annual solar return)",
                "Western Tropical (Placidus)",
                "Hellenistic Tropical (Whole Sign and sect)",
                "Sidereal Fagan-Bradley (Placidus)",
            ],
            "kp_astrology": [
                "KP Stellar/Nakshatra Lords",
                "KP Sub-Lords and Sub-Sub-Lords",
                "KP Placidus Cuspal Sub-Lords",
                "KP House Significators",
                "KP Ruling Planets",
            ],
            "numerology": [
                "Pythagorean Name Numerology", "Chaldean Name Numerology",
                "Pythagorean Life Path", "Indian/Vedic Mulank and Bhagyank",
                "Lo Shu Birth Grid",
            ],
            "palmistry": [
                "Elemental Hand Shape", "Finger Proportions and Thumb",
                "Mounts of the Palm", "Major Lines", "Minor Lines and Markings",
            ],
            "time_precision": "Birth time input and chart sensitivity are calculated at one-second resolution; prediction certainty is not implied.",
        }

    @router.post("/reading")
    def reading(data: ComparativeRequest, authorization: str = Header(default="")):
        customer_id = authorize(authorization)
        if require_premium is not None:
            require_premium(customer_id)
        try:
            return comparative_reading(data.dict())
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except RuntimeError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    return router
