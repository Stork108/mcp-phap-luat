"""Dòng lệnh: phapluat <lệnh>. Gõ 'phapluat -h' để xem hướng dẫn."""

from __future__ import annotations

import argparse
import csv
import os
import sys
from pathlib import Path

from .db import connect, default_db_path
from .extract import read_text
from .parser import parse_text
from .status import chuan_hoa_tinh_trang
from .store import add_relation, find_documents, upsert_document

FIELD_ARGS = {
    "so_ky_hieu": "--so-ky-hieu",
    "co_quan_ban_hanh": "--co-quan",
    "loai_van_ban": "--loai",
    "trich_yeu": "--trich-yeu",
    "ngay_ban_hanh": "--ngay-ban-hanh",
    "ngay_hieu_luc": "--ngay-hieu-luc",
    "ngay_het_hieu_luc": "--ngay-het-hieu-luc",
    "tinh_trang_nguon": "--tinh-trang",
    "ngay_kiem_tra": "--ngay-kiem-tra",
    "linh_vuc": "--linh-vuc",
    "nguon": "--nguon",
    "url_goc": "--url",
    "tinh_ban_hanh_goc": "--tinh-goc",
    "tinh_hien_nay": "--tinh-hien-nay",
    "pham_vi_ap_dung": "--pham-vi",
}

BAT_BUOC = ("so_ky_hieu", "co_quan_ban_hanh", "trich_yeu")


def nhap_tep(conn, path: str, meta: dict) -> tuple[int, list[str]]:
    text, warnings = read_text(path)
    parsed = parse_text(text)
    guessed = []
    for k, v in parsed.header.items():
        if not meta.get(k):
            meta[k] = v
            guessed.append(k)
    missing = [k for k in BAT_BUOC if not meta.get(k)]
    if missing:
        raise ValueError(f"{path}: thiếu {', '.join(missing)} (không đọc được từ văn bản, hãy nhập bằng tham số).")
    if meta.get("tinh_trang_nguon") and not chuan_hoa_tinh_trang(meta["tinh_trang_nguon"]):
        raise ValueError(
            f"Tình trạng '{meta['tinh_trang_nguon']}' không hợp lệ. Dùng: Còn hiệu lực, Hết hiệu lực một phần, "
            "Chưa có hiệu lực, Hết hiệu lực toàn bộ."
        )
    notes = list(warnings)
    if guessed:
        notes.append("Tự đọc từ phần đầu văn bản, cần đối chiếu nguồn: " + ", ".join(guessed) + ".")
    if notes:
        meta["canh_bao"] = " ".join(filter(None, [meta.get("canh_bao"), *notes]))
    if "PHỤ LỤC" not in text and "phụ lục" in text.lower() and "kèm theo" in text.lower():
        meta.setdefault("thieu_phu_luc", 1)
    truoc = conn.execute("SELECT count(*) FROM documents").fetchone()[0]
    doc_id = upsert_document(conn, meta, parsed)
    moi = conn.execute("SELECT count(*) FROM documents").fetchone()[0] > truoc
    n_dieu = sum(1 for u in parsed.walk() if u.loai == "dieu")
    cach = "thêm mới" if moi else f"ghi đè văn bản đã có (id {doc_id})"
    return doc_id, [f"{meta['so_ky_hieu']}: {n_dieu} điều, {cach}"] + notes


