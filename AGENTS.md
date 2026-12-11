# ZOOT Workspace Rules (Quota-Saving Context)

Workspace `d:\A9GameDatacn\ZOOT` chứa 2 ứng dụng Python + FastAPI + pywebview (WebView2) chạy độc lập trên cùng `.venv` (Python 3.13):
1. **ZOOT (Zeroth Order Oil Tank)** — Trình xem tài nguyên & dữ liệu Arknights CN/Bilibili (Android APK/AB + Windows PC) kèm công cụ Hot-Update CDN không cần giả lập.
2. **Monster Siren Local** — Bản sao offline trang nhạc Monster Siren Records + tải FLAC 24-bit & 7 đĩa đơn NetEase.

## Quy tắc tiết kiệm Quota cho AI mỗi phiên mới
- **Đọc `PROJECT_CONTEXT.md` trước tiên** khi cần nắm kiến trúc, danh sách tính năng, trạng thái build `ZOOT.exe`, hoặc tìm vị trí hàm. **Không** quét toàn bộ thư mục hay đọc trọn các file lớn (`arknights_lib.py` ~4.000 dòng, `web/arknights/app.js` ~2.750 dòng, `arknights_hotupdate.py` ~1.330 dòng) — hãy dùng bảng **Code Map theo dòng** trong `PROJECT_CONTEXT.md` để `read_file` đúng đoạn `StartLine`–`EndLine` cần sửa.
- **Khi chẩn đoán lỗi runtime:** Chỉ đọc ~60–100 dòng cuối của các file log xoay vòng (tối đa 512 KB/file):
  - `data/arknights_native.log` (ZOOT desktop & FastAPI server)
  - `data/hotupdate.log` (CLI `HotUpdate.bat` / `arknights_hotupdate.py`)
  - `data/native.log` (Monster Siren desktop)
- **Dữ liệu game cố định bên ngoài workspace:**
  - Thư mục AssetBundle Android cố định: `D:\A9GameDatacn\Arknights_Android\assets\AB\Android` (lưu trong `arknights_config.json`).
  - File `.apk` gốc đặt tại `D:\A9GameDatacn\*.apk` (hàm `find_latest_apk()` tự chọn bản mới nhất).
- **Cập nhật tài liệu:** Khi thêm/sửa tính năng lớn, thay đổi cấu trúc dòng đáng kể, hoặc build lại `ZOOT.exe`, hãy cập nhật lại mục tương ứng trong `PROJECT_CONTEXT.md`.
