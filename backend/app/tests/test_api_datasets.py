import io
import os

from openpyxl import Workbook, load_workbook

from app.core.config import settings
from app.tests.conftest import SALES_CSV, import_dataset, make_user, upload_csv


def test_upload_preview_confirm_flow(client, auth):
    r = upload_csv(client, auth)
    assert r.status_code == 201
    body = r.json()
    assert body["dataset"]["status"] == "pending" and body["dataset"]["row_count"] == 7
    types = {c["name"]: c["dtype"] for c in body["preview"]["columns"]}
    assert types == {"Produto": "text", "Categoria": "text", "Preço": "float", "Quantidade": "integer", "Data": "datetime"}
    ds_id = body["dataset"]["id"]
    # análises exigem confirmação
    assert client.get(f"/api/analytics/{ds_id}/summary", headers=auth).status_code == 409
    r = client.post(f"/api/datasets/{ds_id}/confirm", headers=auth, json={"name": "Vendas 2024"})
    assert r.status_code == 200 and r.json()["status"] == "ready" and r.json()["name"] == "Vendas 2024"
    assert client.post(f"/api/datasets/{ds_id}/confirm", headers=auth, json={}).status_code == 409
    q = client.get(f"/api/datasets/{ds_id}/quality", headers=auth).json()
    assert q["original"]["duplicate_rows"] == 1 and q["original"]["total_rows"] == 7
    p = client.get(f"/api/datasets/{ds_id}/preview?limit=3", headers=auth).json()
    assert len(p["rows"]) == 3 and p["total_rows"] == 7 and p["rows"][0][0] == "Caneta"


def test_type_override_on_confirm(client, auth):
    ds_id = upload_csv(client, auth).json()["dataset"]["id"]
    r = client.post(f"/api/datasets/{ds_id}/confirm", headers=auth, json={"column_types": {"Quantidade": "text"}})
    assert r.status_code == 200
    cols = {c["name"]: c["dtype"] for c in r.json()["columns"]}
    assert cols["Quantidade"] == "text"
    r = client.post(f"/api/datasets/{upload_csv(client, auth).json()['dataset']['id']}/confirm", headers=auth,
                    json={"column_types": {"Inexistente": "text"}})
    assert r.status_code == 422


def test_invalid_uploads_are_rejected_and_logged(client, auth):
    assert upload_csv(client, auth, b"MZ\x90\x00", "programa.exe").status_code == 415
    assert upload_csv(client, auth, b"MZ\x90\x00\x00\x00", "falso.csv").status_code == 400
    assert upload_csv(client, auth, b"", "vazio.csv").status_code == 400
    assert upload_csv(client, auth, b"a,b\n1,2\n1,2,3,4\n", "torto.csv").status_code == 400
    assert upload_csv(client, auth, b"not a zip", "x.xlsx").status_code == 400
    items = client.get("/api/history?kind=imports", headers=auth).json()
    assert len(items) == 5 and all(i["status"] == "failed" for i in items)
    assert client.delete(f"/api/history/imports/{items[0]['id']}", headers=auth).status_code == 204
    assert client.get("/api/datasets", headers=auth).json() == []


def test_upload_size_limit(client, auth, monkeypatch):
    monkeypatch.setattr(settings, "max_upload_mb", 0)
    assert upload_csv(client, auth).status_code == 413


def test_row_limit(client, auth, monkeypatch):
    monkeypatch.setattr(settings, "max_rows", 3)
    r = upload_csv(client, auth)
    assert r.status_code == 400 and "limite" in r.json()["detail"]


def test_xlsx_upload(client, auth):
    wb = Workbook()
    ws = wb.active
    ws.append(["Produto", "Valor"])
    ws.append(["A", 10.5])
    ws.append(["B", 20])
    bio = io.BytesIO()
    wb.save(bio)
    r = client.post("/api/datasets/upload", headers=auth, files={"file": ("p.xlsx", bio.getvalue(), "application/octet-stream")})
    assert r.status_code == 201 and r.json()["dataset"]["file_format"] == "xlsx"


