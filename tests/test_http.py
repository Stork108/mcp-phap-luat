"""Chế độ HTTP (cloud): lỗi 421 Host, token cố định, OAuth cho connector claude.ai, kho chỉ đọc."""

import base64
import hashlib
import secrets
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest
from starlette.testclient import TestClient

from phapluat.cli import main, nhap_tep
from phapluat.db import connect

FIX = Path(__file__).parent / "fixtures" / "mau_nghi_dinh.txt"
TOKEN = "t" * 32
MAT_KHAU = "mat-khau-thu-nghiem-123"
URL = "https://phap-luat-abc.a.run.app"
HOST = "phap-luat-abc.a.run.app"

KHOI_TAO = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "initialize",
    "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "kiem-thu", "version": "1"}},
}
GOI_CONG_CU = {
    "jsonrpc": "2.0",
    "id": 2,
    "method": "tools/call",
    "params": {"name": "kiem_tra_hieu_luc", "arguments": {"danh_sach_so_ky_hieu": ["999/2099/NĐ-CP"]}},
}
HDR = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json", "Host": HOST}


@pytest.fixture()
def kho(tmp_path, monkeypatch):
    goc = tmp_path / "goc.db"
    c = connect(goc)
    nhap_tep(c, str(FIX), {"tinh_trang_nguon": "Còn hiệu lực", "nguon": "kiem-thu"})
    c.close()
    dg = tmp_path / "dong-goi" / "phapluat.db"
    assert main(["--db", str(goc), "dong-goi", str(dg)]) == 0
    monkeypatch.setenv("PHAPLUAT_DB", str(dg))
    monkeypatch.setenv("PHAPLUAT_CHI_DOC", "1")
    monkeypatch.setenv("PHAPLUAT_TOKEN", TOKEN)
    from phapluat import server

    monkeypatch.setattr(server, "_conn", None)
    return dg


def _client(monkeypatch, oauth: bool):
    if oauth:
        monkeypatch.setenv("PHAPLUAT_MAT_KHAU", MAT_KHAU)
        monkeypatch.setenv("PHAPLUAT_URL", URL)
    else:
        monkeypatch.delenv("PHAPLUAT_MAT_KHAU", raising=False)
    from phapluat.server import tao_ung_dung_http

    return TestClient(tao_ung_dung_http(), base_url=URL, follow_redirects=False)


def _goi(c, token):
    r = c.post("/mcp", json=KHOI_TAO, headers={**HDR, "Authorization": f"Bearer {token}"})
    assert r.status_code == 200, r.text
    r = c.post("/mcp", json=GOI_CONG_CU, headers={**HDR, "Authorization": f"Bearer {token}"})
    assert r.status_code == 200, r.text
    return r.text


def test_dong_goi_chi_doc(kho):
    c = connect(kho, read_only=True)
    assert c.execute("SELECT count(*) FROM documents").fetchone()[0] == 1
    assert c.execute("PRAGMA journal_mode").fetchone()[0] != "wal"
    with pytest.raises(Exception):
        c.execute("DELETE FROM documents")
    assert not Path(str(kho) + "-wal").exists()
    # các công cụ tìm kiếm dùng bảng tạm: vẫn chạy được trên kho chỉ đọc
    from phapluat import tools

    assert "999/2099/NĐ-CP" in tools.tim_van_ban(c, "trợ cấp thôi việc")
    assert "Điều 3" in tools.tra_cuu_tuan_thu(c, "NLĐ được trợ cấp thôi việc")


@pytest.mark.parametrize("oauth", [False, True])
def test_token_co_dinh_qua_ten_mien_khong_loi_421(kho, monkeypatch, oauth):
    with _client(monkeypatch, oauth) as c:
        r = c.post("/mcp", json=KHOI_TAO, headers=HDR)
        assert r.status_code == 401
        r = c.post("/mcp", json=KHOI_TAO, headers={**HDR, "Authorization": "Bearer sai"})
        assert r.status_code == 401
        assert "999/2099/NĐ-CP" in _goi(c, TOKEN)


