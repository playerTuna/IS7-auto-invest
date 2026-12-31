# Arknights IS7 (The Black Flow) — Originium Ingot Auto-Farmer

Tool tự động farm **Originium Ingots** (Prospective Investment System) trong chế độ **Integrated Strategies 7 — *The Black Flow of the Drowning Seekers*** (server **YoStarEN**) bằng **Python + MaaFramework v6 (`maafw==6.0.0`)**.

Chạy trực tiếp trên **Windows (không cần WSL)** với cơ chế **tự động dò giả lập & ADB giống MAA**, **Check Screenshot giống MAA**, và có sẵn pipeline đóng gói thành **`.exe` portable**.

---

## Tính năng chính

- **Chạy thuần Windows — 0 cấu hình thủ công:**
  - Tự động dò giả lập đang chạy (**LDPlayer 9/14, MuMu 12, BlueStacks 5, Nox, MEmu...**) bằng `Toolkit.find_adb_devices()` của MaaFramework + tự quét thư mục cài đặt phổ biến trên ổ `C:`–`F:`.
  - Hỗ trợ 2 cách dùng tối giản: tải **bản Release `.exe`** (0 bước cài đặt) hoặc bấm đúp **`start_farm.bat`** (tự cài môi trường lần đầu).
- **Check Screenshot giống MAA (`--check-screenshot` / menu `[2]`):**
  - Tự kết nối giả lập, tự fallback phương thức chụp màn hình nếu ảnh bị đen, đo tốc độ chụp (`ms`), kiểm tra tỷ lệ **16:9** (`1280×720`) + độ sáng ảnh + trạng thái game Arknights đang mở, lưu `debug/screen.png` và **tự bật ảnh xem thử**.
- **Nhận diện ưu tiên điểm ảnh (Pure-Pixel / TemplateMatch-first):** Không bị gãy bởi font chữ cách điệu của IS7; chỉ dùng OCR ở các phần chữ sans-serif chuẩn (Movement Drawer, Home `Terminal`, `Stream Stack`, popup xác nhận).
- **Chiến thuật 0-combat với Special Squad + E2 Mechanist:**
  - Độ khó **Security Clearance `MIN` (0)**, **Special Squad** (E1 Mechanist + 5 Reserve Ops), **Steady Win** (Defender Rec. Voucher).
  - Tự promote **Mechanist lên E2** và bỏ qua các voucher còn lại.
- **Tự động tận dụng `Structural Principle` (fallback `Standard Engine`):** Hoạt động tốt cho cả tài khoản **đã mở khóa** lẫn **chưa mở khóa** mốc nâng cấp Mechanist.
- **Tự động khôi phục & Crash Guard:**
  - Nếu bị miss-click văng sang màn hình khác hoặc bị đá ra sảnh chính lúc reset ngày (18h), tool tự đi theo luồng an toàn: `Any Screen -> QuickSwitch -> Home -> Terminal -> Integrated Strategies -> Stream Stack -> IS7`.
  - Nếu game bị **crash / văng ra Android launcher**, tool phát hiện qua ADB và **dừng an toàn** (không tự mở lại / không tự đăng nhập lại).
- **Thu nhỏ giả lập vẫn farm bình thường** & tự gọi `tasker.clear_cache()` mỗi vòng chống tràn RAM khi treo vô hạn.

---

## Hướng dẫn sử dụng nhanh (Windows — Không cần WSL)

### Chuẩn bị trên giả lập (chỉ làm 1 lần)
1. Đặt độ phân giải giả lập (LDPlayer / MuMu / BlueStacks...) là **16:9 — `1280×720`** (DPI 240).
2. Bật **ADB debugging** trong phần cài đặt giả lập (ví dụ LDPlayer: *Settings -> Other Settings -> ADB debugging -> Open local connection*).
3. Mở game **Arknights (YoStarEN)**, vào chế độ IS7 (*The Black Flow*), đặt độ khó sẵn là **Security Clearance `MIN` (0)** (có thể đứng ở sảnh IS7 `EXPLORE` hoặc sảnh chính Home).

### Cách 1: Dùng bản Release Portable `.exe` *(Khuyên dùng — 0 bước cài đặt)*
1. Tải **`IS7-Auto-Invest-win64.zip`** từ mục **Releases** trên GitHub và giải nén.
2. Mở giả lập & vào game Arknights.
3. Bấm đúp **`IS7-Auto-Invest.exe`**:
   - Nhấn **`2`** nếu muốn chạy **Dò giả lập & Check Screenshot** (tự mở ảnh kiểm tra giống MAA).
   - Nhấn **`Enter`** (hoặc **`1`**) để bắt đầu **Auto-Farm vô hạn** (`Ctrl+C` để dừng an toàn).

