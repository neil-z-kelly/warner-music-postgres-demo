import os

from flask import Flask, abort, redirect, render_template, url_for

from db_oracle import OracleRepo
from db_postgres import PostgresRepo

app = Flask(__name__)


def get_repo():
    backend = os.environ.get("DB_BACKEND", "oracle").lower()
    if backend == "oracle":
        return OracleRepo()
    if backend == "postgres":
        return PostgresRepo()
    raise RuntimeError(f"unsupported DB_BACKEND: {backend}")


@app.context_processor
def inject_backend():
    repo = get_repo()
    return {"backend_key": repo.backend_key, "backend_label": repo.backend_label}


@app.route("/")
def index():
    repo = get_repo()
    periods = repo.periods()
    return redirect(url_for("period", period=periods[0]))


@app.route("/period/<period>")
def period(period):
    repo = get_repo()
    return render_template(
        "index.html",
        periods=repo.periods(),
        period=period,
        statements=repo.statements(period),
    )


@app.route("/statement/<int:statement_id>")
def statement(statement_id):
    repo = get_repo()
    head, lines = repo.statement(statement_id)
    if head is None:
        abort(404)
    return render_template("statement.html", head=head, lines=lines)


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", "8080")))
