"""Fictional six-module backend used as the OpenAPI contract test target.

Every route, model and payload here is fabricated test data. No real customer,
person, phone number, email address or company is referenced anywhere.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import Literal

from fastapi import FastAPI, Query, Request
from fastapi.openapi.utils import get_openapi
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

MODULES = ["crm", "sop", "match", "sales", "mini", "finance"]
HTTP_METHODS = ("get", "post", "put", "patch", "delete")


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _uid() -> uuid.UUID:
    return uuid.uuid4()


class ApiError(Exception):
    """Uniform error payload: code / message / request_id."""

    def __init__(self, code: str, message: str, status_code: int = 400) -> None:
        self.code = code
        self.message = message
        self.status_code = status_code


# --------------------------------------------------------------------------- models
class ErrorResponse(BaseModel):
    code: str
    message: str
    request_id: str


class User(BaseModel):
    id: uuid.UUID
    org_id: uuid.UUID
    site_id: uuid.UUID
    name: str = Field(min_length=1)
    email: str = Field(min_length=3)
    phone: str = Field(min_length=1)
    status: Literal["active", "disabled"]
    created_at: datetime
    created_by: uuid.UUID
    updated_at: datetime
    deleted_at: datetime | None = None


class Org(BaseModel):
    id: uuid.UUID
    org_id: uuid.UUID
    site_id: uuid.UUID
    name: str = Field(min_length=1)
    industry: str | None = None
    created_at: datetime
    created_by: uuid.UUID
    updated_at: datetime


class SopDefinition(BaseModel):
    id: uuid.UUID
    org_id: uuid.UUID
    site_id: uuid.UUID
    title: str
    version: int = Field(ge=1)
    steps: list[str] = Field(default_factory=list)
    created_at: datetime
    created_by: uuid.UUID
    updated_at: datetime


class SopRun(BaseModel):
    id: uuid.UUID
    org_id: uuid.UUID
    site_id: uuid.UUID
    sop_id: uuid.UUID
    state: Literal["pending", "running", "done", "failed"]
    created_at: datetime
    updated_at: datetime
    deleted_at: datetime | None = None


class MatchJob(BaseModel):
    id: uuid.UUID
    org_id: uuid.UUID
    site_id: uuid.UUID
    query: str
    status: Literal["queued", "scored", "error"]
    created_at: datetime
    updated_at: datetime


class MatchResult(BaseModel):
    id: uuid.UUID
    job_id: uuid.UUID
    org_id: uuid.UUID
    score: Decimal = Field(ge=0, le=1)
    rationale: str
    created_at: datetime


class SalesOrder(BaseModel):
    id: uuid.UUID
    org_id: uuid.UUID
    site_id: uuid.UUID
    customer_ref: str
    amount_cents: int = Field(ge=0)
    currency: str = Field(min_length=3, max_length=3)
    created_at: datetime
    created_by: uuid.UUID
    updated_at: datetime
    deleted_at: datetime | None = None


class SalesQuote(BaseModel):
    id: uuid.UUID
    org_id: uuid.UUID
    order_id: uuid.UUID
    amount_cents: int = Field(ge=0)
    valid_until: datetime
    created_at: datetime


class MiniPage(BaseModel):
    id: uuid.UUID
    org_id: uuid.UUID
    slug: str
    title: str
    published: bool
    created_at: datetime
    updated_at: datetime


class MiniFeedItem(BaseModel):
    id: uuid.UUID
    page_id: uuid.UUID
    headline: str
    rank: int = Field(ge=0)
    created_at: datetime


class Invoice(BaseModel):
    id: uuid.UUID
    org_id: uuid.UUID
    site_id: uuid.UUID
    order_id: uuid.UUID
    amount_cents: int
    tax_cents: int
    status: Literal["draft", "issued", "paid", "void"]
    created_at: datetime
    created_by: uuid.UUID
    updated_at: datetime


class Refund(BaseModel):
    id: uuid.UUID
    invoice_id: uuid.UUID
    amount_cents: int = Field(ge=0)
    reason: str
    created_at: datetime
    deleted_at: datetime | None = None


class RoundingRequest(BaseModel):
    amount_cents: int = Field(ge=0)
    basis_points: int = Field(ge=0, le=10000)


class RoundingResult(BaseModel):
    base_cents: int
    fee_cents: int
    total_cents: int


# --------------------------------------------------------------------------- app
def create_app() -> FastAPI:
    app = FastAPI(title="Fictional Six-Module Backend", version="1.4.0")

    @app.middleware("http")
    async def attach_request_id(request: Request, call_next):
        request_id = request.headers.get("x-request-id") or str(uuid.uuid4())
        request.state.request_id = request_id
        response = await call_next(request)
        response.headers["x-request-id"] = request_id
        return response

    @app.exception_handler(ApiError)
    async def api_error_handler(request: Request, exc: ApiError):
        payload = {
            "code": exc.code,
            "message": exc.message,
            "request_id": getattr(request.state, "request_id", str(uuid.uuid4())),
        }
        return JSONResponse(status_code=exc.status_code, content=payload)

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(request: Request, exc):
        payload = {
            "code": "invalid_request",
            "message": "request validation failed",
            "request_id": getattr(request.state, "request_id", str(uuid.uuid4())),
        }
        return JSONResponse(status_code=422, content=payload)

    def ctx():
        return {
            "org_id": _uid(),
            "site_id": _uid(),
            "created_by": _uid(),
            "created_at": _now(),
            "updated_at": _now(),
        }

    def base_user(name: str = "虚构联系人") -> dict:
        c = ctx()
        return {
            "id": _uid(),
            "name": name,
            "email": "fictional@example.test",
            "phone": "000-0000-0000",
            "status": "active",
            "deleted_at": None,
            **c,
        }

    # ---- crm
    @app.get("/crm/users", response_model=list[User], tags=["crm-users"])
    def list_users():
        return [base_user(), base_user()]

    @app.get("/crm/users/{user_id}", response_model=User, tags=["crm-users"])
    def get_user(user_id: uuid.UUID):
        u = base_user()
        u["id"] = user_id
        return u

    @app.post("/crm/users", response_model=User, status_code=201, tags=["crm-users"])
    def create_user(name: str = Query(..., min_length=1)):
        return base_user(name)

    @app.get("/crm/_errors/not-found", tags=["crm-users"], responses={404: {"model": ErrorResponse}})
    def demo_not_found():
        raise ApiError("user_not_found", "fictional user does not exist", status_code=404)

    @app.get("/crm/orgs", response_model=list[Org], tags=["crm-orgs"])
    def list_orgs():
        c = ctx()
        return [
            {"id": _uid(), "name": "虚构机构甲", "industry": "testing", **c},
            {"id": _uid(), "name": "虚构机构乙", "industry": None, **c},
        ]

    @app.get("/crm/orgs/{org_id_path}", response_model=Org, tags=["crm-orgs"])
    def get_org(org_id_path: uuid.UUID):
        c = ctx()
        return {"id": org_id_path, "name": "虚构机构甲", "industry": "testing", **c}

    # ---- sop
    @app.get("/sop/definitions", response_model=list[SopDefinition], tags=["sop-defs"])
    def list_sop_defs():
        c = ctx()
        return [
            {"id": _uid(), "title": "虚构流程一", "version": 1, "steps": ["a", "b"], **c},
        ]

    @app.get("/sop/definitions/{sop_id}", response_model=SopDefinition, tags=["sop-defs"])
    def get_sop_def(sop_id: uuid.UUID):
        c = ctx()
        return {"id": sop_id, "title": "虚构流程一", "version": 2, "steps": ["a"], **c}

    @app.get("/sop/runs", response_model=list[SopRun], tags=["sop-runs"])
    def list_sop_runs():
        c = ctx()
        return [{"id": _uid(), "sop_id": _uid(), "state": "running", "deleted_at": None, **c}]

    @app.post("/sop/runs", response_model=SopRun, status_code=201, tags=["sop-runs"])
    def start_sop_run(sop_id: uuid.UUID):
        c = ctx()
        return {"id": _uid(), "sop_id": sop_id, "state": "pending", "deleted_at": None, **c}

    # ---- match
    @app.get("/match/jobs", response_model=list[MatchJob], tags=["match-jobs"])
    def list_match_jobs():
        c = ctx()
        return [{"id": _uid(), "query": "虚构查询", "status": "queued", **c}]

    @app.post("/match/jobs", response_model=MatchJob, status_code=201, tags=["match-jobs"])
    def create_match_job(query: str = Query(..., min_length=1)):
        c = ctx()
        return {"id": _uid(), "query": query, "status": "queued", **c}

    @app.get("/match/jobs/{job_id}/results", response_model=list[MatchResult], tags=["match-results"])
    def list_match_results(job_id: uuid.UUID):
        org = _uid()
        return [
            {"id": _uid(), "job_id": job_id, "org_id": org, "score": Decimal("0.87"), "rationale": "虚构理由", "created_at": _now()},
            {"id": _uid(), "job_id": job_id, "org_id": org, "score": Decimal("0.42"), "rationale": "虚构理由二", "created_at": _now()},
        ]

    # ---- sales
    @app.get("/sales/orders", response_model=list[SalesOrder], tags=["sales-orders"])
    def list_orders():
        c = ctx()
        return [{"id": _uid(), "customer_ref": "CUST-FAKE-1", "amount_cents": 1999, "currency": "CNY", "deleted_at": None, **c}]

    @app.post("/sales/orders", response_model=SalesOrder, status_code=201, tags=["sales-orders"])
    def create_order(
        customer_ref: str = Query(..., min_length=1),
        amount_cents: int = Query(0, ge=0),
        currency: str = Query("CNY", min_length=3, max_length=3),
    ):
        c = ctx()
        return {"id": _uid(), "customer_ref": customer_ref, "amount_cents": amount_cents, "currency": currency, "deleted_at": None, **c}

    @app.get("/sales/orders/{order_id}", response_model=SalesOrder, tags=["sales-orders"])
    def get_order(order_id: uuid.UUID):
        c = ctx()
        return {"id": order_id, "customer_ref": "CUST-FAKE-1", "amount_cents": 500, "currency": "CNY", "deleted_at": None, **c}

    @app.get("/sales/quotes", response_model=list[SalesQuote], tags=["sales-quotes"])
    def list_quotes():
        return [{"id": _uid(), "org_id": _uid(), "order_id": _uid(), "amount_cents": 500, "valid_until": _now(), "created_at": _now()}]

    # ---- mini
    @app.get("/mini/pages", response_model=list[MiniPage], tags=["mini-pages"])
    def list_pages():
        c = ctx()
        return [{"id": _uid(), "slug": "fake-home", "title": "虚构页面", "published": True, **c}]

    @app.get("/mini/pages/{page_id}", response_model=MiniPage, tags=["mini-pages"])
    def get_page(page_id: uuid.UUID):
        c = ctx()
        return {"id": page_id, "slug": "fake-home", "title": "虚构页面", "published": False, **c}

    @app.get("/mini/feed", response_model=list[MiniFeedItem], tags=["mini-feeds"])
    def list_feed():
        return [{"id": _uid(), "page_id": _uid(), "headline": "虚构头条", "rank": 0, "created_at": _now()}]

    # ---- finance
    @app.get("/finance/invoices", response_model=list[Invoice], tags=["finance-invoices"])
    def list_invoices():
        c = ctx()
        return [{"id": _uid(), "order_id": _uid(), "amount_cents": 10000, "tax_cents": 600, "status": "issued", **c}]

    @app.get("/finance/invoices/{invoice_id}", response_model=Invoice, tags=["finance-invoices"])
    def get_invoice(invoice_id: uuid.UUID):
        c = ctx()
        return {"id": invoice_id, "order_id": _uid(), "amount_cents": 20000, "tax_cents": 1200, "status": "paid", **c}

    @app.post("/finance/invoices/{invoice_id}/refunds", response_model=Refund, status_code=201, tags=["finance-refunds"])
    def create_refund(
        invoice_id: uuid.UUID,
        amount_cents: int = Query(0, ge=0),
        reason: str = Query(..., min_length=1),
    ):
        return {"id": _uid(), "invoice_id": invoice_id, "amount_cents": amount_cents, "reason": reason, "created_at": _now(), "deleted_at": None}

    @app.post("/finance/rounding", response_model=RoundingResult, tags=["finance-invoices"])
    def round_amount(payload: RoundingRequest):
        # Integer half-up rounding in cents; pure big-int arithmetic avoids float/Decimal drift.
        fee_cents = (payload.amount_cents * payload.basis_points + 5000) // 10000
        return {
            "base_cents": payload.amount_cents,
            "fee_cents": fee_cents,
            "total_cents": payload.amount_cents + fee_cents,
        }

    _install_uniform_error_openapi(app)
    return app


def _install_uniform_error_openapi(app: FastAPI) -> None:
    """Document a single uniform error envelope (code / message / request_id) for every operation."""

    def custom_openapi():
        if app.openapi_schema:
            return app.openapi_schema
        schema = get_openapi(title=app.title, version=app.version, routes=app.routes)
        error = {
            "type": "object",
            "required": ["code", "message", "request_id"],
            "properties": {
                "code": {"type": "string"},
                "message": {"type": "string"},
                "request_id": {"type": "string"},
            },
        }
        schema.setdefault("components", {}).setdefault("schemas", {})["ErrorResponse"] = error
        for _path, item in schema.get("paths", {}).items():
            for method, op in item.items():
                if method not in HTTP_METHODS:
                    continue
                responses = op.setdefault("responses", {})
                responses["422"] = {
                    "description": "Validation Error",
                    "content": {"application/json": {"schema": {"$ref": "#/components/schemas/ErrorResponse"}}},
                }
        app.openapi_schema = schema
        return schema

    app.openapi = custom_openapi


from fastapi.exceptions import RequestValidationError  # noqa: E402  (imported late to keep top clean)

app = create_app()
