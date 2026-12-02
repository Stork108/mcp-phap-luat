"""Xác thực OAuth 2.1 cho connector tùy chỉnh trên claude.ai (web, điện thoại).

Thiết kế cho một người dùng, chạy trên Cloud Run (máy chủ có thể tắt, khởi động lại, chạy nhiều bản):
- Không lưu trạng thái: client_id, mã cấp quyền, access token, refresh token đều là chuỗi có chữ ký HMAC,
  nên vẫn dùng được sau khi máy chủ khởi động lại.
- Bước cấp quyền hiện trang đăng nhập hỏi mật khẩu (PHAPLUAT_MAT_KHAU).
- Khóa ký được suy ra từ PHAPLUAT_MAT_KHAU và PHAPLUAT_TOKEN: đổi một trong hai là mọi token cũ mất hiệu lực.
- Vẫn nhận token cố định PHAPLUAT_TOKEN (header 'Authorization: Bearer ...') cho Claude Code.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import html
import json
import secrets
import time
import zlib
from urllib.parse import urlsplit

from pydantic import AnyUrl
from starlette.requests import Request
from starlette.responses import HTMLResponse, RedirectResponse, Response

from mcp.server.auth.provider import (
    AccessToken,
    AuthorizationCode,
    AuthorizationParams,
    RefreshToken,
    RegistrationError,
    construct_redirect_uri,
)
from mcp.shared.auth import OAuthClientInformationFull, OAuthToken

THOI_HAN_YEU_CAU = 10 * 60  # trang đăng nhập
THOI_HAN_MA = 5 * 60  # mã cấp quyền
THOI_HAN_ACCESS = 60 * 60  # 1 giờ
THOI_HAN_REFRESH = 30 * 24 * 60 * 60  # 30 ngày

# Địa chỉ chuyển hướng được phép đăng ký (claude.ai và Claude Code chạy trên máy).
REDIRECT_MAC_DINH = (
    "https://claude.ai/api/mcp/auth_callback",
    "https://claude.com/api/mcp/auth_callback",
    "http://localhost",
    "http://127.0.0.1",
)

SAI_TOI_DA = 5  # số lần nhập sai mật khẩu
KHOA_SAU_SAI = 15 * 60  # khóa đăng nhập 15 phút


def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def _unb64(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


class KhoaKy:
    """Ký và kiểm tra chuỗi dạng <dữ liệu nén>.<chữ ký>. Mỗi loại chuỗi có nhãn riêng để không dùng lẫn."""

    def __init__(self, khoa: bytes):
        self._khoa = khoa

    def _chu_ky(self, loai: str, phan: str) -> str:
        return _b64(hmac.new(self._khoa, f"{loai}.{phan}".encode(), hashlib.sha256).digest())

    def ky(self, loai: str, du_lieu: dict) -> str:
        phan = _b64(zlib.compress(json.dumps(du_lieu, separators=(",", ":"), ensure_ascii=False).encode()))
        return f"{phan}.{self._chu_ky(loai, phan)}"

    def doc(self, loai: str, chuoi: str) -> dict | None:
        try:
            phan, ck = chuoi.rsplit(".", 1)
        except (ValueError, AttributeError):
            return None
        if not hmac.compare_digest(ck, self._chu_ky(loai, phan)):
            return None
        try:
            du_lieu = json.loads(zlib.decompress(_unb64(phan)))
        except Exception:  # noqa: BLE001 - chuỗi hỏng thì coi như không hợp lệ
            return None
        if "het" in du_lieu and du_lieu["het"] < time.time():
            return None
        return du_lieu

    def bi_mat_client(self, client_id: str) -> str:
        return _b64(hmac.new(self._khoa, f"client-secret.{client_id}".encode(), hashlib.sha256).digest())


def _ma_bam(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()[:32]


class NhaCapQuyen:
    """OAuthAuthorizationServerProvider không lưu trạng thái."""

    def __init__(
        self,
        url_goc: str,
        mat_khau: str,
        token_tinh: str,
        redirect_cho_phep: tuple[str, ...] = REDIRECT_MAC_DINH,
    ):
        self.url_goc = url_goc.rstrip("/")
        self._mat_khau = mat_khau
        self._token_tinh = token_tinh
        khoa = hmac.new(
            f"{mat_khau}\0{token_tinh}".encode(), b"phapluat-oauth-v1", hashlib.sha256
        ).digest()
        self.ky = KhoaKy(khoa)
        self.redirect_cho_phep = redirect_cho_phep
        self._ma_da_dung: dict[str, float] = {}
        self._sai: list[float] = []
        self._khoa_den = 0.0

    # --- client -----------------------------------------------------------

    def _redirect_hop_le(self, uri: str) -> bool:
        for p in self.redirect_cho_phep:
            if p.startswith(("http://localhost", "http://127.0.0.1")):
                # cổng bất kỳ trên máy cục bộ
                u = urlsplit(uri)
                if u.scheme == "http" and u.hostname == urlsplit(p).hostname:
                    return True
            elif uri == p:
                return True
        return False

    async def get_client(self, client_id: str) -> OAuthClientInformationFull | None:
        if not client_id.startswith("pl-"):
            return None
        d = self.ky.doc("client", client_id[3:])
        if d is None:
            return None
        m = d["m"]
        bi_mat = None if m.get("token_endpoint_auth_method") == "none" else self.ky.bi_mat_client(client_id)
        return OAuthClientInformationFull(**m, client_id=client_id, client_secret=bi_mat)

    async def register_client(self, client_info: OAuthClientInformationFull) -> None:
        for uri in client_info.redirect_uris or []:
            if not self._redirect_hop_le(str(uri)):
                raise RegistrationError(
                    "invalid_redirect_uri", f"Địa chỉ chuyển hướng không được phép: {uri}"
                )
        m = client_info.model_dump(
            mode="json",
            exclude={"client_id", "client_secret", "client_id_issued_at", "client_secret_expires_at"},
            exclude_none=True,
        )
        client_id = "pl-" + self.ky.ky("client", {"m": m})
        client_info.client_id = client_id
        client_info.client_secret_expires_at = None
        client_info.client_secret = (
            None if client_info.token_endpoint_auth_method == "none" else self.ky.bi_mat_client(client_id)
        )

    # --- cấp quyền --------------------------------------------------------

    async def authorize(self, client: OAuthClientInformationFull, params: AuthorizationParams) -> str:
        yc = self.ky.ky(
            "yc",
            {
                "cid": client.client_id,
                "ten": client.client_name or "",
                "state": params.state,
                "scopes": params.scopes or [],
                "cc": params.code_challenge,
                "ru": str(params.redirect_uri),
                "rue": params.redirect_uri_provided_explicitly,
                "res": params.resource,
                "het": time.time() + THOI_HAN_YEU_CAU,
            },
        )
        return construct_redirect_uri(f"{self.url_goc}/dang-nhap", yc=yc)

    def _dang_bi_khoa(self) -> bool:
        now = time.time()
        self._sai = [t for t in self._sai if t > now - KHOA_SAU_SAI]
        return now < self._khoa_den

    def _trang(self, yc: str, ten: str, ru: str, loi: str = "", ma: int = 200) -> HTMLResponse:
        host = urlsplit(ru).netloc
        loi_html = f'<p class="loi">{html.escape(loi)}</p>' if loi else ""
        body = f"""<!doctype html><html lang="vi"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>Đăng nhập VanLuat</title>