def _thu_thap_vbpl(conn, a) -> int:
    from .quanhe import ghi_quan_he
    from .thuthap_vbpl import BoQuaHetHieuLuc, BoTai, ChiMucSitemap, LoiThuThap, thu_thap_url

    nguon = list(a.nguon)
    if a.tu_tep:
        for line in Path(a.tu_tep).read_text(encoding="utf-8-sig").splitlines():
            line = line.strip()
            if line and not line.startswith("#"):
                nguon.append(line)
    if not nguon:
        print("Cần ít nhất một url trang chi tiết vbpl.vn hoặc một số ký hiệu (hoặc --tu-tep).")
        return 1
    bo_tai = BoTai(do_tre=a.do_tre, toi_da=a.toi_da)
    chi_muc = ChiMucSitemap(default_db_path().parent / "vbpl-sitemap", bo_tai)
    luu = Path(a.luu_html) if a.luu_html else None
    ok = loi = bo_qua = 0
    ds_bo_qua = Path(a.ds_bo_qua) if a.ds_bo_qua else None
    if ds_bo_qua and not ds_bo_qua.exists():
        ds_bo_qua.write_text("so_ky_hieu\tco_quan_ban_hanh\ttinh_hien_nay\tngay_ban_hanh\tngay_het_hieu_luc\turl\n",
                             encoding="utf-8")
    for n in nguon:
        try:
            if n.startswith("http"):
                urls = [n]
            else:
                print(f"Tìm {n} trong sơ đồ trang vbpl.vn ...")
                urls = chi_muc.tim(n)
                if not urls:
                    raise LoiThuThap(f"không thấy trang chi tiết nào có số ký hiệu {n} trong sơ đồ trang.")
                if len(urls) > 1:
                    raise LoiThuThap(
                        f"có {len(urls)} trang cùng số ký hiệu {n}, hãy chọn một url:\n    " + "\n    ".join(urls)
                    )
            doc_id, kq = thu_thap_url(
                conn,
                urls[0],
                bo_tai,
                luu,
                so_mong_doi=None if n.startswith("http") else n,
                bo_qua_het_hieu_luc=a.chi_con_hieu_luc,
            )
            qh = ghi_quan_he(conn, [doc_id]).get(doc_id, [])
            print(
                f"OK   {kq.meta['so_ky_hieu']} ({kq.meta.get('co_quan_ban_hanh', '')}): {kq.so_dieu} điều, "
                f"{kq.meta.get('tinh_trang_nguon', 'chưa rõ tình trạng')}, {len(qh)} quan hệ tự đọc. {kq.meta['url_goc']}"
            )
            for c in kq.canh_bao:
                print(f"     Cảnh báo: {c}")
            ok += 1
        except BoQuaHetHieuLuc as e:
            print(f"BỎ QUA {e}")
            if ds_bo_qua:
                m = e.kq.meta
                with ds_bo_qua.open("a", encoding="utf-8") as f:
                    f.write("\t".join(str(m.get(k, "")) for k in
                                      ("so_ky_hieu", "co_quan_ban_hanh", "tinh_hien_nay", "ngay_ban_hanh",
                                       "ngay_het_hieu_luc")) + f"\t{e.url}\n")
            bo_qua += 1
        except LoiThuThap as e:
            print(f"LỖI {n}: {e}")
            loi += 1
    print(
        f"Xong: {ok} văn bản nhập được, {bo_qua} bỏ qua vì hết hiệu lực, {loi} lỗi. Đã tải {bo_tai.so_lan} trang."
    )
    return 0 if loi == 0 else 1


def _xoa(conn, a) -> int:
    from .store import delete_document, find_documents

    loi = 0
    for so in a.so:
        rows = find_documents(conn, so, a.co_quan)
        if not rows:
            print(f"KHÔNG THẤY {so}" + (f" (cơ quan: {a.co_quan})" if a.co_quan else ""))
            loi += 1
            continue
        if len(rows) > 1:
            print(f"TRÙNG {so}: {len(rows)} văn bản, cần --co-quan (hoặc ghi kèm năm: '{so} năm 2025') để chọn:")
            for r in rows:
                print(f"    {r['so_ky_hieu']} | {r['co_quan_ban_hanh']} | ban hành {r['ngay_ban_hanh'] or 'chưa rõ'}")
            loi += 1
            continue
        r = rows[0]
        if a.xac_nhan:
            delete_document(conn, r["id"], a.ly_do)
            print(f"ĐÃ XÓA {r['so_ky_hieu']} | {r['co_quan_ban_hanh']}")
        else:
            print(f"SẼ XÓA {r['so_ky_hieu']} | {r['co_quan_ban_hanh']} | {r['trich_yeu']}")
    if not a.xac_nhan:
        print("Chưa xóa gì. Thêm --xac-nhan để xóa.")
    return 0 if loi == 0 else 1


