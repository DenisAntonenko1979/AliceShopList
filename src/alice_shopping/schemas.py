from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class CreateItemBody(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    quantity: float | None = Field(default=None, gt=0)
    unit: str | None = Field(default=None, max_length=16)
    category: str | None = None
    note: str | None = Field(default=None, max_length=300)
    added_by: str | None = None
    list_id: int | None = None


class QuickAddBody(BaseModel):
    text: str = Field(min_length=1, max_length=500)
    use_ai: bool = True
    added_by: str | None = None
    list_id: int | None = None


class CreateListBody(BaseModel):
    title: str | None = Field(default=None, max_length=120)
    close_previous: bool = True
    carry_over_unchecked: bool = False


class RenameListBody(BaseModel):
    title: str = Field(min_length=1, max_length=120)


class CompleteListBody(BaseModel):
    carry_over_unchecked: bool = False
    new_title: str | None = Field(default=None, max_length=120)


class UpdateItemBody(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    quantity: float | None = Field(default=None, gt=0)
    unit: str | None = Field(default=None, max_length=16)
    category: str | None = None
    note: str | None = Field(default=None, max_length=300)
    price: float | None = Field(default=None, ge=0)
    store: str | None = Field(default=None, max_length=80)
    checked: bool | None = None


class TelegramSyncBody(BaseModel):
    force_new: bool = False


class UpdateCatalogBody(BaseModel):
    display_name: str | None = Field(default=None, min_length=1, max_length=200)
    default_qty: float | None = Field(default=None, gt=0)
    default_unit: str | None = Field(default=None, max_length=16)
    category: str | None = None
    default_note: str | None = Field(default=None, max_length=300)
    aliases: list[str] | None = None
    is_packaged: bool | None = None
    price_mode: str | None = Field(default=None, max_length=16)
    preferred_sku: str | None = Field(default=None, max_length=200)
    last_price: float | None = Field(default=None, ge=0)
    clear_price: bool = False


class MergeCatalogBody(BaseModel):
    source_id: int
    target_id: int


class UpdateHistoryBody(BaseModel):
    price: float | None = Field(default=None, ge=0)
    clear_price: bool = False
    quantity: float | None = Field(default=None, gt=0)
    unit: str | None = Field(default=None, max_length=16)
    note: str | None = Field(default=None, max_length=300)
    store: str | None = Field(default=None, max_length=80)


class GenerateRecipeBody(BaseModel):
    query: str = Field(min_length=2, max_length=300)
    servings: int = Field(default=4, ge=1, le=30)


class SaveRecipeBody(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str = ""
    servings: int = Field(default=4, ge=1, le=50)
    prep_minutes: int = Field(default=30, ge=1, le=600)
    kcal_per_serving: int | None = None
    kcal_per_100g: int | None = None
    protein_g: float | None = None
    fat_g: float | None = None
    carbs_g: float | None = None
    estimated_cost: int | None = None
    is_holiday: bool = False
    ingredients: list[dict[str, Any]] = Field(default_factory=list)
    steps: list[str] = Field(default_factory=list)


class AddIngredientsItem(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    quantity: float = Field(default=1.0, gt=0)
    unit: str = Field(default="шт", max_length=16)
    category: str | None = None
    note: str = ""


class AddIngredientsBody(BaseModel):
    ingredients: list[AddIngredientsItem] = Field(min_length=1)
    list_id: int | None = None
    create_list_title: str | None = Field(default=None, max_length=120)
    close_previous: bool = False
    added_by: str | None = None


class HolidayMenuBody(BaseModel):
    occasion: str = Field(default="Новый год", max_length=120)
    guests: int = Field(default=6, ge=1, le=40)
    style: str = Field(default="Классический праздничный стол", max_length=120)
    wishes: str = Field(default="", max_length=400)


class NutritionQueryBody(BaseModel):
    product: str = Field(min_length=1, max_length=160)


class ReceiptScanBody(BaseModel):
    image_base64: str = Field(min_length=20)
    mime_type: str = Field(default="image/jpeg", max_length=64)
    list_id: int | None = None


class ReceiptApplyLine(BaseModel):
    clean_name: str = Field(min_length=1, max_length=200)
    quantity: float = Field(default=1.0, gt=0)
    unit: str = Field(default="шт", max_length=16)
    category: str = "other"
    price: float | None = Field(default=None, ge=0)
    matched_item_id: int | None = None
    is_packaged: bool = False
    set_as_sku: bool = False
    include: bool = True


class ReceiptApplyBody(BaseModel):
    store: str = Field(default="Magnum", max_length=80)
    list_id: int | None = None
    items: list[ReceiptApplyLine] = Field(default_factory=list)
    added_by: str | None = None


class PriceCompareBody(BaseModel):
    product: str = Field(min_length=1, max_length=180)
    catalog_id: int | None = None
    note: str = Field(default="", max_length=200)
    price_mode: str = Field(default="", max_length=16)
    force_refresh: bool = False


class AnalyzeListBody(BaseModel):
    list_id: int | None = None
    force_refresh: bool = False


class MagnumPromosBody(BaseModel):
    items: list[str] | None = None
    list_id: int | None = None
    force_refresh: bool = False


class FavoriteBrandBody(BaseModel):
    brand_title: str = Field(min_length=1, max_length=200)
    product_name: str = Field(default="", max_length=180)
    catalog_id: int | None = None
    note: str = Field(default="", max_length=200)