### Cách 2: Tải Source code & bấm đúp `start_farm.bat` *(Chỉ 1 file duy nhất)*
1. Bấm **Code -> Download ZIP** (hoặc `git clone https://github.com/playerTuna/IS7-auto-invest.git`) và giải nén.
2. Mở giả lập & vào game Arknights.
3. Bấm đúp **`start_farm.bat`**:
   - Lần đầu tiên script tự kiểm tra Python 3.10+ (nếu máy chưa có sẽ hỏi nhấn `Y` để cài hộ bằng `winget`), tự tạo `.venv-win` và cài `maafw==6.0.0` + `numpy`.
   - Từ lần thứ 2 trở đi mở thẳng menu tương tác:
     ```text
     ========================================================
       Arknights IS7 (BlackFlow) — Originium Ingot Farmer
       Emulator : LDPlayer (emulator-5554) [toolkit]
     ========================================================
       [1] Start Auto-Farm IS7 (Default - press Enter)
       [2] Auto-Detect Emulator & Check Screenshot (open image)
       [3] Test 1 Farm Cycle / Select Emulator
       [0] Exit
     ```

### Cách 3: Dùng qua dòng lệnh (PowerShell / WSL / Linux)
```bash
# Mở menu tương tác (mặc định khi không truyền cờ)
python main.py

# Tự dò tất cả giả lập đang mở (giống MAA)
python main.py --detect-adb

# Kiểm tra kết nối + Check Screenshot (16:9, không đen, tốc độ ms) & mở ảnh xem thử
python main.py --check-screenshot --open

# Chạy farm vô hạn (hoặc giới hạn 1 vòng bằng --max-runs 1)
python main.py --run
python main.py --run --max-runs 1

# Khi mở nhiều giả lập cùng lúc: chọn giả lập theo số thứ tự từ --detect-adb và lưu vào config.json
python main.py --detect-adb --device-index 1 --save-adb
```
> Trên WSL/Linux, vẫn có thể dùng `./run.sh` hoặc `.venv/bin/python main.py ...`; tool tự nhận diện WSL để ép `RawWithGzip` + `AdbShell` khi gọi Windows `adb.exe`.

---

## Cơ chế `Structural Principle` & Chiến thuật nhảy thẳng vào Rogue Trader

![Structural Principle](resource/extra_resources/Structual_Principle.png)

### 1. `Structural Principle` là gì?
- Khi chọn **Special Squad** và promote **Mechanist** lên **E2** bằng Defender Recruitment Voucher, người chơi nhận được vật phẩm di chuyển (Movement Artifact) cho phép di chuyển tự do trên bản đồ IS7 thay vì đi từng bước thông thường (`Walk`).
- Có **2 trường hợp** tùy tiến độ nâng cấp Mechanist của tài khoản:
  1. **Đã mở khóa mốc nâng cấp (`Structural Principle`):**
     - Mô tả trong game: *"Once equipped, can move to **any node** (3x uses)"* (3 lượt dùng).
     - Cho phép **nhảy thẳng 1 bước tới BẤT KỲ node nào** trên bản đồ Tầng 1, bỏ qua hoàn toàn mọi hàng rào node chiến đấu chắn đường.
  2. **Chưa mở khóa (`Standard Engine`):**
     - Chỉ cho phép di chuyển tự do trong **8 ô xung quanh** vị trí hiện tại.
     - Tool tự động tìm đường 0-combat trên lưới 3×5 để đi vòng tới Rogue Trader; nếu bị tường combat chắn kín thì tự `Abandon` để sang vòng mới.

### 2. Cách pipeline tự nhận diện & chuyển chế độ
Sau khi vào bản đồ Tầng 1 và thu nhỏ bản đồ (`IS7_MapZoomOut`), tool mở ngăn kéo Movement (`IS7_EquipEngineOpen`) và kiểm tra theo thứ tự:
1. **`IS7_EquipStructuralPrinciple`** (ưu tiên số 1): Nhận diện bằng `TemplateMatch` (`bf_movement_m11.png`) kết hợp `OCR` (`"Structural Principle"` / `"any node"`).
   - Nếu thấy -> trang bị và gọi `IS7_SetModeAnyNode` chuyển navigator sang chế độ `mode = "any_node"`.
   - Navigator lập tức **nhảy thẳng 1 click** tới tọa độ Rogue Trader cố định của bản đồ Tầng 1 hiện tại.
2. **`IS7_EquipEngineSelect`** (fallback khi chưa có `Structural Principle`): Trang bị `is7_movement_engine.png` và chạy chế độ `mode = "surrounding_8"` (0-combat).

### 3. Bản đồ Tầng 1 & Vị trí Rogue Trader cố định

![Floor 1 Rogue Trader Locations](resource/extra_resources/Rogue-Trade-Locations.png)