def _cap_nhat_hieu_luc(conn, a) -> int:
    from .capnhat import cap_nhat_hieu_luc
    from .thuthap_vbpl import BoTai

    # văn bản kiểm tra lâu nhất được kiểm tra trước; robots.txt chiếm một lần tải
    kq = cap_nhat_hieu_luc(conn, BoTai(do_tre=a.do_tre, toi_da=a.toi_da), a.so or None,
                           ap_dung=not a.chi_xem, gioi_han=max(a.toi_da - 1, 1))
    print(
        f"Xong: kiểm tra {kq.da_kiem_tra} văn bản, {len(kq.thay_doi)} có thay đổi, {len(kq.loi)} lỗi."
        + (" Chưa ghi gì vào kho (--chi-xem)." if a.chi_xem else "")
    )
    if kq.moi_het_hieu_luc:
        print("\nVăn bản vừa chuyển sang hết hiệu lực toàn bộ (theo quy tắc kho thì cần xóa; tự xem lại rồi chạy):")
        for d in kq.moi_het_hieu_luc:
            print(f'    phapluat xoa "{d["so_ky_hieu"]}" --co-quan "{d["co_quan_ban_hanh"]}" '
                  '--ly-do "het hieu luc toan bo theo vbpl.vn"')
        print("Lệnh trên chỉ liệt kê; thêm --xac-nhan để xóa thật.")
    return 0 if not kq.loi else 1


def _tach_lai(conn, a) -> int:
    from .parser import parse_text
    from .store import GiamDieu, can_tach_lai, find_documents, tach_lai, toan_van_da_luu

    if a.cho_phep_giam_dieu and not a.so:
        print("--cho-phep-giam-dieu chỉ dùng kèm số ký hiệu cụ thể.")
        return 1
    if a.so:
        ds = []
        for so in a.so:
            rows = find_documents(conn, so)
            if len(rows) != 1:
                print(f"{so}: tìm thấy {len(rows)} văn bản, cần đúng 1; bỏ qua.")
                continue
            ds.append(rows[0])
    else:
        ds = can_tach_lai(conn)
    ok = giam = 0
    for d in ds:
        ten = f"{d['so_ky_hieu']} ({d['co_quan_ban_hanh']})"
        if a.xac_nhan:
            try:
                truoc, sau = tach_lai(conn, d["id"], a.cho_phep_giam_dieu)
                print(f"ĐÃ TÁCH LẠI {ten}: {truoc} -> {sau}")
                ok += 1
            except GiamDieu as e:
                print(f"BỎ QUA {ten}: {e}. Xem lại rồi chạy riêng văn bản này với --cho-phep-giam-dieu nếu đúng.")
                giam += 1
        else:
            cu = conn.execute("SELECT count(*) FROM units WHERE doc_id = ? AND loai = 'dieu'", (d["id"],)).fetchone()[0]
            pl_cu = conn.execute(
                "SELECT count(*) FROM units WHERE doc_id = ? AND loai = 'phu_luc'", (d["id"],)
            ).fetchone()[0]
            don_vi = list(parse_text(toan_van_da_luu(conn, d["id"])).walk())
            moi = sum(1 for u in don_vi if u.loai == "dieu")
            pl_moi = sum(1 for u in don_vi if u.loai == "phu_luc")
            canh = "  (GIẢM ĐIỀU: sẽ bỏ qua nếu không cho phép riêng)" if moi < cu else ""
            print(f"SẼ TÁCH LẠI {ten}: Điều {cu} -> {moi}, Phụ lục {pl_cu} -> {pl_moi}{canh}")
            giam += moi < cu
    if a.xac_nhan:
        print(f"Xong: {ok} văn bản tách lại, {giam} bỏ qua vì giảm số Điều hoặc nội dung tìm kiếm được.")
    else:
        print(f"{len(ds)} văn bản, {giam} sẽ giảm số Điều. Chưa ghi gì. Thêm --xac-nhan để tách lại.")
    return 0


