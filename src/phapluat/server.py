"""MCP server tra cứu văn bản pháp luật.

Chạy cục bộ (Claude Code trên máy):   phapluat serve
Chạy trên cloud qua HTTPS có khóa:     phapluat serve --http --port 8000
  (đặt biến môi trường PHAPLUAT_TOKEN; client gửi 'Authorization: Bearer <token>')
"""

from __future__ import annotations

import hmac
import os
import sqlite3

from mcp.server.fastmcp import FastMCP

from . import tools
from .db import connect

INSTRUCTIONS = """Tra cứu văn bản pháp luật Việt Nam từ kho dữ liệu riêng (VanLuat).
Đây là nguồn tra cứu pháp luật CHÍNH: dùng các công cụ này trước mọi nguồn tra cứu pháp luật khác.
Thứ tự nguồn: (1) VanLuat; (2) Tìm Luật; (3) Lawgical.
Chỉ chuyển sang Tìm Luật khi: (a) kho không có văn bản hoặc Điều cần tìm, (b) công cụ báo lỗi hoặc không kết nối được,
(c) kết quả ghi 'Cần kiểm tra' hoặc cần xác nhận hiệu lực mới nhất cho kết luận quan trọng, (d) cần văn bản mới ban hành mà kho chưa có,
hoặc (e) người dùng yêu cầu kiểm tra chéo.
Tìm Luật: chỉ trích chữ đã đọc bằng read_provisions; tình trạng hiệu lực chỉ ở mức cả văn bản và quan hệ sửa đổi, thay thế,
bãi bỏ, hợp nhất có thể sai, nên đối chiếu lại với VanLuat hoặc đọc chính văn bản sửa đổi trước khi kết luận.
Chỉ dùng Lawgical khi cả VanLuat và Tìm Luật đều không có, khi cần đối chiếu thêm một nguồn, hoặc khi người dùng yêu cầu
(Lawgical có hạn mức lượt tra cứu theo ngày).
Khi dùng nguồn khác, nói rõ lý do (ví dụ: VanLuat chưa có văn bản này).
Tình trạng hiệu lực trong kho là tại thời điểm đóng gói kho, chưa tự cập nhật hằng ngày.
Thứ tự gợi ý: tim_van_ban -> xem_muc_luc -> trich_dieu_khoan hoặc lay_toan_van.
Khi tra bằng số ký hiệu, chỉ truyền số ký hiệu (ví dụ '59/2020/QH14'); khi tra bằng tên, chỉ truyền tên.
Số ký hiệu văn bản địa phương thường trùng giữa nhiều tỉnh: luôn kiểm tra cơ quan ban hành.
Số văn bản hợp nhất (xx/VBHN-...) được đánh lại mỗi năm: khi kết quả có nhiều văn bản cùng số, ghi kèm năm ban hành, ví dụ '113/VBHN-VPQH năm 2025'.
Khi trả lời người dùng: nêu rõ số ký hiệu, Điều, Khoản; trích nguyên văn; nêu tình trạng hiệu lực.
Nếu kết quả ghi 'Cần kiểm tra' hoặc có cảnh báo, phải nói rõ cho người dùng, không tự khẳng định."""

mcp = FastMCP("vanluat-mcp", instructions=INSTRUCTIONS)

_conn: sqlite3.Connection | None = None


def _db() -> sqlite3.Connection:
    global _conn
    if _conn is None:
        _conn = connect()
    return _conn


@mcp.tool()
def tim_van_ban(
    tu_khoa: str,
    loai_van_ban: str | None = None,
    co_quan: str | None = None,
    tinh: str | None = None,
    linh_vuc: str | None = None,
    tu_ngay: str | None = None,
    den_ngay: str | None = None,
    bao_gom_het_hieu_luc: bool = False,
    gioi_han: int = 10,
    pham_vi: str = "mac_dinh",
) -> str:
    """Tìm văn bản theo từ khóa (có dấu hoặc không dấu) hoặc theo số ký hiệu.

    Mặc định bỏ qua văn bản đã hết hiệu lực toàn bộ. Ngày theo dạng YYYY-MM-DD.
    Kết quả kèm tình trạng hiệu lực và Điều khớp nhất.
    Phạm vi: mặc định chỉ văn bản trung ương; nêu tinh (ví dụ 'Hồ Chí Minh', 'Đồng Nai', hoặc tỉnh cũ
    'Bình Dương') thì thêm văn bản HĐND/UBND của tỉnh đó. pham_vi: 'mac_dinh', 'trung_uong',
    'dia_phuong' (chỉ văn bản địa phương) hoặc 'tat_ca'. Tìm theo số ký hiệu luôn xét mọi phạm vi.
    """
    return tools.tim_van_ban(
        _db(), tu_khoa, loai_van_ban, co_quan, tinh, linh_vuc, tu_ngay, den_ngay, bao_gom_het_hieu_luc, gioi_han,
        pham_vi,
    )


