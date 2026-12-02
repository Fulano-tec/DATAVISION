"""Fixtures de integração: SQLite em memória + armazenamento temporário (nenhum serviço externo)."""
import os
import tempfile

_TMP = tempfile.mkdtemp(prefix="datavision-tests-")
os.environ.update({"DATABASE_URL": "sqlite://", "SECRET_KEY": "k" * 48, "STORAGE_DIR": _TMP,
                   "ENVIRONMENT": "development", "AI_PROVIDER": "", "AI_API_KEY": "", "AI_MODEL": ""})

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

import app.models  # noqa: E402,F401
from app.database.base import Base  # noqa: E402
from app.database.connection import get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.services import authentication_service  # noqa: E402

SALES_CSV = (
    "Produto,Categoria,Preço,Quantidade,Data\n"
    "Caneta,Papelaria,\"2,50\",10,05/01/2024\n"
    "Caderno,Papelaria,\"15,90\",4,20/01/2024\n"
    "Mouse,Informática,\"49,90\",3,10/02/2024\n"
    "Teclado,Informática,\"89,00\",2,15/02/2024\n"
    "Caneta,Papelaria,\"2,50\",20,03/03/2024\n"
    "Mouse,Informática,\"49,90\",5,28/03/2024\n"
    "Mouse,Informática,\"49,90\",5,28/03/2024\n"
).encode("utf-8")


@pytest.fixture()
def client():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def override():
        db = Session()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override
    authentication_service.limiter._fails.clear()
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()
    Base.metadata.drop_all(engine)


def make_user(client, email="ana@example.com", password="Senha1234"):
    r = client.post("/api/auth/register", json={"email": email, "password": password, "full_name": "Ana Teste"})
    assert r.status_code == 201, r.text
    r = client.post("/api/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def upload_csv(client, headers, content=SALES_CSV, filename="vendas.csv"):
    return client.post("/api/datasets/upload", headers=headers, files={"file": (filename, content, "text/csv")})


def import_dataset(client, headers, content=SALES_CSV):
    r = upload_csv(client, headers, content)
    assert r.status_code == 201, r.text
    ds_id = r.json()["dataset"]["id"]
    r = client.post(f"/api/datasets/{ds_id}/confirm", headers=headers, json={})
    assert r.status_code == 200, r.text
    return ds_id


@pytest.fixture()
def auth(client):
    return make_user(client)