def test_transform_reset_and_history(client, auth):
    ds_id = import_dataset(client, auth)
    r = client.post(f"/api/datasets/{ds_id}/transform", headers=auth, json={"operation": "remove_duplicates", "params": {}})
    assert r.status_code == 200
    out = r.json()
    assert out["transformation"]["rows_before"] == 7 and out["transformation"]["rows_after"] == 6
    assert out["dataset"]["row_count"] == 6 and out["quality"]["duplicate_rows"] == 0
    assert client.get(f"/api/datasets/{ds_id}/preview", headers=auth).json()["total_rows"] == 6
    r = client.post(f"/api/datasets/{ds_id}/transform", headers=auth,
                    json={"operation": "filter_rows", "params": {"column": "Preço", "operator": "gt", "value": "1000"}})
    assert r.status_code == 422  # resultaria em zero registros
    r = client.post(f"/api/datasets/{ds_id}/transform", headers=auth, json={"operation": "fill_missing", "params": {"columns": ["Nada"], "strategy": "mean"}})
    assert r.status_code == 422
    assert client.post(f"/api/datasets/{ds_id}/transform", headers=auth, json={"operation": "drop_table"}).status_code == 422
    hist = client.get(f"/api/datasets/{ds_id}/transformations", headers=auth).json()
    assert [h["operation"] for h in hist] == ["remove_duplicates", "import"]
    r = client.post(f"/api/datasets/{ds_id}/reset", headers=auth)
    assert r.status_code == 200 and r.json()["dataset"]["row_count"] == 7
    q = client.get(f"/api/datasets/{ds_id}/quality", headers=auth).json()
    assert q["current"]["duplicate_rows"] == 1 and q["original"]["duplicate_rows"] == 1


def test_export_csv_xlsx_and_formula_neutralization(client, auth):
    csv = SALES_CSV + b"=HYPERLINK(\"http://evil\"),Papelaria,\"1,00\",1,01/04/2024\n"
    ds_id = import_dataset(client, auth, csv)
    r = client.get(f"/api/datasets/{ds_id}/export?format=csv", headers=auth)
    assert r.status_code == 200 and "attachment" in r.headers["content-disposition"]
    text = r.content.decode("utf-8-sig")
    assert "'=HYPERLINK" in text and "\n=HYPERLINK" not in text
    r = client.get(f"/api/datasets/{ds_id}/export?format=xlsx", headers=auth)
    ws = load_workbook(io.BytesIO(r.content))["Dados"]
    assert ws.max_row == 9 and ws["A1"].value == "Produto"
    assert client.get(f"/api/datasets/{ds_id}/export?format=exe", headers=auth).status_code == 422


def test_delete_removes_database_rows_and_files(client, auth):
    ds_id = import_dataset(client, auth)
    folders = [os.path.join(dp) for dp, dn, fn in os.walk(settings.storage_dir) if ds_id in dp]
    assert folders
    assert client.delete(f"/api/datasets/{ds_id}", headers=auth).status_code == 204
    assert client.get(f"/api/datasets/{ds_id}", headers=auth).status_code == 404
    assert not any(os.path.exists(f) for f in folders)


def test_user_isolation(client):
    a = make_user(client, "a@example.com")
    b = make_user(client, "b@example.com")
    ds_id = import_dataset(client, a)
    rid = client.post("/api/reports", headers=a, json={"dataset_id": ds_id, "title": "Meu relatório"}).json()["id"]
    qid = client.post("/api/ai/query", headers=a, json={"dataset_id": ds_id, "question": "Qual a média de preços?"}).json()["id"]
    assert client.get("/api/datasets", headers=b).json() == []
    probes = [
        ("get", f"/api/datasets/{ds_id}"), ("get", f"/api/datasets/{ds_id}/preview"), ("get", f"/api/datasets/{ds_id}/quality"),
        ("get", f"/api/datasets/{ds_id}/export"), ("get", f"/api/datasets/{ds_id}/transformations"),
        ("delete", f"/api/datasets/{ds_id}"), ("post", f"/api/datasets/{ds_id}/reset"),
        ("get", f"/api/analytics/{ds_id}/summary"), ("get", f"/api/analytics/{ds_id}/charts"),
        ("get", f"/api/reports/{rid}"), ("get", f"/api/reports/{rid}/export"), ("delete", f"/api/reports/{rid}"),
    ]
    for method, path in probes:
        assert getattr(client, method)(path, headers=b).status_code == 404, (method, path)
    assert client.post(f"/api/datasets/{ds_id}/transform", headers=b, json={"operation": "remove_duplicates"}).status_code == 404
    assert client.post(f"/api/analytics/{ds_id}/run", headers=b, json={"kind": "describe"}).status_code == 404
    assert client.post("/api/ai/query", headers=b, json={"dataset_id": ds_id, "question": "Quantos registros?"}).status_code == 404
    assert client.post("/api/reports", headers=b, json={"dataset_id": ds_id, "title": "x"}).status_code == 404
    assert client.get(f"/api/analytics/dashboard?dataset_id={ds_id}", headers=b).status_code == 404
    assert client.get(f"/api/history?kind=transformations&dataset_id={ds_id}", headers=b).status_code == 404
    assert client.get("/api/ai/history", headers=b).json() == [] and client.get("/api/reports", headers=b).json() == []
    # e o dono continua com acesso
    assert client.get(f"/api/datasets/{ds_id}", headers=a).status_code == 200
    assert qid
