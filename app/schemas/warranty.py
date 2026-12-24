"""Pydantic schemas for Product Registration and Warranty Claim management."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class ProductRegisterCreateRequest(BaseModel):
    order_id: int = Field(gt=0)
    order_item_id: int = Field(gt=0)
    serial_number: str = Field(min_length=4, max_length=80)


class AdminRegistrationVerifyRequest(BaseModel):
    verification_status: str = Field(pattern=r"^(pending|verified|rejected)$")
    admin_note: str | None = Field(default=None, max_length=1000)


class WarrantyClaimCreateRequest(BaseModel):
    registration_id: int = Field(gt=0)
    issue_title: str = Field(min_length=4, max_length=200)
    issue_description: str = Field(min_length=10, max_length=3000)


class AdminWarrantyClaimUpdateRequest(BaseModel):
    status: str = Field(
        pattern=r"^(submitted|under_review|approved|replacement_scheduled|repaired|rejected|closed)$"
    )
    admin_notes: str | None = Field(default=None, max_length=2000)


class ProductRegistrationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    registration_number: str
    user_id: int
    customer_name: str = ""
    customer_email: str = ""
    order_id: int
    order_number: str = ""
    order_item_id: int
    product_id: int
    product_name: str = ""
    masked_serial: str = ""
    purchase_date: datetime
    warranty_months: int
    warranty_expires_at: datetime
    is_warranty_active: bool = False
    verification_status: str
    admin_note: str | None = None
    created_at: datetime


class WarrantyClaimResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    claim_number: str
    registration_id: int
    registration_number: str = ""
    masked_serial: str = ""
    user_id: int
    customer_name: str = ""
    customer_email: str = ""
    product_id: int
    product_name: str = ""
    issue_title: str
    issue_description: str
    evidence_images: list[str] = []
    status: str
    admin_notes: str | None = None
    resolved_at: datetime | None = None
    created_at: datetime
    updated_at: datetime