def _nhap_phu_luc(conn, a) -> int:
    from .store import GiamDieu, chuan_bi_phu_luc, find_documents, nhap_phu_luc

    rows = find_documents(conn, a.so, a.co_quan)
    if a.tinh:
        from .textnorm import bo_dau

        rows = [r for r in rows if bo_dau(a.tinh) in bo_dau(r["tinh_hien_nay"] or "")]
    if len(rows) != 1:
        print(f"{a.so}: tìm thấy {len(rows)} văn bản, cần đúng 1 (thêm --co-quan hoặc --tinh).")
        for r in rows:
            print(f"    {r['so_ky_hieu']} | {r['co_quan_ban_hanh']} | {r['tinh_hien_nay'] or 'trung ương'}"
                  f" | ban hành {r['ngay_ban_hanh'] or 'chưa rõ'}")
        return 1
    d = rows[0]
    ten = f"{d['so_ky_hieu']} ({d['co_quan_ban_hanh']})"
    try:
        ds = chuan_bi_phu_luc(conn, d["id"], a.tep)
    except Exception as e:  # noqa: BLE001 - báo lỗi đọc tệp rõ ràng, không ghi gì
        print(f"LỖI đọc tệp: {e}")
        return 1
    for p in ds:
        dong_dau = next((x.strip() for x in p.chu.split("\n") if x.strip()), "")
        trang_thai = "ĐÃ CÓ TRONG KHO, bỏ qua" if p.da_co else f"{len(p.chu)} ký tự, tiêu đề: {dong_dau[:80]}"
        print(f"  {p.tep}: {trang_thai}")
        for c in p.canh_bao:
            print(f"     Cảnh báo: {c}")
    if not a.xac_nhan:
        print(f"Chưa ghi gì vào {ten}. Thêm --xac-nhan để nhập.")
        return 0
    try:
        truoc, sau = nhap_phu_luc(conn, d["id"], ds)
    except (GiamDieu, ValueError) as e:
        print(f"KHÔNG GHI {ten}: {e}")
        return 1
    print(f"ĐÃ NHẬP PHỤ LỤC {ten}: {truoc} -> {sau}")
    return 0


def _ra_soat_phu_luc(conn, a) -> int:
    from .store import ra_soat_phu_luc

    kq = ra_soat_phu_luc(conn, ghi=a.xac_nhan)
    con_thieu = [(d, t) for d, t in kq if t]
    for d, t in kq:
        print(f"{d['so_ky_hieu']} ({d['co_quan_ban_hanh']}): " + (("thiếu " + ", ".join(t)) if t else "đã đủ phụ lục"))
    if a.tep:
        with open(a.tep, "w", encoding="utf-8") as f:
            f.write("so_ky_hieu\tco_quan_ban_hanh\ttinh_hien_nay\tphu_luc_thieu\turl\n")
            for d in conn.execute("SELECT * FROM documents WHERE thieu_phu_luc = 1 ORDER BY so_ky_hieu"):
                from .phuluc import nhan_thieu_tu_canh_bao

                f.write(f"{d['so_ky_hieu']}\t{d['co_quan_ban_hanh']}\t{d['tinh_hien_nay'] or ''}\t"
                        f"{', '.join(nhan_thieu_tu_canh_bao(d['canh_bao'])) or 'chưa rõ tên'}\t{d['url_goc'] or ''}\n")
    print(f"{len(kq)} văn bản thay đổi ({len(con_thieu)} còn thiếu phụ lục). "
          + ("Đã ghi." if a.xac_nhan else "Chưa ghi gì. Thêm --xac-nhan để ghi."))
    return 0


