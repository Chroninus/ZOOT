# ZOOT — Arknights Local Archive & Emulator-Free Hot-Update

Trình xem dữ liệu **Arknights (CN / Bilibili)** cục bộ trên Windows — xem hồ sơ **Operators** (kỹ năng, bảng chỉ số, module, lore), **Artwork** (Base, Elite 2, Skins, Event CG), **Music & Events** (nghe & tải nhạc BGM chuẩn FLAC từ game) kèm cơ chế **giải nén APK & Hot-Update trực tiếp từ CDN** mà **không cần giả lập Android** và **không cần cài Python** (khi dùng bản `.exe`).

---

## 1. Cần tải những gì trước khi chạy `ZOOT.exe`?

1. **Bộ cài `ZOOT-win64.zip`** (từ mục **Releases** trên GitHub) → giải nén ra một thư mục bất kỳ (ví dụ `D:\ZOOT\`).
2. **File cài đặt game Arknights Android (`.apk`)** *(bắt buộc cho lần đầu)*:
   - Tải file `.apk` Arknights CN bản **Official** hoặc **Bilibili** mới nhất (ví dụ từ trang chủ `ak.hypergryph.com`, Bilibili Game Center, hoặc TapTap CN).
   - Đặt file `.apk` vào thư mục bất kỳ dễ nhớ (ví dụ cùng thư mục cha với `ZOOT`, hoặc `D:\Arknights\mrfz_xxx.apk`).
3. **FFmpeg** *(chỉ cần nếu muốn nghe/tải nhạc FLAC trong tab Music)*:
   - Tải bản Windows build từ <https://www.gyan.dev/ffmpeg/builds/> (`ffmpeg-release-essentials.zip`).
   - Giải nén lấy `ffmpeg.exe` (và `ffprobe.exe`) đặt vào:
     ```
     <thư-mục-ZOOT>\tools\ffmpeg\bin\ffmpeg.exe
     ```
   - *(Hoặc cài `ffmpeg` vào biến môi trường `PATH` của Windows.)*
4. **Microsoft Edge WebView2 Runtime**:
   - Windows 11 đã có sẵn. Nếu dùng Windows 10 chưa có, tải tại: <https://developer.microsoft.com/microsoft-edge/webview2/>

---

## 2. Hướng dẫn chạy lần đầu & giải nén APK / Hot-Update

### Cách 1: Làm trực tiếp trên giao diện `ZOOT.exe` (Khuyên dùng)

1. Mở **`ZOOT.exe`**.
2. Ở lần chạy đầu tiên, thanh **Setup** phía trên sẽ yêu cầu đường dẫn dữ liệu game.
   - Nhập đường dẫn tới **file `.apk`** bạn vừa tải (ví dụ `D:\Arknights\mrfz_2.8.01.apk`) **hoặc** thư mục `assets\AB\Android` nếu bạn đã giải nén sẵn → bấm **Save & Scan**.
   - Nếu đưa vào file `.apk`, ZOOT sẽ tự động giải nén các file `.ab` cốt lõi và nhận diện kênh (`official` / `bilibili`).
3. Bấm nút **trạng thái hệ thống (System / Hot Update)** ở góc phải trên cùng:
   - Bấm **Check CDN** để lấy danh sách cập nhật (`hot_update_list.json`) mới nhất từ máy chủ Hypergryph.
   - Chọn 1 trong 2 chế độ dùng tài nguyên:
     - **Bật `On-Demand CDN Auto-Fetch` (Nhẹ ổ cứng — khuyên dùng)**: Không cần tải trước hàng chục GB; khi bạn bấm xem tranh Operator, Skin, Event CG hay bấm phát bài nhạc nào, ZOOT tự động tải đúng file `.ab` đó về máy và lưu cache cho lần sau.
     - **Đồng bộ theo gói (Profile Sync)** nếu muốn xem **offline 100%**:
       - `ui_icons` (~80 MB): Toàn bộ avatar, chân dung, icon kỹ năng/module/vật phẩm.
       - `gamedata` (~110 MB): Bảng dữ liệu nội bộ `anon/*.bin`.
       - `art` (~4.3 GB): Toàn bộ tranh minh hoạ Operator (Base, E2, Skins).
       - `cg` (~480–650 MB): Toàn bộ Event & Story CG.
       - `music` (~1.2–2.1 GB): Toàn bộ nhạc nền BGM trong game.
       - `zoot` (~5.4 GB): Đầy đủ mọi thứ ZOOT sử dụng.
       - `full` (~18 GB): Đồng bộ toàn bộ 1:1 tài nguyên client Android.

### Cách 2: Giải nén & Hot-Update bằng dòng lệnh `ZOOT-HotUpdate.exe`

Mở PowerShell / CMD tại thư mục chứa `ZOOT-HotUpdate.exe`:

```powershell
# Kiểm tra phiên bản APK, resVersion mới nhất trên CDN và dung lượng từng gói
.\ZOOT-HotUpdate.exe status --apk "D:\Arknights\mrfz_xxx.apk" --out "D:\Arknights\Android_AB"

# Giải nén APK + tải gói cốt lõi cho ZOOT (tự động tận dụng lại file cũ khi có bản mới)
.\ZOOT-HotUpdate.exe sync --apk "D:\Arknights\mrfz_xxx.apk" --out "D:\Arknights\Android_AB" --profile zoot

# Tải thêm riêng 1 gói (ui_icons / gamedata / art / cg / music / full)
.\ZOOT-HotUpdate.exe sync --out "D:\Arknights\Android_AB" --profile music

# Tải lẻ 1 bundle bất kỳ theo từ khoá
.\ZOOT-HotUpdate.exe fetch char_003_kalts --out "D:\Arknights\Android_AB"
```

Sau khi chạy xong, mở `ZOOT.exe` và trỏ đường dẫn tới `D:\Arknights\Android_AB\assets\AB\Android` (hoặc copy `arknights_config.example.json` thành `arknights_config.json` rồi điền sẵn đường dẫn `game_dir`).

---

## 3. Cập nhật khi game ra phiên bản mới

- **Cập nhật nhỏ (Hot-Update tài nguyên / Event mới)**: Không cần tải APK mới — chỉ cần mở `ZOOT.exe` → **Hot Update** → **Check CDN** → bấm **Sync** gói bạn muốn (chỉ tải các file mới/thay đổi, giữ nguyên toàn bộ file cũ).
- **Cập nhật lớn (đổi phiên bản Client APK)**: Tải file `.apk` mới, chạy lại `ZOOT-HotUpdate.exe sync --apk "<file-apk-mới>" --out "<thư-mục-AB-cũ>"` để gộp tăng dần (incremental) mà không phải tải lại từ đầu.

---

## 4. Tự build file `.exe` từ mã nguồn (dành cho nhà phát triển)

Yêu cầu Python 3.10+ (khuyên dùng 3.12) và đã cài thư viện bằng `pip install -r requirements.txt`:

```powershell
# Nhấp đúp BuildExe.bat hoặc chạy trong PowerShell:
powershell -ExecutionPolicy Bypass -File scripts\build_zoot_exe.ps1
```

Script sẽ tự cài `PyInstaller` (nếu chưa có) và xuất ra:
- `dist\ZOOT\ZOOT.exe` (ứng dụng desktop)
- `dist\ZOOT\ZOOT-HotUpdate.exe` (công cụ CLI giải nén APK & đồng bộ CDN)
- `dist\ZOOT-win64.zip` (file nén hoàn chỉnh sẵn sàng upload lên GitHub Releases)
