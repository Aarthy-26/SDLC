"""
Story ID: 129033
Purpose: Standalone FastAPI service implementing workspace promotion APIs and promotable type management.
Assumptions: Repo content could not be read due to Azure DevOps repo authentication failure, so this is a standalone Python implementation using FastAPI with in-memory persistence and domain-style validation that preserves database-style error messages.

Run:
  pip install fastapi uvicorn
  uvicorn 129033:app --reload

Example:
  curl -X PUT "http://127.0.0.1:8000/apps/demo/promotable-types/report" -H "Content-Type: application/json" -H "X-Role: tool_admin" -d '{"enabled": true}'
  curl -X POST "http://127.0.0.1:8000/promotions" -H "Content-Type: application/json" -d '{"appKey":"demo","itemType":"report","itemId":"r1","fromWorkspaceId":"personal-u1","toWorkspaceId":"shared-team","requestedBy":"u1"}'
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from threading import Lock
from typing import Dict, List, Optional

from fastapi import FastAPI, Header, HTTPException, Path, status
from pydantic import BaseModel, Field, field_validator


app = FastAPI(
    title="Workspace Promotion API",
    version="1.0.0",
    description=(
        "Implements promotion from personal to shared workspace, promotion history, and "
        "promotable type registration APIs."
    ),
)


class DatabaseRefusedError(Exception):
    def __init__(self, status_code: int, message: str) -> None:
        self.status_code = status_code
        self.message = message
        super().__init__(message)


@dataclass
class WorkspaceItem:
    app_key: str
    item_type: str
    item_id: str
    workspace_id: str
    owner: str
    payload: Dict[str, object] = field(default_factory=dict)


@dataclass
class PromotionRecord:
    promotion_id: int
    app_key: str
    item_type: str
    item_id: str
    from_workspace_id: str
    to_workspace_id: str
    requested_by: str
    promoted_at: str
    status: str


class PromoteTypeRegistrationRequest(BaseModel):
    enabled: bool = Field(..., description="Whether the item type is promotable")


class PromoteTypeResponse(BaseModel):
    appKey: str
    itemType: str
    enabled: bool


class PromotionCreateRequest(BaseModel):
    appKey: str = Field(..., min_length=1)
    itemType: str = Field(..., min_length=1)
    itemId: str = Field(..., min_length=1)
    fromWorkspaceId: str = Field(..., min_length=1)
    toWorkspaceId: str = Field(..., min_length=1)
    requestedBy: str = Field(..., min_length=1)

    @field_validator("appKey", "itemType", "itemId", "fromWorkspaceId", "toWorkspaceId", "requestedBy")
    @classmethod
    def strip_and_validate(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("must not be blank")
        return stripped


class PromotionResponse(BaseModel):
    promotionId: int
    appKey: str
    itemType: str
    itemId: str
    fromWorkspaceId: str
    toWorkspaceId: str
    requestedBy: str
    promotedAt: str
    status: str


class PromotionHistoryResponse(BaseModel):
    workspaceId: str
    promotions: List[PromotionResponse]


class InMemoryPromotionStore:
    def __init__(self) -> None:
        self._lock = Lock()
        self._next_promotion_id = 1
        self.promotable_types: Dict[str, Dict[str, bool]] = {}
        self.workspace_items: Dict[str, WorkspaceItem] = {}
        self.promotions: List[PromotionRecord] = []
        self._seed_data()

    def _seed_data(self) -> None:
        self.register_promotable_type("demo", "report", True)
        self.workspace_items[self._item_key("demo", "report", "r1", "personal-u1")] = WorkspaceItem(
            app_key="demo",
            item_type="report",
            item_id="r1",
            workspace_id="personal-u1",
            owner="u1",
            payload={"name": "Quarterly KPI", "version": 1},
        )

    @staticmethod
    def _item_key(app_key: str, item_type: str, item_id: str, workspace_id: str) -> str:
        return f"{app_key}:{item_type}:{item_id}:{workspace_id}"

    def register_promotable_type(self, app_key: str, item_type: str, enabled: bool) -> None:
        with self._lock:
            app_types = self.promotable_types.setdefault(app_key, {})
            app_types[item_type] = enabled

    def get_promotable_type(self, app_key: str, item_type: str) -> Optional[bool]:
        return self.promotable_types.get(app_key, {}).get(item_type)

    def get_promotable_types(self, app_key: str) -> Dict[str, bool]:
        return dict(self.promotable_types.get(app_key, {}))

    def promote(self, request: PromotionCreateRequest) -> PromotionRecord:
        with self._lock:
            app_types = self.promotable_types.get(request.appKey)
            if not app_types or request.itemType not in app_types:
                raise DatabaseRefusedError(status.HTTP_404_NOT_FOUND, "Promotable type is not registered")
            if not app_types[request.itemType]:
                raise DatabaseRefusedError(status.HTTP_403_FORBIDDEN, "Promotable type is disabled")
            if request.fromWorkspaceId == request.toWorkspaceId:
                raise DatabaseRefusedError(status.HTTP_400_BAD_REQUEST, "Source and destination workspace must differ")
            if not request.fromWorkspaceId.startswith("personal"):
                raise DatabaseRefusedError(status.HTTP_403_FORBIDDEN, "Promotion is allowed only from a personal workspace")
            if not request.toWorkspaceId.startswith("shared"):
                raise DatabaseRefusedError(status.HTTP_403_FORBIDDEN, "Promotion target must be a shared workspace")

            source_key = self._item_key(
                request.appKey,
                request.itemType,
                request.itemId,
                request.fromWorkspaceId,
            )
            target_key = self._item_key(
                request.appKey,
                request.itemType,
                request.itemId,
                request.toWorkspaceId,
            )

            item = self.workspace_items.get(source_key)
            if item is None:
                raise DatabaseRefusedError(status.HTTP_404_NOT_FOUND, "Item not found in source workspace")
            if target_key in self.workspace_items:
                raise DatabaseRefusedError(status.HTTP_409_CONFLICT, "Item already exists in destination workspace")

            promoted_item = WorkspaceItem(
                app_key=item.app_key,
                item_type=item.item_type,
                item_id=item.item_id,
                workspace_id=request.toWorkspaceId,
                owner=item.owner,
                payload=dict(item.payload),
            )
            del self.workspace_items[source_key]
            self.workspace_items[target_key] = promoted_item

            promotion = PromotionRecord(
                promotion_id=self._next_promotion_id,
                app_key=request.appKey,
                item_type=request.itemType,
                item_id=request.itemId,
                from_workspace_id=request.fromWorkspaceId,
                to_workspace_id=request.toWorkspaceId,
                requested_by=request.requestedBy,
                promoted_at=datetime.now(timezone.utc).isoformat(),
                status="PROMOTED",
            )
            self._next_promotion_id += 1
            self.promotions.append(promotion)
            return promotion

    def get_workspace_history(self, workspace_id: str) -> List[PromotionRecord]:
        return [p for p in self.promotions if p.to_workspace_id == workspace_id or p.from_workspace_id == workspace_id]


store = InMemoryPromotionStore()


def ensure_tool_admin(x_role: Optional[str]) -> None:
    if (x_role or "").strip().lower() != "tool_admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only Tool Admin can register promotable types",
        )


@app.put("/apps/{appKey}/promotable-types/{itemType}", response_model=PromoteTypeResponse)
def put_promotable_type(
    request: PromoteTypeRegistrationRequest,
    appKey: str = Path(..., min_length=1),
    itemType: str = Path(..., min_length=1),
    x_role: Optional[str] = Header(default=None, alias="X-Role"),
) -> PromoteTypeResponse:
    ensure_tool_admin(x_role)
    store.register_promotable_type(appKey.strip(), itemType.strip(), request.enabled)
    return PromoteTypeResponse(appKey=appKey.strip(), itemType=itemType.strip(), enabled=request.enabled)


@app.get("/apps/{appKey}/promotable-types", response_model=List[PromoteTypeResponse])
def get_promotable_types(appKey: str = Path(..., min_length=1)) -> List[PromoteTypeResponse]:
    app_types = store.get_promotable_types(appKey.strip())
    return [
        PromoteTypeResponse(appKey=appKey.strip(), itemType=item_type, enabled=enabled)
        for item_type, enabled in sorted(app_types.items())
    ]


@app.get("/apps/{appKey}/promotable-types/{itemType}", response_model=PromoteTypeResponse)
def get_promotable_type(appKey: str = Path(..., min_length=1), itemType: str = Path(..., min_length=1)) -> PromoteTypeResponse:
    enabled = store.get_promotable_type(appKey.strip(), itemType.strip())
    if enabled is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Promotable type is not registered")
    return PromoteTypeResponse(appKey=appKey.strip(), itemType=itemType.strip(), enabled=enabled)


@app.post("/promotions", response_model=PromotionResponse, status_code=status.HTTP_201_CREATED)
def create_promotion(request: PromotionCreateRequest) -> PromotionResponse:
    try:
        promotion = store.promote(request)
    except DatabaseRefusedError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    return PromotionResponse(
        promotionId=promotion.promotion_id,
        appKey=promotion.app_key,
        itemType=promotion.item_type,
        itemId=promotion.item_id,
        fromWorkspaceId=promotion.from_workspace_id,
        toWorkspaceId=promotion.to_workspace_id,
        requestedBy=promotion.requested_by,
        promotedAt=promotion.promoted_at,
        status=promotion.status,
    )


@app.get("/workspaces/{workspaceId}/promotions", response_model=PromotionHistoryResponse)
def get_workspace_promotions(workspaceId: str = Path(..., min_length=1)) -> PromotionHistoryResponse:
    promotions = [
        PromotionResponse(
            promotionId=record.promotion_id,
            appKey=record.app_key,
            itemType=record.item_type,
            itemId=record.item_id,
            fromWorkspaceId=record.from_workspace_id,
            toWorkspaceId=record.to_workspace_id,
            requestedBy=record.requested_by,
            promotedAt=record.promoted_at,
            status=record.status,
        )
        for record in store.get_workspace_history(workspaceId.strip())
    ]
    return PromotionHistoryResponse(workspaceId=workspaceId.strip(), promotions=promotions)


@app.get("/health")
def health() -> Dict[str, str]:
    return {"status": "ok"}
