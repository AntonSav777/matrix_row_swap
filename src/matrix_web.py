"""Веб-панель истории обработки матриц и REST API."""

from flask import Flask, jsonify, render_template, request, send_from_directory
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from src.matrix_database import (
    Matrix, Operation, database_engine, find_operation, make_operation,
    operation_details,
)


def create_app(engine=None):
    app = Flask(__name__, template_folder="matrix_templates",
                static_folder="matrix_static")
    app.config["MAX_CONTENT_LENGTH"] = 256 * 1024
    app.json.ensure_ascii = False
    if engine is None:
        engine = database_engine()

    @app.get("/")
    def dashboard():
        return render_template("index.html")

    @app.get("/openapi.json")
    def openapi():
        return send_from_directory(app.static_folder, "openapi.json")

    @app.get("/swagger")
    def swagger():
        return render_template("swagger.html")

    @app.errorhandler(ValueError)
    def invalid_data(error):
        return jsonify(error=str(error)), 400

    @app.errorhandler(413)
    def too_large(_error):
        return jsonify(error="Размер запроса превышает 256 КиБ."), 413

    @app.get("/api/operations")
    def list_operations():
        title = request.args.get("q", "").strip()
        rows = request.args.get("rows", "")
        ordering = {
            "newest": (Operation.created_at.desc(), Operation.id.desc()),
            "oldest": (Operation.created_at, Operation.id),
            "title": (func.lower(Operation.title), Operation.id),
        }.get(request.args.get("sort", "newest"))
        if ordering is None:
            raise ValueError("Неизвестный порядок сортировки.")
        statement = (
            select(Operation.id, Operation.title, Operation.created_at,
                   Matrix.row_count, Matrix.column_count)
            .join(Operation.matrix)
            .order_by(*ordering)
        )
        if title:
            statement = statement.where(
                Operation.title.icontains(title, autoescape=True)
            )
        if rows:
            if not rows.isascii() or not rows.isdecimal():
                raise ValueError("Число строк должно быть целым.")
            count = int(rows)
            if not 1 <= count <= 2_147_483_647:
                raise ValueError("Недопустимое число строк.")
            statement = statement.where(Matrix.row_count == count)
        with Session(engine) as session:
            return jsonify([
                dict(id=id_, title=title, created_at=date.isoformat(),
                     row_count=rows, column_count=cols)
                for id_, title, date, rows, cols in session.execute(statement)
            ])

    @app.post("/api/operations")
    def create_operation():
        operation = operation_from_request()
        with Session(engine) as session, session.begin():
            session.add(operation)
            session.flush()
            return jsonify(operation_details(operation)), 201, {
                "Location": f"/api/operations/{operation.id}"
            }

    @app.get("/api/operations/<int:operation_id>")
    def get_operation(operation_id):
        with Session(engine) as session:
            operation = find_operation(session, operation_id)
            if operation is None:
                return missing_operation()
            return jsonify(operation_details(operation))

    @app.put("/api/operations/<int:operation_id>")
    def update_operation(operation_id):
        replacement = operation_from_request()
        with Session(engine) as session, session.begin():
            operation = locked_operation(session, operation_id)
            if operation is None:
                return missing_operation()
            previous_id = operation.matrix_id
            operation.title = replacement.title
            operation.matrix = replacement.matrix
            session.flush()
            session.execute(delete(Matrix).where(Matrix.id == previous_id))
            return jsonify(operation_details(operation))

    @app.delete("/api/operations/<int:operation_id>")
    def delete_operation(operation_id):
        with Session(engine) as session, session.begin():
            operation = locked_operation(session, operation_id)
            if operation is None:
                return missing_operation()
            statement = delete(Matrix).where(Matrix.id == operation.matrix_id)
            session.execute(statement)
            return "", 204

    return app


def operation_from_request():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        raise ValueError("Ожидается объект JSON с полями title и matrix.")
    return make_operation(payload.get("title"), payload.get("matrix"))


def locked_operation(session, operation_id):
    return session.get(Operation, operation_id, with_for_update=True)


def missing_operation():
    return jsonify(error="Операция не найдена."), 404