def test_oauth_tron_quy_trinh(kho, monkeypatch):
    with _client(monkeypatch, oauth=True) as c:
        r = c.post("/mcp", json=KHOI_TAO, headers=HDR)
        assert r.status_code == 401
        assert "resource_metadata" in r.headers.get("www-authenticate", "")
        md = c.get("/.well-known/oauth-authorization-server").json()
        assert md["issuer"].rstrip("/") == URL
        assert md["registration_endpoint"].startswith(URL)

        ru = "https://claude.ai/api/mcp/auth_callback"
        r = c.post("/register", json={"redirect_uris": ["https://ke-xau.example/cb"], "client_name": "x"})
        assert r.status_code == 400
        reg = c.post(
            "/register",
            json={"redirect_uris": [ru], "client_name": "Claude", "token_endpoint_auth_method": "client_secret_post",
                  "grant_types": ["authorization_code", "refresh_token"], "response_types": ["code"]},
        ).json()
        cid, bi_mat = reg["client_id"], reg["client_secret"]

        verifier = secrets.token_urlsafe(48)
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
        r = c.get("/authorize", params={"response_type": "code", "client_id": cid, "redirect_uri": ru,
                                         "code_challenge": challenge, "code_challenge_method": "S256",
                                         "state": "s1"})
        assert r.status_code == 302, r.text
        dn = urlsplit(r.headers["location"])
        assert dn.path == "/dang-nhap"
        yc = parse_qs(dn.query)["yc"][0]
        trang = c.get("/dang-nhap", params={"yc": yc})
        assert trang.status_code == 200 and "Claude" in trang.text

        r = c.post("/dang-nhap", data={"yc": yc, "mat_khau": "sai-mat-khau"})
        assert r.status_code == 401
        r = c.post("/dang-nhap", data={"yc": yc, "mat_khau": MAT_KHAU})
        assert r.status_code == 302
        ve = urlsplit(r.headers["location"])
        assert f"{ve.scheme}://{ve.netloc}{ve.path}" == ru
        q = parse_qs(ve.query)
        assert q["state"] == ["s1"]
        ma = q["code"][0]

        form = {"grant_type": "authorization_code", "code": ma, "redirect_uri": ru, "client_id": cid,
                "client_secret": bi_mat, "code_verifier": verifier}
        r = c.post("/token", data=form)
        assert r.status_code == 200, r.text
        tk = r.json()
        # mã chỉ dùng một lần
        assert c.post("/token", data=form).status_code == 400
        assert "999/2099/NĐ-CP" in _goi(c, tk["access_token"])

        r = c.post("/token", data={"grant_type": "refresh_token", "refresh_token": tk["refresh_token"],
                                   "client_id": cid, "client_secret": bi_mat})
        assert r.status_code == 200, r.text
        assert "999/2099/NĐ-CP" in _goi(c, r.json()["access_token"])
        # bí mật client sai
        r = c.post("/token", data={"grant_type": "refresh_token", "refresh_token": tk["refresh_token"],
                                   "client_id": cid, "client_secret": "sai"})
        assert r.status_code == 401


def test_oauth_khoa_sau_nhieu_lan_sai(kho, monkeypatch):
    from phapluat.oauth import SAI_TOI_DA

    with _client(monkeypatch, oauth=True) as c:
        ru = "https://claude.ai/api/mcp/auth_callback"
        cid = c.post("/register", json={"redirect_uris": [ru], "token_endpoint_auth_method": "none"}).json()[
            "client_id"]
        r = c.get("/authorize", params={"response_type": "code", "client_id": cid, "redirect_uri": ru,
                                         "code_challenge": "x" * 43, "code_challenge_method": "S256"})
        yc = parse_qs(urlsplit(r.headers["location"]).query)["yc"][0]
        for _ in range(SAI_TOI_DA):
            c.post("/dang-nhap", data={"yc": yc, "mat_khau": "sai"})
        r = c.post("/dang-nhap", data={"yc": yc, "mat_khau": MAT_KHAU})
        assert r.status_code == 429


def test_token_gia_mao_bi_tu_choi(kho, monkeypatch):
    with _client(monkeypatch, oauth=True) as c:
        r = c.post("/mcp", json=KHOI_TAO, headers={**HDR, "Authorization": "Bearer abc.def"})
        assert r.status_code == 401