def _dong_goi(a) -> int:
    from .db import dong_goi

    dich = Path(a.dich)
    if dich.exists() and not a.ghi_de:
        print(f"{dich} đã có. Thêm --ghi-de để ghi đè.")
        return 1
    tk = dong_goi(default_db_path(), dich)
    print(
        f"Đã đóng gói {tk['van_ban']} văn bản, {tk['dieu']} điều, {tk['quan_he']} quan hệ vào {dich} "
        f"({tk['kich_thuoc'] / 1_000_000:.1f} MB). Kiểm tra toàn vẹn: {tk['toan_ven']}."
    )
    return 0 if tk["toan_ven"] == "ok" else 1


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="phapluat", description="Kho tra cứu văn bản pháp luật cá nhân")
    ap.add_argument("--db", help=f"đường dẫn tệp kho dữ liệu (mặc định {default_db_path()})")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("nhap", help="nhập một tệp văn bản (.docx, .txt, .html, .pdf)")
    p.add_argument("tep")
    for f, flag in FIELD_ARGS.items():
        p.add_argument(flag, dest=f)

    p = sub.add_parser("nhap-danh-muc", help="nhập nhiều tệp theo bảng CSV (cột 'tep' + các cột thông tin)")
    p.add_argument("csv")

    p = sub.add_parser("quan-he", help="ghi quan hệ: văn bản nguồn <loai> văn bản đích")
    p.add_argument("so_nguon")
    p.add_argument("loai", choices=["can_cu", "huong_dan", "sua_doi", "thay_the", "bai_bo", "dinh_chinh",
                                    "hop_nhat", "tiep_tuc_ap_dung", "het_hieu_luc"])
    p.add_argument("so_dich")
    p.add_argument("--co-quan-nguon")
    p.add_argument("--co-quan-dich")
    p.add_argument("--vi-tri-nguon")
    p.add_argument("--vi-tri-dich")
    p.add_argument("--ghi-chu")

    p = sub.add_parser(
        "doc-quan-he",
        help="đọc quan hệ căn cứ, sửa đổi, thay thế, bãi bỏ, hết hiệu lực, hợp nhất từ nội dung văn bản trong kho",
    )
    p.add_argument("so", nargs="*", help="số ký hiệu cần đọc (bỏ trống: mọi văn bản trong kho)")
    p.add_argument("--chi-tiet", action="store_true", help="in từng quan hệ kèm câu làm căn cứ")

    sub.add_parser("thong-ke", help="thống kê kho và danh sách văn bản cần kiểm tra")
    p = sub.add_parser("xoa", help="xóa văn bản khỏi kho theo số ký hiệu (mặc định chỉ liệt kê, thêm --xac-nhan để xóa)")
    p.add_argument("so", nargs="+", help="số ký hiệu cần xóa")
    p.add_argument("--co-quan", help="chỉ xóa văn bản có cơ quan ban hành chứa chuỗi này (bắt buộc khi số trùng)")
    p.add_argument("--ly-do", default="", help="ghi vào nhật ký thay đổi")
    p.add_argument("--xac-nhan", action="store_true", help="thực sự xóa")
    p = sub.add_parser("khao-sat-vbpl", help="tải vài trang vbpl.vn để phân tích cấu trúc (chạy trên máy cá nhân)")
    p.add_argument("--so-trang", type=int, default=15)
    p.add_argument("--buoc", type=int, default=1, choices=[1, 2], help="2: đọc sơ đồ trang và vài trang chi tiết")
    p = sub.add_parser(
        "thu-thap-vbpl",
        help="tải toàn văn và thuộc tính từ trang chi tiết vbpl.vn (theo url hoặc số ký hiệu) rồi nhập vào kho",
    )
    p.add_argument("nguon", nargs="*", help="url https://vbpl.vn/van-ban/chi-tiet/... hoặc số ký hiệu, ví dụ 31/2024/QH15")
    p.add_argument("--tu-tep", help="tệp chữ, mỗi dòng một url hoặc số ký hiệu (dòng bắt đầu bằng # bị bỏ qua)")
    p.add_argument("--do-tre", type=float, default=4.0, help="số giây giữa hai lần tải (tối thiểu 4)")
    p.add_argument("--toi-da", type=int, default=100, help="số lần tải tối đa trong một lần chạy (mặc định 100)")
    p.add_argument("--luu-html", help="thư mục lưu nguyên trạng trang đã tải (để đối chiếu)")
    p.add_argument(
        "--chi-con-hieu-luc",
        action="store_true",
        help="không nhập văn bản vbpl.vn ghi hết hiệu lực toàn bộ (vẫn tốn một lần tải để biết tình trạng)",
    )
    p.add_argument("--ds-bo-qua", help="tệp TSV ghi thêm các văn bản bị bỏ qua vì hết hiệu lực (để tìm bản liền trước)")
    p = sub.add_parser(
        "tach-lai",
        help="tách lại cấu trúc từ nguyên văn đã lưu (sau khi cập nhật bộ tách); không cần tải lại",
    )
    p.add_argument("so", nargs="*", help="số ký hiệu (bỏ trống: văn bản không có Điều hoặc có biểu mẫu trong Phần kết)")
    p.add_argument("--xac-nhan", action="store_true", help="thực sự ghi (mặc định chỉ liệt kê)")
    p.add_argument(
        "--cho-phep-giam-dieu",
        action="store_true",
        help="vẫn ghi khi số Điều giảm (chỉ dùng kèm số ký hiệu cụ thể, sau khi đã xem lại)",
    )
    p = sub.add_parser(
        "nhap-phu-luc",
        help="nhập phụ lục từ tệp đính kèm (.docx, .pdf, .xlsx) vào văn bản đã có trong kho",
    )
    p.add_argument("so", help="số ký hiệu văn bản đã có trong kho")
    p.add_argument("tep", nargs="+", help="các tệp phụ lục, theo đúng thứ tự trong văn bản")
    p.add_argument("--co-quan", help="lọc theo cơ quan ban hành (khi số ký hiệu trùng)")
    p.add_argument("--tinh", help="lọc theo tỉnh hiện nay (khi số ký hiệu trùng giữa các tỉnh)")
    p.add_argument("--xac-nhan", action="store_true", help="thực sự ghi (mặc định chỉ đọc tệp và báo trước)")
    p = sub.add_parser(
        "ra-soat-phu-luc",
        help="ghi tên phụ lục văn bản có nhắc tới mà kho chưa có (để biết cần tải tệp nào); không tách lại",
    )
    p.add_argument("--xac-nhan", action="store_true", help="thực sự ghi (mặc định chỉ liệt kê)")
    p.add_argument("--tep", help="ghi danh sách văn bản còn thiếu phụ lục ra tệp TSV")
    p = sub.add_parser(
        "cap-nhat-hieu-luc",
        help="đọc lại trang vbpl.vn của văn bản trong kho để cập nhật tình trạng hiệu lực (chạy định kỳ trên máy)",
    )
    p.add_argument("so", nargs="*", help="chỉ kiểm tra các số ký hiệu này (bỏ trống: mọi văn bản nguồn vbpl.vn)")
    p.add_argument("--chi-xem", action="store_true", help="chỉ báo thay đổi, không ghi vào kho")
    p.add_argument("--toi-da", type=int, default=300, help="số trang tải tối đa mỗi lần chạy (mặc định 300)")
    p.add_argument("--do-tre", type=float, default=4.0, help="số giây giữa hai lần tải (tối thiểu 4)")
    p = sub.add_parser("serve", help="chạy MCP server")
    p.add_argument("--http", action="store_true", help="chạy qua HTTP (cloud), cần PHAPLUAT_TOKEN")
    p.add_argument("--host", default="0.0.0.0")
    p.add_argument("--port", type=int, default=int(os.environ.get("PORT", "8000")),
                   help="cổng (mặc định lấy biến PORT mà Cloud Run đặt, nếu không có thì 8000)")
    p = sub.add_parser(
        "dong-goi",
        help="tạo bản sao kho gọn, chỉ đọc, để đưa lên cloud (không sửa kho đang dùng)",
    )
    p.add_argument("dich", help="tệp đích, ví dụ dong-goi\\phapluat.db")
    p.add_argument("--ghi-de", action="store_true", help="ghi đè tệp đích nếu đã có")

    a = ap.parse_args(argv)
    if a.db:
        os.environ["PHAPLUAT_DB"] = a.db

    if a.cmd == "serve":
        from . import server

        server.run_http(a.host, a.port) if a.http else server.run_stdio()
        return 0
    if a.cmd == "khao-sat-vbpl":
        from .khaosat import chay, chay_buoc_2

        out = chay_buoc_2() if a.buoc == 2 else chay(max_pages=a.so_trang)
        print(f"Đã lưu kết quả khảo sát vào thư mục: {out.resolve()}")
        print("Hãy nén thư mục này (chuột phải > Send to > Compressed folder) và gửi lại trong thread.")
        return 0

    if a.cmd == "dong-goi":
        return _dong_goi(a)

    # Các chế độ chỉ xem không được sửa tệp kho (kể cả đổi sang WAL hay tạo bảng).
    chi_xem = (
        (a.cmd == "cap-nhat-hieu-luc" and a.chi_xem)
        or (a.cmd in ("tach-lai", "xoa", "nhap-phu-luc", "ra-soat-phu-luc") and not a.xac_nhan)
        or a.cmd == "thong-ke"
    )
    conn = connect(read_only=True, immutable=False) if chi_xem else connect()
    if a.cmd == "thu-thap-vbpl":
        return _thu_thap_vbpl(conn, a)
    if a.cmd == "xoa":
        return _xoa(conn, a)
    if a.cmd == "tach-lai":
        return _tach_lai(conn, a)
    if a.cmd == "nhap-phu-luc":
        return _nhap_phu_luc(conn, a)
    if a.cmd == "ra-soat-phu-luc":
        return _ra_soat_phu_luc(conn, a)
    if a.cmd == "cap-nhat-hieu-luc":
        return _cap_nhat_hieu_luc(conn, a)
    if a.cmd == "nhap":
        meta = {f: getattr(a, f) for f in FIELD_ARGS if getattr(a, f)}
        meta.setdefault("nguon", "thu-cong")
        _, notes = nhap_tep(conn, a.tep, meta)
        print("\n".join(notes))
    elif a.cmd == "nhap-danh-muc":
        base = Path(a.csv).parent
        ok = loi = 0
        with open(a.csv, encoding="utf-8-sig", newline="") as fh:
            for row in csv.DictReader(fh):
                tep = row.pop("tep", "").strip()
                meta = {k: v.strip() for k, v in row.items() if k in FIELD_ARGS and v and v.strip()}
                meta.setdefault("nguon", "thu-cong")
                try:
                    _, notes = nhap_tep(conn, str(base / tep), meta)
                    print("OK  ", " | ".join(notes))
                    ok += 1
                except Exception as e:  # noqa: BLE001 - báo lỗi từng dòng, không dừng cả lô
                    print("LỖI ", tep, "–", e)
                    loi += 1
        print(f"Xong: {ok} văn bản nhập được, {loi} lỗi.")
    elif a.cmd == "quan-he":
        src = find_documents(conn, a.so_nguon, a.co_quan_nguon)
        if len(src) != 1:
            print(f"Văn bản nguồn '{a.so_nguon}': tìm thấy {len(src)} văn bản, cần đúng 1 (thêm --co-quan-nguon).")
            return 1
        add_relation(conn, src[0]["id"], a.loai, a.so_dich, a.co_quan_dich, a.vi_tri_nguon, a.vi_tri_dich, a.ghi_chu)
        print("Đã ghi quan hệ.")
    elif a.cmd == "doc-quan-he":
        from .quanhe import ghi_quan_he

        ids = None
        if a.so:
            ids = []
            for so in a.so:
                rows = find_documents(conn, so)
                if len(rows) != 1:
                    print(f"{so}: tìm thấy {len(rows)} văn bản, cần đúng 1; bỏ qua.")
                    continue
                ids.append(rows[0]["id"])
        kq = ghi_quan_he(conn, ids)
        ten = {r["id"]: r["so_ky_hieu"] for r in conn.execute("SELECT id, so_ky_hieu FROM documents")}
        tong = 0
        for doc_id, qs in kq.items():
            tong += len(qs)
            print(f"{ten[doc_id]}: {len(qs)} quan hệ")
            if a.chi_tiet:
                for q in qs:
                    vt = f" ({q.dst_vi_tri})" if q.dst_vi_tri else ""
                    print(f"    {q.loai} {q.dst_so}{vt} <- {q.src_vi_tri or 'trích yếu/mở đầu'}: {q.can_cu_cau}")
        lien_ket = conn.execute(
            "SELECT count(*) FROM relations WHERE ghi_chu LIKE '%tự đọc%' AND dst_doc_id IS NOT NULL"
        ).fetchone()[0]
        print(f"Xong: {tong} quan hệ tự đọc; {lien_ket} quan hệ trỏ tới văn bản đã có trong kho.")
        print("Các quan hệ này đọc tự động từ nội dung, cần đối chiếu trước khi viện dẫn.")
    elif a.cmd == "thong-ke":
        from .status import CAN_KIEM_TRA, tinh_trang

        docs = conn.execute("SELECT * FROM documents ORDER BY so_ky_hieu").fetchall()
        n_dieu = conn.execute("SELECT count(*) FROM units WHERE loai='dieu'").fetchone()[0]
        print(f"Kho: {len(docs)} văn bản, {n_dieu} điều.")
        can = [d for d in docs if tinh_trang(dict(d))[0] == CAN_KIEM_TRA or d["canh_bao"]]
        if can:
            print(f"\n{len(can)} văn bản cần kiểm tra:")
            for d in can:
                tt, ly_do = tinh_trang(dict(d))
                print(f"- {d['so_ky_hieu']} ({d['co_quan_ban_hanh']}): {tt}. {ly_do or ''} {d['canh_bao'] or ''}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