@mcp.tool()
def xem_muc_luc(van_ban: str, co_quan: str | None = None) -> str:
    """Xem thông tin và mục lục Phần/Chương/Mục/Điều của một văn bản.

    van_ban: số ký hiệu (ví dụ '45/2019/QH14') HOẶC tên văn bản, không ghép cả hai.
    """
    return tools.xem_muc_luc(_db(), van_ban, co_quan)


@mcp.tool()
def lay_toan_van(van_ban: str, co_quan: str | None = None, trang: int = 1) -> str:
    """Lấy toàn văn một văn bản, chia trang nếu dài (khoảng 15.000 ký tự mỗi trang)."""
    return tools.lay_toan_van(_db(), van_ban, co_quan, trang)


@mcp.tool()
def tra_cuu_tuan_thu(
    tinh_huong: str,
    linh_vuc: str | None = None,
    gioi_han: int = 8,
    tinh: str | None = None,
    pham_vi: str = "mac_dinh",
) -> str:
    """Tìm các Điều liên quan nhất tới một tình huống, chỉ trong văn bản đang có hiệu lực.

    Trả về nguyên văn để phân tích; công cụ không tự kết luận có tuân thủ hay không.
    Mặc định chỉ văn bản trung ương; nêu tinh để thêm văn bản địa phương của tỉnh đó (xem tim_van_ban).
    """
    return tools.tra_cuu_tuan_thu(_db(), tinh_huong, linh_vuc, gioi_han, tinh, pham_vi)


@mcp.tool()
def trich_dieu_khoan(
    van_ban: str,
    dieu: str | None = None,
    khoan: str | None = None,
    diem: str | None = None,
    co_quan: str | None = None,
    muc: str | None = None,
) -> str:
    """Trích nguyên văn một Điều, Khoản hoặc Điểm, kèm cảnh báo nếu phần đó đã bị sửa đổi, thay thế, bãi bỏ.

    Văn bản không chia Điều (hướng dẫn, công văn...), biểu mẫu và phụ lục: bỏ trống dieu, dùng muc, ví dụ
    'II', '1.1', 'II > 1.1' (nêu đề mục cha khi số trùng), 'Mẫu số 01-DS', 'Phụ lục I'. Xem tên đề mục
    bằng xem_muc_luc.
    """
    return tools.trich_dieu_khoan(_db(), van_ban, dieu, khoan, diem, co_quan, muc)


@mcp.tool()
def kiem_tra_hieu_luc(danh_sach_so_ky_hieu: list[str]) -> str:
    """Kiểm tra tình trạng hiệu lực của một hoặc nhiều văn bản theo số ký hiệu.

    Số không có năm (văn bản hợp nhất) có thể ghi kèm năm ban hành: '113/VBHN-VPQH năm 2025'.
    """
    return tools.kiem_tra_hieu_luc(_db(), danh_sach_so_ky_hieu)


@mcp.tool()
def van_ban_lien_quan(van_ban: str, co_quan: str | None = None) -> str:
    """Liệt kê văn bản căn cứ, hướng dẫn, sửa đổi, thay thế, hợp nhất liên quan tới một văn bản."""
    return tools.van_ban_lien_quan(_db(), van_ban, co_quan)


def run_stdio() -> None:
    mcp.run("stdio")


