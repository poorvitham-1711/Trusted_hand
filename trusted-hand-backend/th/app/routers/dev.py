"""Demo only (DEMO_MODE=true). Stands in for the lender and admin approval that the borrower prototype does not include."""
from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from .. import models as m
from ..database import get_db
from ..deps import borrower
from ..services import add_months, create_loan, notify

router = APIRouter(prefix="/dev", tags=["demo only"])


@router.post("/applications/{app_id}/approve")
def approve(app_id: int, user: m.User = Depends(borrower), db: Session = Depends(get_db)):
    a = db.get(m.Application, app_id)
    if not a or a.user_id != user.id:
        raise HTTPException(404, "Application not found.")
    if a.status != "Under review":
        raise HTTPException(409, "Only applications under review can be approved.")
    a.status = "Approved"
    loan = create_loan(db, user.id, a.amount, a.tenure_months, add_months(date.today(), 1).replace(day=5), 0, a.id)
    notify(db, user.id, f"Application TH-A{100 + a.id} approved. Your agreement is signed.")
    db.commit()
    return {"application_id": a.id, "loan_id": loan.id, "status": a.status}
