"""Хранилище истории обработки матриц в PostgreSQL."""

import os
from datetime import datetime

from sqlalchemy import (
    CheckConstraint, DateTime, Double, ForeignKey, String, create_engine,
    func, select,
)
from sqlalchemy.orm import (
    DeclarativeBase, Mapped, Session, joinedload, mapped_column, relationship,
)

from src.processing_module import swap_extreme_rows


class Base(DeclarativeBase):
    pass


class Matrix(Base):
    __tablename__ = "matrices"
    __table_args__ = (
        CheckConstraint("row_count > 0"),
        CheckConstraint("column_count > 0"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    row_count: Mapped[int]
    column_count: Mapped[int]
    cells: Mapped[list["Cell"]] = relationship(
        cascade="all, delete-orphan",
        order_by=lambda: (Cell.row_index, Cell.col_index),
    )

    def as_grid(self):
        grid = [[] for _ in range(self.row_count)]
        for cell in self.cells:
            grid[cell.row_index].append(cell.value)
        return grid


class Cell(Base):
    __tablename__ = "matrix_cells"
    __table_args__ = (CheckConstraint("row_index >= 0 AND col_index >= 0"),)

    matrix_id: Mapped[int] = mapped_column(
        ForeignKey("matrices.id", ondelete="CASCADE"), primary_key=True,
    )
    row_index: Mapped[int] = mapped_column(primary_key=True)
    col_index: Mapped[int] = mapped_column(primary_key=True)
    value: Mapped[float] = mapped_column(Double)


class Operation(Base):
    __tablename__ = "operations"

    id: Mapped[int] = mapped_column(primary_key=True)
    matrix_id: Mapped[int] = mapped_column(
        ForeignKey("matrices.id", ondelete="CASCADE"), unique=True,
    )
    title: Mapped[str] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(),
    )
    matrix: Mapped[Matrix] = relationship()


def database_engine():
    return create_engine(os.environ["MATRIX_DATABASE_URL"], pool_pre_ping=True)


def build_matrix(grid):
    swap_extreme_rows(grid)
    return Matrix(
        row_count=len(grid),
        column_count=len(grid[0]),
        cells=[
            Cell(row_index=row, col_index=col, value=value)
            for row, values in enumerate(grid)
            for col, value in enumerate(values)
        ],
    )


def make_operation(title, grid):
    if not isinstance(title, str) or not 1 <= len(title.strip()) <= 100:
        raise ValueError("Название должно содержать от 1 до 100 символов.")
    return Operation(title=title.strip(), matrix=build_matrix(grid))


def find_operation(session, operation_id):
    return session.scalars(
        select(Operation)
        .where(Operation.id == operation_id)
        .options(joinedload(Operation.matrix).joinedload(Matrix.cells))
    ).unique().one_or_none()


def operation_details(operation):
    grid = operation.matrix.as_grid()
    return {
        "id": operation.id,
        "title": operation.title,
        "created_at": operation.created_at.isoformat(),
        "input_matrix": grid,
        "result": swap_extreme_rows(grid),
    }


def demo(session: Session):
    for title, grid in (
        ("Экстремумы в разных строках", [[3, 4], [-2, 1], [8, 2]]),
        ("Экстремумы в одной строке", [[-5, 9], [2, 3]]),
        ("Одна ячейка", [[7.5]]),
    ):
        operation = session.scalar(
            select(Operation).where(Operation.title == title)
        )
        if operation is None:
            operation = make_operation(title, grid)
            session.add(operation)
            session.flush()
        saved = find_operation(session, operation.id)
        details = operation_details(saved)
        print(f'{details["id"]}. {title}')
        print(f'   Вход: {details["input_matrix"]}')
        print(f'   Результат: {details["result"]["matrix"]}')