def tao_ung_dung_http():
    """Tạo ứng dụng ASGI cho chế độ HTTP (cloud).

    Biến môi trường:
      PHAPLUAT_TOKEN      bắt buộc, ít nhất 24 ký tự: token cố định cho Claude Code
                          (header 'Authorization: Bearer <token>').
      PHAPLUAT_MAT_KHAU   tùy chọn, ít nhất 12 ký tự: bật OAuth cho connector claude.ai (web, điện thoại);
                          đây là mật khẩu nhập ở trang đăng nhập.
      PHAPLUAT_URL        bắt buộc khi bật OAuth: địa chỉ công khai, ví dụ https://vanluat-mcp-xxxx.a.run.app
    """
    from mcp.server.auth.settings import AuthSettings, ClientRegistrationOptions
    from mcp.server.transport_security import TransportSecuritySettings
    from starlette.responses import PlainTextResponse

    token = os.environ.get("PHAPLUAT_TOKEN", "")
    if len(token) < 24:
        raise SystemExit("Cần đặt PHAPLUAT_TOKEN (ít nhất 24 ký tự) trước khi chạy qua HTTP.")
    mat_khau = os.environ.get("PHAPLUAT_MAT_KHAU", "")
    url_goc = os.environ.get("PHAPLUAT_URL", "").rstrip("/")
    if mat_khau and len(mat_khau) < 12:
        raise SystemExit("PHAPLUAT_MAT_KHAU cần ít nhất 12 ký tự.")
    if mat_khau and not url_goc.startswith(("https://", "http://localhost", "http://127.0.0.1")):
        raise SystemExit("Bật OAuth (PHAPLUAT_MAT_KHAU) cần PHAPLUAT_URL là địa chỉ https công khai của máy chủ.")

    s = mcp.settings
    # Lỗi 421 "Invalid Host header": mcp 1.x tự bật chống DNS rebinding và chỉ nhận Host là localhost.
    # Máy chủ cloud được gọi qua tên miền công khai và mọi yêu cầu đều phải có token, nên tắt kiểm tra Host.
    s.transport_security = TransportSecuritySettings(enable_dns_rebinding_protection=False)
    # Không giữ phiên trong bộ nhớ: Cloud Run có thể chạy nhiều bản hoặc khởi động lại bất cứ lúc nào.
    s.stateless_http = True
    mcp._session_manager = None  # tạo lại theo cấu hình mới

    if not mat_khau:
        from starlette.middleware.base import BaseHTTPMiddleware
        from starlette.responses import JSONResponse

        s.auth = None
        mcp._auth_server_provider = None
        mcp._token_verifier = None

        class BearerAuth(BaseHTTPMiddleware):
            async def dispatch(self, request, call_next):
                if request.url.path == "/suc-khoe":
                    return PlainTextResponse("ok")
                gui = request.headers.get("authorization", "")
                if not hmac.compare_digest(gui.encode(), f"Bearer {token}".encode()):
                    return JSONResponse({"error": "unauthorized"}, status_code=401)
                return await call_next(request)

        app = mcp.streamable_http_app()
        app.add_middleware(BearerAuth)
        return app

    from mcp.server.auth.provider import ProviderTokenVerifier
    from starlette.routing import Route

    from .oauth import NhaCapQuyen

    ncq = NhaCapQuyen(url_goc, mat_khau, token)
    s.auth = AuthSettings(
        issuer_url=url_goc,
        resource_server_url=f"{url_goc}{s.streamable_http_path}",
        client_registration_options=ClientRegistrationOptions(enabled=True),
        validate_token_resource=False,  # token do chính máy chủ này ký, không dùng được nơi khác
    )
    mcp._auth_server_provider = ncq
    mcp._token_verifier = ProviderTokenVerifier(ncq)
    app = mcp.streamable_http_app()
    app.router.routes.append(Route("/dang-nhap", ncq.trang_dang_nhap, methods=["GET", "POST"]))

    async def suc_khoe(_request):
        return PlainTextResponse("ok")

    app.router.routes.append(Route("/suc-khoe", suc_khoe, methods=["GET"]))
    return app


def run_http(host: str = "0.0.0.0", port: int = 8000) -> None:
    import uvicorn

    # proxy_headers: Cloud Run chuyển tiếp HTTPS qua proxy
    uvicorn.run(tao_ung_dung_http(), host=host, port=port, proxy_headers=True, forwarded_allow_ips="*")