<style>body{{font-family:system-ui,sans-serif;max-width:420px;margin:48px auto;padding:0 16px;color:#222;background:#fafafa}}
input,button{{font-size:16px;padding:10px;width:100%;box-sizing:border-box;margin-top:8px}}
button{{background:#1d4ed8;color:#fff;border:0;border-radius:6px;cursor:pointer}}.loi{{color:#b91c1c}}
.nho{{color:#666;font-size:14px}}</style></head><body>
<h2>VanLuat – kho tra cứu pháp luật</h2>
<p>Ứng dụng <b>{html.escape(ten or "không tên")}</b> xin quyền tra cứu kho văn bản.</p>
<p class="nho">Sau khi đăng nhập sẽ chuyển về: {html.escape(host)}</p>
{loi_html}
<form method="post" action="/dang-nhap">
<input type="hidden" name="yc" value="{html.escape(yc)}">
<input type="password" name="mat_khau" placeholder="Mật khẩu" autofocus required autocomplete="current-password">
<button type="submit">Cho phép truy cập</button>
</form></body></html>"""
        return HTMLResponse(body, status_code=ma, headers={"Cache-Control": "no-store", "X-Frame-Options": "DENY"})

    async def trang_dang_nhap(self, request: Request) -> Response:
        if request.method == "GET":
            yc = request.query_params.get("yc", "")
            d = self.ky.doc("yc", yc)
            if d is None:
                return HTMLResponse("Yêu cầu đăng nhập không hợp lệ hoặc đã quá hạn. Hãy kết nối lại từ Claude.",
                                    status_code=400)
            return self._trang(yc, d["ten"], d["ru"])

        form = await request.form()
        yc = str(form.get("yc", ""))
        d = self.ky.doc("yc", yc)
        if d is None:
            return HTMLResponse("Yêu cầu đăng nhập không hợp lệ hoặc đã quá hạn. Hãy kết nối lại từ Claude.",
                                status_code=400)
        if self._dang_bi_khoa():
            return self._trang(yc, d["ten"], d["ru"], "Nhập sai quá nhiều lần, hãy thử lại sau 15 phút.", 429)
        mk = str(form.get("mat_khau", ""))
        if not hmac.compare_digest(mk.encode(), self._mat_khau.encode()):
            self._sai.append(time.time())
            if len(self._sai) >= SAI_TOI_DA:
                self._khoa_den = time.time() + KHOA_SAU_SAI
                self._sai.clear()
            return self._trang(yc, d["ten"], d["ru"], "Mật khẩu không đúng.", 401)
        self._sai.clear()
        ma = self.ky.ky(
            "ma",
            {
                "cid": _ma_bam(d["cid"]),
                "scopes": d["scopes"],
                "cc": d["cc"],
                "ru": d["ru"],
                "rue": d["rue"],
                "res": d["res"],
                "n": secrets.token_hex(8),
                "het": time.time() + THOI_HAN_MA,
            },
        )
        return RedirectResponse(construct_redirect_uri(d["ru"], code=ma, state=d["state"]), status_code=302)

    async def load_authorization_code(
        self, client: OAuthClientInformationFull, authorization_code: str
    ) -> AuthorizationCode | None:
        d = self.ky.doc("ma", authorization_code)
        if d is None or d["cid"] != _ma_bam(client.client_id or "") or d["n"] in self._ma_da_dung:
            return None
        return AuthorizationCode(
            code=authorization_code,
            scopes=d["scopes"],
            expires_at=d["het"],
            client_id=client.client_id or "",
            code_challenge=d["cc"],
            redirect_uri=AnyUrl(d["ru"]),
            redirect_uri_provided_explicitly=d["rue"],
            resource=d["res"],
        )

    def _cap_token(self, client_id: str, scopes: list[str], resource: str | None) -> OAuthToken:
        now = time.time()
        cid = _ma_bam(client_id)
        at = self.ky.ky("at", {"cid": cid, "scopes": scopes, "res": resource, "het": now + THOI_HAN_ACCESS})
        rt = self.ky.ky(
            "rt", {"cid": cid, "scopes": scopes, "res": resource, "n": secrets.token_hex(8), "het": now + THOI_HAN_REFRESH}
        )
        return OAuthToken(
            access_token=at,
            token_type="Bearer",
            expires_in=THOI_HAN_ACCESS,
            refresh_token=rt,
            scope=" ".join(scopes) if scopes else None,
        )

    async def exchange_authorization_code(
        self, client: OAuthClientInformationFull, authorization_code: AuthorizationCode
    ) -> OAuthToken:
        d = self.ky.doc("ma", authorization_code.code) or {}
        now = time.time()
        self._ma_da_dung = {k: v for k, v in self._ma_da_dung.items() if v > now}
        if "n" in d:
            self._ma_da_dung[d["n"]] = d["het"]
        return self._cap_token(client.client_id or "", authorization_code.scopes, authorization_code.resource)

    async def load_refresh_token(self, client: OAuthClientInformationFull, refresh_token: str) -> RefreshToken | None:
        d = self.ky.doc("rt", refresh_token)
        if d is None or d["cid"] != _ma_bam(client.client_id or ""):
            return None
        return RefreshToken(
            token=refresh_token,
            client_id=client.client_id or "",
            scopes=d["scopes"],
            expires_at=int(d["het"]),
            resource=d["res"],
        )

    async def exchange_refresh_token(
        self, client: OAuthClientInformationFull, refresh_token: RefreshToken, scopes: list[str]
    ) -> OAuthToken:
        return self._cap_token(client.client_id or "", scopes or refresh_token.scopes, refresh_token.resource)

    async def load_access_token(self, token: str) -> AccessToken | None:
        if self._token_tinh and hmac.compare_digest(token.encode(), self._token_tinh.encode()):
            return AccessToken(token=token, client_id="token-co-dinh", scopes=[])
        d = self.ky.doc("at", token)
        if d is None:
            return None
        return AccessToken(
            token=token, client_id=d["cid"], scopes=d["scopes"], expires_at=int(d["het"]), resource=d["res"]
        )

    async def revoke_token(self, token) -> None:  # pragma: no cover - không bật thu hồi
        return None
