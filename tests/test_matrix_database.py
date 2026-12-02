"""Проверки Flask API и операций SQLAlchemy на PostgreSQL."""

import os
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from sqlalchemy.schema import CreateSchema, DropSchema

from src.matrix_database import Base, Cell, Matrix, Operation
from src.matrix_web import create_app

API = "/api/operations"
GRID = [[3, 4], [-2, 1], [8, 2]]


@pytest.fixture
def database():
    url = os.environ.get("MATRIX_TEST_DATABASE_URL")
    if not url:
        pytest.skip("Не задана переменная MATRIX_TEST_DATABASE_URL")
    schema = f"matrix_lr5_test_{uuid4().hex}"
    engine = create_engine(url)
    isolated = engine.execution_options(schema_translate_map={None: schema})
    with engine.begin() as conn:
        conn.execute(CreateSchema(schema))
    try:
        Base.metadata.create_all(isolated)
        yield isolated
    finally:
        with engine.begin() as conn:
            conn.execute(DropSchema(schema, cascade=True))
        engine.dispose()


@pytest.fixture
def client(database):
    app = create_app(database)
    app.testing = True
    return app.test_client()


def save(client, title="Проверка", grid=GRID):
    return client.post(API, json={"title": title, "matrix": grid})


def counts(database):
    with Session(database) as session:
        return [
            session.scalar(select(func.count()).select_from(model))
            for model in (Operation, Matrix, Cell)
        ]


def test_create_and_read_persisted_matrix(client, database):
    created = save(client)
    assert created.status_code == 201
    read = client.get(created.headers["Location"])
    assert read.status_code == 200
    assert read.json["input_matrix"] == GRID
    assert read.json["result"]["matrix"] == [[3, 4], [8, 2], [-2, 1]]
    assert read.json["result"]["min_row"] == 1
    assert read.json["result"]["max_row"] == 2
    assert counts(database) == [1, 1, 6]


def test_filter_and_sort_history(client):
    save(client, "Бета", [[1]])
    save(client, "Альфа", [[3], [8]])
    save(client, "Альфа 3", [[2]])
    listed = client.get(API, query_string={"sort": "oldest"})
    assert [entry["title"] for entry in listed.json] == [
        "Бета", "Альфа", "Альфа 3",
    ]
    listed = client.get(API, query_string={"q": "АЛЬФА", "sort": "title"})
    assert [entry["title"] for entry in listed.json] == ["Альфа", "Альфа 3"]
    listed = client.get(API, query_string={"q": "альфа", "rows": 2})
    assert [entry["title"] for entry in listed.json] == ["Альфа"]


def test_update_replaces_cells_without_leaving_orphans(client, database):
    created = save(client)
    url = created.headers["Location"]
    updated = client.put(url, json={"title": "Изменено", "matrix": [[7.5]]})
    assert updated.status_code == 200
    assert updated.json["id"] == created.json["id"]
    assert updated.json["created_at"] == created.json["created_at"]
    assert client.get(url).json["result"]["matrix"] == [[7.5]]
    assert counts(database) == [1, 1, 1]


def test_delete_removes_operation_matrix_and_cells(client, database):
    url = save(client).headers["Location"]
    assert client.delete(url).status_code == 204
    assert client.get(url).status_code == 404
    assert client.delete(url).status_code == 404
    assert counts(database) == [0, 0, 0]


def test_invalid_input_is_rejected_without_writing(client, database):
    assert save(client, grid=[[1, 2], [3]]).status_code == 400
    assert save(client, grid=[[True]]).status_code == 400
    assert save(client, title=" ").status_code == 400
    assert counts(database) == [0, 0, 0]
    url = save(client).headers["Location"]
    invalid = client.put(url, json={"title": "Изменено", "matrix": []})
    assert invalid.status_code == 400
    assert client.get(url).json["title"] == "Проверка"
    assert counts(database) == [1, 1, 6]


def test_foreign_key_prevents_orphan_cell(database):
    with pytest.raises(IntegrityError):
        with Session(database) as session, session.begin():
            session.add(Cell(matrix_id=123, row_index=0, col_index=0, value=1))
    assert counts(database) == [0, 0, 0]


def test_dashboard_and_openapi_are_available(client):
    assert client.get("/").status_code == 200
    assert client.get("/swagger").status_code == 200
    spec = client.get("/openapi.json").json
    assert "post" in spec["paths"][API]
    assert {"get", "put", "delete"} <= spec["paths"][f"{API}/{{id}}"].keys()