Trên bản đồ Tầng 1 của IS7 (lưới 3 hàng × 5 cột, bước lưới `101px`), loại node đổi ngẫu nhiên nhưng **vị trí Rogue Trader là cố định** theo 3 mẫu bản đồ (tham khảo từ [IS Central — IS7 Black Flow](https://is-central.github.io/is7-black-flow/is7-general-information/#rogue-trader) và `resource/map/floor1_templates.json`):

| Mẫu bản đồ Tầng 1 | Vị trí xuất phát `(row, col)` | Tọa độ X khởi đầu (1280×720) | Vị trí Rogue Trader cố định | Hành vi với `Structural Principle` |
| :--- | :---: | :---: | :---: | :--- |
| `floor-1-vertical-fork` | `(1, 2)` | `x ≈ 640` | `(0, 1)` (và `(1, 4)`) | Nhảy 1 bước thẳng tới `(0, 1)` |
| `floor-1-single-exit` | `(1, 1)` | `x ≈ 539` | `(1, 3)` | Nhảy 1 bước thẳng tới `(1, 3)` |
| `floor-1-horizontal-fork` | `(1, 0)` | `x ≈ 438` | `(1, 3)` | Nhảy 1 bước thẳng vượt tường combat tới `(1, 3)` |

---

## Đóng gói bản Portable `.exe` (dành cho người phát triển)

### Build cục bộ trên Windows PowerShell
```powershell
powershell -ExecutionPolicy Bypass -File scripts/build_exe.ps1
```
Kết quả xuất ra tại `dist\IS7-Auto-Invest\IS7-Auto-Invest.exe` và file nén sẵn `dist\IS7-Auto-Invest-win64.zip` (dạng `--onedir` để giữ `config.json` và `resource/` bên ngoài, khởi động nhanh và dễ chỉnh sửa).

### Build tự động bằng GitHub Actions
Repo đã kèm sẵn [.github/workflows/build-windows.yml](.github/workflows/build-windows.yml):
- Vào tab **Actions -> Build Windows Portable EXE -> Run workflow** để tải artifact `.zip`.
- Hoặc tạo tag phát hành (ví dụ `git tag v1.0.0 && git push origin v1.0.0`) để GitHub tự chạy unit test, build `IS7-Auto-Invest-win64.zip` và đính kèm thẳng lên **GitHub Releases**.

---

## Xử lý sự cố, Recovery & Unit Tests

- **Lệch màn hình / Reset ngày (18h):** Tool tự chạy pipeline `IS7_RecoverToIS7` (`QuickSwitch -> Home -> Terminal -> Integrated Strategies -> Stream Stack -> IS7`). Nếu thất bại quá `max_recovery_attempts` (`3`), tool lưu ảnh `debug/recovery_failed.png` và dừng an toàn (`exit 1`).
- **Game crash / thoát ra launcher:** `is_arknights_foreground()` kiểm tra `com.YoStarEN.Arknights` và dừng ngay (`exit 2`, không tự mở lại game).
- **Chạy kiểm thử unit test:**
  ```bash
  python -m unittest discover -s tests -v
  ```

---

## Cấu trúc thư mục

```text
├── start_farm.bat                       # 1-click Windows launcher (tự cài môi trường + mở menu, không cần WSL)
├── main.py                              # CLI + Interactive Menu, Check Screenshot, Crash Guard, Farm loop
├── adb_discovery.py                     # Tự động dò giả lập & ADB giống MAA (Windows native + WSL fallback)
├── is7_navigator.py                     # Nhận diện 3 bản đồ Tầng 1 & điều hướng any_node / surrounding_8
├── config.json                          # Cấu hình mặc định portable ("adb_path": "auto", "address": "auto")
├── requirements.txt                     # maafw==6.0.0, numpy
├── run.sh                               # Wrapper chạy nhanh trên WSL/Linux
├── scripts/
│   ├── build_exe.ps1                    # Đóng gói PyInstaller --onedir thành IS7-Auto-Invest-win64.zip
│   ├── setup_ocr.py                     # Copy model OCR từ MAA (tùy chọn)
│   └── sync_maa_assets.py               # Đồng bộ icon/map từ MAA (tùy chọn)
├── .github/workflows/
│   └── build-windows.yml                # CI tự test & build Windows Portable EXE trên windows-latest
├── resource/
│   ├── pipeline/                        # is7_farm.json & is7_recovery.json
│   ├── map/floor1_templates.json        # 3 cấu trúc bản đồ Tầng 1
│   ├── image/                           # Toàn bộ template YoStarEN + icon dùng chung
│   ├── model/ocr/                       # Model PP-OCRv6 ONNX (đóng gói sẵn)
│   └── extra_resources/                 # Ảnh minh họa Structural Principle & Rogue Trader locations
├── tests/                               # Unit tests (ADB discovery, Screenshot check, Crash Guard, Packaging)
└── docs/                                # Spec thiết kế & kế hoạch triển khai
```
