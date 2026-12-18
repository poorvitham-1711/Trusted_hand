import re
from typing import Literal

from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator

PAN_RE = re.compile(r"^[A-Z]{5}[0-9]{4}[A-Z]$")
Profession = Literal["Salaried", "Self-employed", "Business Owner", "Student", "Freelancer", "Farmer", "Other"]
Purpose = Literal["Education", "Medical", "Business", "Personal", "Home Renovation", "Agriculture", "Other"]


def strong_password(p: str) -> str:
    ok = len(p) >= 8 and re.search(r"[a-z]", p) and re.search(r"[A-Z]", p) and re.search(r"\d", p) and re.search(r"[^A-Za-z0-9]", p)
    if not ok:
        raise ValueError("Password needs 8+ characters, upper and lower case, a number and a symbol.")
    return p


class RegisterIn(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    password: str
    confirm_password: str

    _pw = field_validator("password")(strong_password)

    @field_validator("full_name")
    @classmethod
    def clean_name(cls, v):
        v = " ".join(v.split())
        if len(v) < 2:
            raise ValueError("Enter your full name.")
        return v

    @model_validator(mode="after")
    def match(self):
        if self.password != self.confirm_password:
            raise ValueError("Passwords do not match.")
        return self


class LoginIn(BaseModel):
    name: str = Field(min_length=1)
    password: str = Field(min_length=1)
    role: Literal["borrower", "lender", "admin"] | None = None


class ForgotIn(BaseModel):
    email: EmailStr


class EmailIn(BaseModel):
    email: EmailStr


class EmailVerifyIn(EmailIn):
    otp: str = Field(pattern=r"^\d{6}$")


class PanSendIn(BaseModel):
    pan: str

    @field_validator("pan")
    @classmethod
    def fmt(cls, v):
        v = v.strip().upper()
        if not PAN_RE.match(v):
            raise ValueError("PAN format is 5 letters, 4 digits, 1 letter, like ABCDE1234F.")
        return v


class PanVerifyIn(BaseModel):
    otp: str = Field(pattern=r"^\d{6}$")


class FinancialProfileIn(BaseModel):
    profession: Profession
    detail_1: str | None = Field(default=None, max_length=120)  # employer, business name, institution...
    detail_2: str | None = Field(default=None, max_length=120)  # designation, course, crop...
    monthly_income: float = Field(gt=0, le=10_000_000)
    income_source: str = Field(min_length=1, max_length=60)
    employment_years: float = Field(ge=0, le=60)
    monthly_expenses: float = Field(ge=0, le=10_000_000)
    existing_obligations: float = Field(default=0, ge=0, le=10_000_000)
    loan_purpose: Purpose
    requested_amount: float = Field(gt=0, le=1_000_000)
    tenure_months: Literal[6, 12, 18, 24, 36]
    description: str | None = Field(default=None, max_length=300)


class ApplicationIn(BaseModel):
    amount: float = Field(ge=25_000, le=500_000)
    tenure_months: Literal[6, 12, 18, 24]
    purpose: Purpose


class PayIn(BaseModel):
    mode: Literal["UPI", "Net banking", "Card"] = "UPI"


class ProfilePatch(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)


class SettingsIn(BaseModel):
    email_notifications: bool
    emi_reminders: bool
    two_factor: bool
