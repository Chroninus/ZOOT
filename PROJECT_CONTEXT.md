# ZOOT — Bản Đồ Kiến Trúc, Thống Kê Tính Năng & Định Hướng Cải Thiện

> Cập nhật lần cuối: **2026-12-09**
> Tài liệu này giúp nắm bắt nhanh toàn bộ trạng thái dự án để không phải đọc lại hàng nghìn dòng mã nguồn mỗi phiên làm việc mới.

---

## 1. Tổng quan môi trường & Đường dẫn cố định

- **Thư mục dự án:** `D:\A9GameDatacn\ZOOT` (đổi tên từ `Default Project`, đã vá `.venv` và tạo lại `.lnk`).
- **Môi trường Python:** `.venv\Scripts\python.exe` (Python 3.13, đã cài `UnityPy 1.25.4`, `astc-encoder-py`, `etcpak`, `texture2ddecoder`, `fmod_toolkit`, `pyfmodex`, `lz4`, `Pillow`, `fastapi`, `uvicorn`, `pywebview`).
- **FFmpeg nội bộ:** `tools\ffmpeg\bin\ffmpeg.exe`.
- **Nguồn dữ liệu game Android cố định:**
  - Cấu hình hiện tại (`arknights_config.json`): `D:\A9GameDatacn\Arknights_Android\assets\AB\Android` (`on_demand_hotupdate: true`).
  - File APK gốc: `D:\A9GameDatacn\mrfz_2.8.01_24_20261124_111602_79cf6.apk` (kênh `bilibili`, tự động nhận diện file `*.apk` mới nhất trong `D:\A9GameDatacn\`).
- **Tình trạng đóng gói `ZOOT.exe`:**
  - **ĐANG CŨ (Outdated):** `ZOOT.exe` (và `dist\ZOOT.exe`) được build lúc `2026-12-09 11:42 AM`, **chưa có** toàn bộ đợt nâng cấp Android AB, Hot-Update không cần giả lập, On-Demand CDN và đường dẫn cố định `Arknights_Android` (viết lúc `5:05 PM – 10:35 PM`).
  - Lưu ý khi chạy: Hiện tại nên chạy bằng **`ZOOT.lnk` / `ZOOT.bat` / `ZOOT.pyw`** (luôn chạy code mới nhất qua `.venv`).
  - Lưu ý khi muốn build lại `ZOOT.exe`: `.venv` hiện **chưa cài `pyinstaller`**; cần `pip install pyinstaller` vào `.venv` và kiểm tra lại `build_zoot_exe.py` trước khi build.

---

## 2. Bản đồ File & Số dòng (Code Map để đọc đúng đoạn cần thiết)

### A. Nhánh ZOOT (Arknights Asset & Data Viewer)

| File | Dòng | Vai trò chính |
| :--- | :---: | :--- |
| `ZOOT.pyw` / `ZOOT.bat` / `ZOOT.lnk` | ~16 | Điểm chạy không cửa sổ console (tự nạp `.venv\Lib\site-packages`), gọi `arknights_native.main()`. |
| `zoot_paths.py` | 32 | Phân tách `RESOURCE_ROOT` (`sys._MEIPASS` khi đóng băng `.exe`) và `APP_ROOT` (thư mục ghi `cache/`, `data/`, config). |
| `arknights_native.py` | 177 | Cửa sổ desktop `pywebview` (1480×920), chọn cổng trống từ `8791`, chạy Uvicorn nền, ghi log xoay vòng `data/arknights_native.log` (512 KB × 2). |
| `arknights_app.py` | 680 | FastAPI backend: phục vụ UI tĩnh + toàn bộ REST API `/api/*` (Operators, Art, CG, Music, Events, Hot-Update). |
| `arknights_lib.py` | 4.241 | Lõi xử lý dữ liệu & giải mã Unity AssetBundle (chi tiết bảng chỉ mục dòng bên dưới). |
| `arknights_hotupdate.py` | 1.350 | Engine & CLI (`HotUpdate.bat`) đồng bộ tài nguyên Android từ `.apk` + CDN Hypergryph và làm mới bảng dịch CN/EN (`texts` / phím `7`); ghi log `data/hotupdate.log`. |
| `web/arknights/index.html` | 316 | Giao diện Topbar 1 dòng với **3 tab tinh gọn** (`Operators`, `Artwork`, `Music & Events`), Lightbox Zoom/Pan, Modal System & Hot-Update. |
| `web/arknights/app.js` | 2.832 | Logic frontend SPA của ZOOT (chi tiết bảng chỉ mục dòng bên dưới). |
| `web/arknights/app.css` | 2.032 | Theme *Rhodes Island Tactical Slate* (`#0e1117 → #171c26`), tự fit 100% chiều cao/rộng tranh không cắt đáy. |
| `build_zoot_exe.py` | 113 | Script gọi PyInstaller đóng gói `ZOOT.exe` (`--onefile --windowed`). |

#### Chỉ mục đoạn dòng trong `arknights_lib.py` (4.241 dòng)
- **Dòng `1–132`**: Khởi tạo đường dẫn `CACHE` (`cache/arknights`), URL mirror GitHub CN (`Kengxxiao`) & EN (`ArknightsAssets`), `KNOWN_GAME_DIRS`, `FFMPEG_CANDIDATES`.
- **Dòng `133–240`**: Tiện ích đọc/ghi JSON nguyên tử, SHA1, định dạng ngày giờ, chuẩn hóa tên tiếng Anh/Latin (`_english_display_name`).
- **Dòng `241–310`**: `_install_lz4ak()` — vá `UnityPy` để giải mã chuẩn nén LZ4 riêng của Arknights (từ bản 2.5+).
- **Dòng `311–812`**: Nhận diện đa nguồn cài đặt (`_resolve_install_layout`: `.apk`, `assets/AB/Android`, PC `StreamingAssets/AB/Windows`), xóa hậu tố mã băm 6 ký tự (`_strip_bundle_hash`), chỉ mục `_FileIndex` ưu tiên gói mới trong `hot_update_list.json`, và `find_bundle(..., allow_remote=True)` tự động tải lẻ từ CDN.
- **Dòng `813–903`**: Tải và kiểm tra trạng thái 12 bảng JSON dữ liệu game CN + lớp phủ dịch tiếng Anh EN + `releasever.json` (cache 7 ngày).
- **Dòng `904–1049`**: `render_description()` & `_blackboard_rows()` — nội suy tham số kỹ năng/thiên phú và thẻ màu `<@ba.vup>` thành HTML/plain text.
- **Dòng `1050–2245`**: Lớp `GameData` — tổng hợp Operators (kèm `subProfession`, `faction`, `artist`), chỉ số theo cấp/Elite, phạm vi đánh, kỹ năng (Lv1–M3 + nguyên liệu), thiên phú, Module Stage 1–3, Summon, CV, hồ sơ (`profile`), Events chuẩn hóa 6 nhóm (`category`, `isMinor`) & Patches.
- **Dòng `2246–2650`**: **Music** — ánh xạ 100% 131 thư mục nhạc (`0` thư mục thiếu tên/ngày), phân loại vai trò (`Boss`, `Battle`, `Story`, `Menu`), nối `_intro` + `_loop` và chuyển mã **FLAC** (`compression_level 5`).
- **Dòng `2651–3231`**: **Art & Portraits** — danh mục tranh E0/E1/E2 & Skin (kèm `skinGroupName` Brand & `artist` Họa sĩ), giải mã `Texture2D` (ASTC/ETC2 + `[alpha]`), cắt chân dung & avatar, xuất PNG & WebP.
- **Dòng `3232–3563`**: Trích xuất & cache WebP cho icon **Module** (`3232–3318`), **Vật phẩm** (`3319–3405`), và **Hệ/Nhánh nghề/Phe phái/Tiềm năng/Kỹ năng** (`3406–3563`).
- **Dòng `3564–4021`**: **Event CG** — quét nền `avg/imgs/*.ab`, gộp CG lẻ `avg/images/*.ab` (local + CDN từ xa), đối chiếu sự kiện qua `data/arknights_cg_events.json`.
- **Dòng `4022–4241`**: `classify_event_category()`, `classify_music_category()`, hàm `status()` và xóa cache.

#### Chỉ mục đoạn dòng trong `arknights_hotupdate.py` (1.331 dòng)
- **Dòng `1–235`**: Tự động tìm `.apk` mới nhất (`find_latest_apk`), thư mục cố định `DEFAULT_AB_DIR`, và định nghĩa **9 profile đồng bộ** (`ui_icons`, `gamedata`, `essential`, `art`, `cg`, `music`, `spine`, `zoot`, `full`).
- **Dòng `236–337`**: Đọc trực tiếp file `.apk` (`distributor.txt`, `U8Config.json`, `hot_update_list.json`) nhận diện kênh `bilibili`/`official` và chép bù gói nền từ `.apk` ở tốc độ ổ cứng (`seed_from_apk`).
- **Dòng `338–494`**: Truy vấn `network_config` → `Android/version` → tải & cache `hot_update_list.json` (~16.085 gói) từ `ak.hycdn.cn`.
- **Dòng `495–666`**: Đối chiếu chênh lệch (`plan_hot_update`, `summarize_profiles`), kiểm tra kích thước + cache MD5 (`.hot_update_state.json`, xử lý cả hash 4 ký tự đặc thù của `packInfos`).
- **Dòng `667–806`**: Tải file `.dat` (ZIP), giải nén nguyên tử `.ab`/`.bin`/`.idx`/`.usm`, tải lẻ tức thì (`fetch_bundle_on_demand`) và dọn file mã băm cũ (`clean_stale_bundles`).
- **Dòng `807–1056`**: `HotUpdateJob` — tiến trình tải đa luồng nền (mặc định 12 luồng), đo tốc độ MB/s, hỗ trợ hủy giữa chừng cho giao diện ZOOT.
- **Dòng `1057–1331`**: Giao diện CLI (`status`, `sync`, `fetch`, và menu tương tác chọn phím `1–6` khi bấm đúp `HotUpdate.bat`), ghi log xoay vòng vào `data/hotupdate.log`.

#### Chỉ mục đoạn dòng trong `arknights_app.py` (680 dòng)
- **Dòng `1–177`**: Khởi động nền (`_startup`), `/api/status`, `/api/setup`, `/api/gamedata/refresh`, xóa cache.
- **Dòng `178–295`**: `/api/operators` (kèm `subProfession`, `faction`, `artist`), `/api/operator/{char_id}`, `/api/scales`, `/api/avatar/{char_id}`, `/api/module-icon/{equip_id}`, `/api/icon/{kind}/{key}`, `/api/item-icon/{icon_id}`.
- **Dòng `296–393`**: `/api/art`, `/api/art/thumb`, `/api/art/full`, `/api/cg/thumb`, `/api/cg/full`.
- **Dòng `394–538`**: Streaming HTTP Range 206 (`_range_response`), `/api/music` (kèm `category`, `year`, `role`), `/api/music/stream/{track_id}`, `/api/music/download/{track_id}`.
- **Dòng `539–572`**: `/api/events`, `/api/patches`, `/api/gamedata/status`.
- **Dòng `573–680`**: `/api/hotupdate/status`, `/api/hotupdate/check`, `/api/hotupdate/start`, `/api/hotupdate/cancel`, `/api/hotupdate/ondemand`.

#### Chỉ mục đoạn dòng trong `web/arknights/app.js` (2.826 dòng)
- `1–397`: Hằng số, state toàn cục, helper định dạng, clipboard & engine Zoom/Pan (`wireZoomPanStage`).
- `398–686`: Chuyển ngôn ngữ toàn cục `EN`/`中文`, pill trạng thái Header gọn 1 dòng & nạp dữ liệu 4 tab.
- `687–819`: Lưới **Operators** kiểu *Krooster* (lọc Class có icon, Độ hiếm `6★–1★`, Vị trí, Nhánh nghề, Phe phái, ẩn `MODE`).
- `820–1563`: Trang chi tiết **Operator Dashboard** kiểu *Sanity;Gone* (`Prev/Next` nhân vật, ưu tiên mở tranh E2 độ phân giải gốc có lăn chuột Zoom/Pan, chỉ số, kỹ năng mặc định M3, thiên phú, Module, Lore).
- `1564–1797`: Tab **Artwork** (mặc định mở thẳng **`Elite 2`**, lọc **Outfit Brand** & **Họa sĩ** kiểu *Rhodes Style*, lọc **Story Event** cho CG, chỉnh cỡ lưới `S/M/L`) & **Lightbox** Zoom/Pan + đổi nền `Slate/Black/Gray/Light`.
- `1798–2022`: Tab **Music 2 cột Master–Detail** (cột trái lọc nhóm & nhảy nhanh Năm cho 129 album sự kiện; cột phải hiển thị bài hát gắn nhãn `Boss`/`Battle`/`Story`/`Menu` & vòng xoay giải mã FLAC).
- `2023–2174`: Tab **Events Hub** (6 nhóm sạch sẽ, ẩn mặc định 152 sự kiện điểm danh nhỏ, nhảy Năm & nút nhảy chéo sang `🎵 BGM` và `🖼 CG`).
- `2175–2826`: Modal **System & Hot-Update**, gắn sự kiện DOM (`wireEvents`) & `boot()`.

### B. Các công cụ khác cùng chung Workspace
- **Monster Siren Local:** `MonsterSiren.pyw`, `Monster Siren.lnk`, `native.py` (cổng `8787`, log `data/native.log`), `app.py`, `media_lib.py`, `nea_stream.py`, `site/`, `web/*.html`. Hoàn toàn độc lập với ZOOT.
- **Reroll Assistant:** `reroll_assistant.py` + `RerollAssistant.spec` (tiện ích độc lập).

---

## 3. Thống kê đầy đủ tính năng mới nhất của ZOOT (đến 2026-12-09)

1. **Đọc đa định dạng Client (Android & Windows PC):**
   - Hỗ trợ trực tiếp thư mục Android cố định (`D:\A9GameDatacn\Arknights_Android\assets\AB\Android`), thư mục giải nén APK, file `.apk` gốc, hoặc thư mục cài đặt PC (`StreamingAssets\AB\Windows` + `PersistentData\Bundles`).
   - Giải mã trọn vẹn chuẩn nén **LZ4-AK** mới của Arknights, texture **ASTC / ETC2** trên Android (tự động ghép mặt nạ tách rời `[alpha]`), và âm thanh **FMOD AudioClip**.
   - Bộ chỉ mục `_FileIndex` tự động khử hậu tố mã băm 6 ký tự (`.a49dd4.ab`) và ưu tiên phiên bản mới nhất khớp với `hot_update_list.json` mà không bị xung đột trùng tên file giữa `chararts/`, `charpack/` và `skinpack/`.

2. **Công cụ Hot-Update Android không cần giả lập (CLI + Giao diện trong App):**
   - **Tự động cập nhật cộng dồn (Delta/Incremental Sync):** Tự tìm file `*.apk` mới nhất ở `D:\A9GameDatacn\`, giữ nguyên dữ liệu cũ trong `Arknights_Android`, trích xuất bù file nền từ `.apk` mới và chỉ tải phần chênh lệch từ CDN `ak.hycdn.cn`.
   - **9 gói cấu hình linh hoạt:** `ui_icons` (78 gói), `gamedata` (156 gói), `essential` (2.032 gói), `art` (2.793 gói), `cg` (351 gói), `music` (612 gói), `spine` (583 gói), `zoot` (4.387 gói — mọi thứ ZOOT dùng), `full` (16.085 gói — full 100% client).
   - **2 cách điều khiển:** Bấm đúp `HotUpdate.bat` (có menu tương tác phím `1–6`) hoặc mở nút **Hot Update** ngay trên thanh trên cùng của ZOOT (có thanh tiến trình, tốc độ MB/s, nút hủy và tùy chọn xóa file `.ab` mã băm cũ `--clean-stale`).

3. **Tự động tải lẻ tức thì từ CDN (On-Demand Auto-Fetch):**
   - Khi bật `On-Demand Auto-Fetch`, người dùng không bắt buộc tải trước hàng GB nhạc hay CG: danh sách 612 bài BGM và hàng trăm Event CG lẻ vẫn hiển thị đầy đủ; bấm xem tranh/skin/CG hoặc bấm phát bài nhạc nào chưa có trên máy, ZOOT tự tải đúng gói `.dat` vài MB từ CDN về giải nén và hiển thị ngay.

4. **Giao diện *Rhodes Island Tactical Slate* & Tra cứu Nhân vật (Tab 01 — Operators, 473 nhân vật):**
   - Tông xám đá phiến nhiều lớp dịu mắt (`#0e1117 → #171c26`), bỏ hoàn toàn nền ca rô và phông pixel `VT323`; Header thu gọn 1 dòng (**3 Tab tinh gọn**) kèm nút chuyển ngôn ngữ toàn cục **`EN / 中文`** và 1 pill trạng thái hệ thống duy nhất.
   - Chế độ **`[Roster | Patches]`** chuyển đổi giữa lưới nhân vật và lịch sử nhân vật ra mắt theo từng đợt bản vá; dropdown **Sub-class** tự đo và khóa cứng theo độ rộng nhánh dài nhất nên không bao giờ nhảy kích thước khi bấm đổi Class.
   - Trang chi tiết kiểu *Sanity;Gone*: mở sẵn tranh **Elite 2** tự động fit khít 100% chiều cao & chiều rộng khung cửa sổ (không bị che khuất phần dưới), hỗ trợ **lăn chuột Zoom & kéo Pan** + nút `‹ / ›` chuyển nhân vật.

5. **Kho Tranh, Skin Brand & Event CG (Tab 02 — Artwork, 3.138 mục):**
   - **Mặc định mở thẳng vào `Elite 2`** (434 tranh E2) trên nền Slate mịn, tùy chỉnh cỡ thẻ `S / M / L`.
   - Sắp xếp theo **Tên Họa sĩ (`Illustrator A → Z`)**, lọc theo **Dòng trang phục (`Outfit Brand`)** ở mục `Skins` và lọc theo Sự kiện ở mục `Event CG`; Lightbox tự fit 100% chiều cao/rộng + Zoom/Pan + nhảy sang hồ sơ Operator.

6. **Kho Nhạc & Sự Kiện Hợp Nhất 2 Cột (Tab 03 — Music & Events, 129 album / 612 bản nhạc / 180 sự kiện nội dung):**
   - Đã gộp trọn vẹn tab `Events` vào `Music & Events` (loại bỏ tab thứ 4 rời rạc vì client Hypergryph không lưu map/cốt truyện sự kiện cũ trong `activity_table`): mỗi Album Sự kiện ở cột phải hiển thị luôn **Tên EN/CN, Thời gian bắt đầu → kết thúc, Các Operator ra mắt cùng đợt (bấm mở hồ sơ), nút `🖼 View Event CGs` và danh sách bài BGM** (kèm chế độ `[Event OST | All Events]`).

8. **Hệ thống Log xoay vòng tiết kiệm dung lượng:**
   - Mọi chế độ chạy đều ghi log xoay vòng tối đa `512 KB` (+ 1 file `.1`): `data/arknights_native.log` (ZOOT UI & Web server), `data/hotupdate.log` (CLI Hot-Update), `data/native.log` (Monster Siren).

---

## 4. Đánh giá & Các hướng cải thiện ZOOT tiếp theo

Dựa trên kiểm tra mã nguồn và kho tài nguyên hiện có trong `D:\A9GameDatacn\Arknights_Android\assets\AB\Android`, dưới đây là các hướng nâng cấp giá trị cao nhất (xếp theo độ thực tế và hiệu quả):

### Hướng 1 — Đóng gói lại `ZOOT.exe` chuẩn & Tối ưu tốc độ khởi động (Ưu tiên ngắn hạn)
- **Hiện trạng:** `ZOOT.exe` đang ở bản cũ sáng `12/9` và dùng chế độ PyInstaller `--onefile` (~29.5 MB). Với `--onefile`, mỗi lần mở app Windows phải giải nén toàn bộ `UnityPy`, `fmod_toolkit`, `pythonnet` ra `%TEMP%\_MEI...` gây chậm 3–6 giây.
- **Đề xuất:**
  1. Cài `pyinstaller` vào `.venv`, kiểm tra bổ sung `arknights_hotupdate` vào quá trình build và cập nhật lại `ZOOT.exe`.
  2. Cân nhắc thêm chế độ build `--onedir` (hoặc giữ `--onefile` cho bản mang đi, còn trên máy dùng `ZOOT.lnk` / `--onedir`) để mở cửa sổ lên tức thì (< 0.5 giây).

### Hướng 2 — Trình nghe Thoại Lồng Tiếng Nhân Vật (Operator Voice Lines Player)
- **Hiện trạng:** ZOOT đã tải sẵn `charword_table.json` (cả bản CN và EN chứa toàn bộ lời thoại phụ đề của từng nhân vật), nhưng mới chỉ dùng để lấy tên diễn viên lồng tiếng (CV).
- **Đề xuất:** Thêm tab phụ **`Voices`** ngay trong khung chi tiết nhân vật (cạnh `Info` và `Profile`):
  - Hiển thị toàn bộ lời thoại (Chào hỏi, Triển khai, Tuyệt kỹ 1–4, Thăng cấp, Tin cậy...) kèm phụ đề EN/CN.
  - Kết hợp với **On-Demand CDN**: khi bấm nút Play ở câu thoại nào (chọn ngôn ngữ JP / CN / EN / KR / Phương ngữ), ZOOT mới tải lẻ đúng gói `audio/sound_beta_2/voice*/char_xxx.ab` (~1–3 MB) từ CDN về phát ngay mà không tốn hàng GB ổ cứng tải sẵn toàn bộ gói voice.

### Hướng 3 — Khai thác 583 gói `spine` đã tải sẵn: Xem Chibi Chiến Đấu & Tranh Động (Live2D / Dynamic Illust)
- **Hiện trạng:** Máy của bạn đã đồng bộ **100% profile `spine` (`583 / 583` file)** gồm Chibi chiến đấu/căn cứ (`charpack/`, `building/`), NPC (`npcpack/`) và Tranh động E2 / Skin L2D (`arts/dynchars/`), nhưng giao diện ZOOT chưa có trình hiển thị chúng.
- **Đề xuất:** Nhúng `spine-player` / WebGL nhẹ vào khung xem nhân vật & Lightbox để:
  - Xem hoạt ảnh Chibi (`Idle`, `Attack`, `Skill`, `Die`, `Move`), đổi Skin Chibi, xuất ảnh GIF/WebM trong suốt.
  - Phát trực tiếp **Dynamic Illustration (L2D/Spine)** cho các Operator Limited và Skin động từ `arts/dynchars/*.ab`.

### Hướng 4 — Đọc trực tiếp bảng dữ liệu nội bộ `anon/*.bin` từ Client (Không phụ thuộc độ trễ GitHub)
- **Hiện trạng:** Bạn đã đồng bộ đủ **156 / 156 file `anon/*.bin` + `.idx`** mới nhất từ CDN Hypergryph, nhưng `arknights_lib.py` vẫn đang tải JSON từ GitHub `Kengxxiao/ArknightsGameData`. Mỗi khi server CN vừa bảo trì xong sự kiện mới, kho GitHub cộng đồng thường trễ vài giờ đến vài ngày (hoặc ngừng cập nhật).
- **Đề xuất:** Bổ sung bộ giải mã AES/FlatBuffers cho `anon/*.bin` (dựa trên bảng ánh xạ `.idx`) làm nguồn dữ liệu chính hoặc nguồn dự phòng tức thì ngay giây đầu tiên game mở server, chỉ dùng GitHub EN để đắp bản dịch tiếng Anh.

### Hướng 5 — Hoàn thiện trải nghiệm On-Demand CG & Phát Nhạc Tức Thì
- **Hiển thị đủ 100% Event CG từ xa:** Hiện tại `cg_entries()` đã liệt kê từ xa 237 CG lẻ trong `avg/images/`, nhưng 114 gói CG đóng gộp trong `avg/imgs/*.ab` chỉ hiện ra nếu file đã nằm sẵn trên đĩa. Có thể dùng sẵn bảng ánh xạ `textureOwners` trong `data/arknights_cg_events.json` hoặc thêm nút tải nhanh riêng `avg/imgs` để thấy đủ 100% CG ngay từ đầu.
- **Giảm độ trễ phát nhạc lần đầu & Tải hàng loạt:** Lần đầu phát 1 bài BGM mới, server đang nén FLAC mức tối đa (`-compression_level 8`) xong mới trả luồng âm thanh. Hạ xuống mức `4–5` (nhanh gấp ~3 lần, dung lượng chênh < 1%) hoặc thêm nút **"Download Event BGM (ZIP)"** theo từng sự kiện tương tự Monster Siren.

### Hướng 6 — Tách nhỏ `arknights_lib.py` & Cầu nối sang Monster Siren Local
- **Modular hóa mã nguồn:** Tách `arknights_lib.py` (3.991 dòng) thành gói `zoot_core/` (`bundles.py`, `gamedata.py`, `art.py`, `cg.py`, `music.py`, `icons.py`) giữ nguyên `arknights_lib.py` làm facade tương thích ngược — vừa sạch code vừa giúp AI chỉ cần đọc file 300–500 dòng mỗi lần bảo trì.
- **Liên kết với Monster Siren Local:** Vì Monster Siren Local nằm ngay chung thư mục, các bài BGM trong tab Music của ZOOT có thể gắn thêm nút *"Nghe bản OST chính thức (24-bit FLAC / Lyrics)"* mở thẳng bài tương ứng bên Monster Siren nếu có.
