import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import Optional

from sqlalchemy import Boolean, Integer, String, Text, DateTime, ForeignKey, Numeric, func, CheckConstraint, JSON, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.dialects.postgresql import UUID

from app.database import Base


class PricelistUpload(Base):
    __tablename__ = "pricelist_uploads"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    project_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("projects.id", ondelete="CASCADE"))
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    supplier_label: Mapped[str] = mapped_column(String(255), default="", server_default="")
    file_path: Mapped[str] = mapped_column(String(500), nullable=False)
    structure_json: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    project: Mapped["Project"] = relationship(back_populates="pricelist_uploads")  # type: ignore[name-defined]
    matches: Mapped[list["PricelistMatch"]] = relationship(
        back_populates="pricelist_upload", cascade="all, delete-orphan", passive_deletes=True
    )


class PricelistMatch(Base):
    __tablename__ = "pricelist_matches"
    __table_args__ = (
        CheckConstraint("confidence >= 0 AND confidence <= 1", name="ck_confidence_range"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    project_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    pricelist_upload_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("pricelist_uploads.id", ondelete="CASCADE"), nullable=True, index=True
    )
    material_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("materials.id", ondelete="CASCADE"))
    supplier_name: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    supplier_price: Mapped[Optional[Decimal]] = mapped_column(Numeric(15, 2), nullable=True)
    confidence: Mapped[Decimal] = mapped_column(Numeric(3, 2), default=0)  # 0.00 to 1.00
    status: Mapped[str] = mapped_column(String(20), default="pending")
    unit_mismatch: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    is_selected: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    project: Mapped["Project"] = relationship(back_populates="pricelist_matches")  # type: ignore[name-defined]
    material: Mapped["Material"] = relationship(back_populates="pricelist_matches")  # type: ignore[name-defined]
    pricelist_upload: Mapped[Optional["PricelistUpload"]] = relationship(back_populates="matches")


class SupplierPriceLibrary(Base):
    """User-level supplier price cache. Stores confirmed prices to skip LLM on repeat materials."""
    __tablename__ = "supplier_price_library"
    __table_args__ = (
        UniqueConstraint("user_id", "normalized_name", "unit", name="uq_supplier_lib_user_name_unit"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True)
    normalized_name: Mapped[str] = mapped_column(Text, nullable=False)
    supplier_name: Mapped[str] = mapped_column(Text, nullable=False)
    unit: Mapped[str] = mapped_column(String(50), default="")
    price: Mapped[Decimal] = mapped_column(Numeric(15, 2), nullable=False)
    source: Mapped[str] = mapped_column(String(255), default="")  # e.g. "pricelist: filename.xlsx" or "manual"
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class MappingTask(Base):
    """Persistent state for asynchronous AI mapping tasks (supplier & contractor)."""
    __tablename__ = "mapping_tasks"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    project_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("projects.id", ondelete="CASCADE"), index=True
    )
    task_type: Mapped[str] = mapped_column(String(20), default="supplier", nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="running", nullable=False)
    progress: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    total: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    matches_json: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        server_default=func.now(),
        onupdate=func.now(),
    )
