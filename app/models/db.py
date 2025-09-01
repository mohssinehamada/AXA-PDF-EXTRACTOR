from __future__ import annotations

import os
import pathlib
from contextlib import contextmanager
from datetime import datetime
from typing import Generator

from dotenv import load_dotenv
from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text, create_engine, text
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, relationship, sessionmaker

load_dotenv()

DEFAULT_DB_URL = "sqlite:///./data/app.db"
DATABASE_URL = os.getenv("DATABASE_URL", DEFAULT_DB_URL)

# Ensure data directory exists for SQLite file URLs like sqlite:///./data/app.db
if DATABASE_URL.startswith("sqlite"):
    db_path = DATABASE_URL.split("sqlite:///")[-1]
    if db_path:
        data_dir = pathlib.Path(db_path).parent
        data_dir.mkdir(parents=True, exist_ok=True)


class Base(DeclarativeBase):
    pass


engine = create_engine(DATABASE_URL, echo=False, future=True)
SessionLocal = sessionmaker(bind=engine, class_=Session, expire_on_commit=False, future=True)


class Document(Base):
    __tablename__ = "documents"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    filename: Mapped[str] = mapped_column(String(512), nullable=False)
    uploaded_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)
    processed_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)
    ocr_used: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    status: Mapped[str] = mapped_column(String(64), default="completed", nullable=False)

    # Enriched metadata
    sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    pages: Mapped[int | None] = mapped_column(Integer, nullable=True)
    runtime_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    config_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    config_version: Mapped[str | None] = mapped_column(String(32), nullable=True)

    extractions: Mapped[list[Extraction]] = relationship("Extraction", back_populates="document", cascade="all, delete-orphan")


class Extraction(Base):
    __tablename__ = "extractions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    document_id: Mapped[int] = mapped_column(Integer, ForeignKey("documents.id", ondelete="CASCADE"), nullable=False)
    field: Mapped[str] = mapped_column(String(128), nullable=False)
    value: Mapped[str] = mapped_column(Text, nullable=False)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    page_no: Mapped[int | None] = mapped_column(Integer, nullable=True)

    # Method and optional text span
    method: Mapped[str | None] = mapped_column(String(32), nullable=True)
    span_start: Mapped[int | None] = mapped_column(Integer, nullable=True)
    span_end: Mapped[int | None] = mapped_column(Integer, nullable=True)

    document: Mapped[Document] = relationship("Document", back_populates="extractions")


class Config(Base):
    __tablename__ = "configs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False, unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)
    json_blob: Mapped[str] = mapped_column(Text, nullable=False)


def _apply_schema_upgrades() -> None:
    """Best-effort SQLite in-place upgrades for added columns."""
    if not DATABASE_URL.startswith("sqlite"):
        return
    with engine.connect() as conn:
        # documents table
        cols = {row[1] for row in conn.exec_driver_sql("PRAGMA table_info(documents)").fetchall()}
        add_doc_cols: list[str] = []
        if "processed_at" not in cols:
            add_doc_cols.append("ALTER TABLE documents ADD COLUMN processed_at DATETIME")
        if "sha256" not in cols:
            add_doc_cols.append("ALTER TABLE documents ADD COLUMN sha256 VARCHAR(64)")
        if "pages" not in cols:
            add_doc_cols.append("ALTER TABLE documents ADD COLUMN pages INTEGER")
        if "runtime_ms" not in cols:
            add_doc_cols.append("ALTER TABLE documents ADD COLUMN runtime_ms INTEGER")
        if "config_name" not in cols:
            add_doc_cols.append("ALTER TABLE documents ADD COLUMN config_name VARCHAR(128)")
        if "config_version" not in cols:
            add_doc_cols.append("ALTER TABLE documents ADD COLUMN config_version VARCHAR(32)")
        for stmt in add_doc_cols:
            conn.exec_driver_sql(stmt)

        # extractions table
        ecols = {row[1] for row in conn.exec_driver_sql("PRAGMA table_info(extractions)").fetchall()}
        add_ext_cols: list[str] = []
        if "method" not in ecols:
            add_ext_cols.append("ALTER TABLE extractions ADD COLUMN method VARCHAR(32)")
        if "span_start" not in ecols:
            add_ext_cols.append("ALTER TABLE extractions ADD COLUMN span_start INTEGER")
        if "span_end" not in ecols:
            add_ext_cols.append("ALTER TABLE extractions ADD COLUMN span_end INTEGER")
        for stmt in add_ext_cols:
            conn.exec_driver_sql(stmt)


def init_db() -> None:
    Base.metadata.create_all(bind=engine)
    _apply_schema_upgrades()


@contextmanager
def get_session() -> Generator[Session, None, None]:
    session = SessionLocal()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
