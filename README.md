# Arknights IS7 (The Black Flow) — Originium Ingot Auto-Farmer

Tool tự động farm **Originium Ingots** (Prospective Investment System) trong chế độ **Integrated Strategies 7 — *The Black Flow of the Drowning Seekers*** (server **YoStarEN**) bằng **Python + MaaFramework v6 (`maafw==6.0.0`)** điều khiển giả lập **LDPlayer** qua ADB.

---

## Tính năng chính

- **Nhận diện ưu tiên điểm ảnh (Pure-Pixel / TemplateMatch-first):** Không bị gãy bởi font chữ cách điệu của IS7 vốn làm OCR truyền thống đọc sai; chỉ dùng OCR ở các vị trí dùng font sans-serif chuẩn (Movement Drawer, Home `Terminal`, `Stream Stack`, popup xác nhận).
- **Chiến thuật 0-combat với Special Squad + E2 Mechanist:**
  - Chọn độ khó **Security Clearance `MIN` (0)**, **Special Squad** (khởi đầu có sẵn E1 Mechanist + 5 Reserve Ops), **Steady Win** (nhận Defender Rec. Voucher).
  - Tự động **promote Mechanist lên E2** bằng Defender Voucher và bấm `Abandon` bỏ qua các voucher còn lại.
- **Tự động nhận diện & tận dụng `Structural Principle` (fallback sang `Standard Engine`):**
  - Hỗ trợ cả tài khoản **đã mở khóa** mốc nâng cấp Mechanist (`Structural Principle`) lẫn tài khoản **chưa mở khóa** (`Standard Engine`).
- **Nhận diện đủ 3 cấu trúc bản đồ Tầng 1 (Floor 1) & vị trí Rogue Trader cố định:** Không đánh bất kỳ màn combat nào (có lớp khóa an toàn `allow_combat: false` chặn click nhầm vào node chiến đấu).
- **Tự động khôi phục & Crash Guard:**
  - Nếu bị miss-click văng ra màn hình khác trong game hoặc bị đá về sảnh chính lúc reset ngày (18h), tool tự điều hướng an toàn: `Any Screen -> QuickSwitch -> Home -> Terminal -> Integrated Strategies -> Stream Stack -> IS7`.
  - Nếu game bị **crash / thoát ra Android launcher**, tool phát hiện qua ADB (`dumpsys window` + fallback `pidof`) và **dừng an toàn** (không tự mở lại game / không tự đăng nhập lại).
- **Chống tràn RAM khi chạy vô hạn:** Tự gọi `tasker.clear_cache()` sau mỗi vòng và tắt lưu ảnh debug mặc định.
- **Chạy được khi thu nhỏ LDPlayer:** Dùng ADB `RawWithGzip` + `AdbShell` nên có thể bấm nút thu nhỏ (`-`) giả lập xuống taskbar/tray trong lúc farm (miễn không đóng giả lập).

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
     - Tool tự động dùng thuật toán tìm đường 0-combat trên lưới 3×5 để đi vòng qua các node không chiến đấu tới Rogue Trader; nếu bị tường combat chắn kín thì tự rút lui (`Abandon`) để bắt đầu vòng mới.

### 2. Cách pipeline tự động phát hiện & chuyển chế độ
Sau khi vào bản đồ Tầng 1 và thu nhỏ bản đồ (`IS7_MapZoomOut`), tool mở ngăn kéo Movement (`IS7_EquipEngineOpen`) và kiểm tra theo thứ tự ưu tiên:
1. **`IS7_EquipStructuralPrinciple`** (ưu tiên cao nhất): Nhận diện bằng `TemplateMatch` (`bf_movement_m11.png`) kết hợp `OCR` (`"Structural Principle"` / `"any node"`).
   - Nếu có -> trang bị và gọi custom action `IS7_SetModeAnyNode` chuyển navigator sang chế độ `mode = "any_node"`.
   - Navigator lập tức **nhảy thẳng 1 click** tới tọa độ Rogue Trader cố định của bản đồ Tầng 1 hiện tại.
2. **`IS7_EquipEngineSelect`** (fallback khi tài khoản chưa có `Structural Principle`): Nhận diện `is7_movement_engine.png`, trang bị và giữ chế độ `mode = "surrounding_8"` để tìm đường 0-combat.

### 3. Bản đồ Tầng 1 & Vị trí Rogue Trader cố định

![Floor 1 Rogue Trader Locations](resource/extra_resources/Rogue-Trade-Locations.png)

Trên bản đồ Tầng 1 của IS7 (lưới 3 hàng × 5 cột, bước lưới `101px`), tuy loại node thay đổi ngẫu nhiên nhưng **vị trí Rogue Trader là cố định** theo 3 mẫu bản đồ (tham khảo từ [IS Central — IS7 Black Flow](https://is-central.github.io/is7-black-flow/is7-general-information/#rogue-trader) và `resource/map/floor1_templates.json`):

| Mẫu bản đồ Tầng 1 | Vị trí xuất phát `(row, col)` | Tọa độ X khởi đầu (1280×720) | Vị trí Rogue Trader cố định | Hành vi với `Structural Principle` |
| :--- | :---: | :---: | :---: | :--- |
| `floor-1-vertical-fork` | `(1, 2)` | `x ≈ 640` | `(0, 1)` (và `(1, 4)`) | Nhảy 1 bước thẳng tới `(0, 1)` |
| `floor-1-single-exit` | `(1, 1)` | `x ≈ 539` | `(1, 3)` | Nhảy 1 bước thẳng tới `(1, 3)` |
| `floor-1-horizontal-fork` | `(1, 0)` | `x ≈ 438` | `(1, 3)` | Nhảy 1 bước thẳng vượt tường combat tới `(1, 3)` |

---

## Yêu cầu môi trường

- **Hệ điều hành:** Windows (chạy giả lập LDPlayer) + **WSL Ubuntu** (chạy Python tool), hoặc Linux có ADB kết nối tới LDPlayer.
- **Python:** 3.10+ (đã kiểm thử trên Python 3.14).
- **Giả lập:** **LDPlayer 9 / LDPlayer 14** cấu hình:
  - Độ phân giải **16:9 — `1280×720`** (DPI 240).
  - Bật **ADB debugging** trong *LDPlayer Settings -> Other Settings -> ADB debugging* (`Open local connection`).
- **Game:** Arknights server **YoStarEN** (`com.YoStarEN.Arknights`), đã mở chế độ IS7 (*The Black Flow of the Drowning Seekers*) và chọn sẵn độ khó **Security Clearance `MIN` (0)**.

---

## Cài đặt

### 1. Clone repo & tạo virtual environment (trong WSL Ubuntu)
```bash
git clone https://github.com/playerTuna/IS7-auto-invest.git
cd IS7-auto-invest

python3 -m venv .venv
.venv/bin/pip install --upgrade pip
.venv/bin/pip install -r requirements.txt
```

> Bộ model PaddleOCR (`resource/model/ocr/`) và toàn bộ ảnh template YoStarEN (`resource/image/`) đã được đóng gói sẵn trong repo. Nếu muốn copy lại bộ model OCR từ bản cài đặt MAA cục bộ, có thể chạy:
> ```bash
> .venv/bin/python scripts/setup_ocr.py --maa-dir "/mnt/c/path/to/MAA"
> ```

### 2. Cấu hình `config.json`
Mở [config.json](config.json) và chỉnh đường dẫn `adb.exe` của LDPlayer trên máy bạn:

```json
{
  "adb": {
    "adb_path": "/mnt/f/LDPlayer/LDPlayer14/adb.exe",
    "address": "emulator-5554",
    "screencap_methods": "RawWithGzip",
    "input_methods": "AdbShell"
  },
  "is7": {
    "package": "com.YoStarEN.Arknights",
    "allow_combat": false,
    "max_map_jumps": 3,
    "max_recovery_attempts": 3,
    "max_runs": 0
  }
}
```

- **Lưu ý WSL -> Windows `adb.exe`:** Giữ nguyên `"screencap_methods": "RawWithGzip"` và `"input_methods": "AdbShell"` để tránh lỗi truyền đường dẫn Linux sang `adb.exe` trên Windows.
- `"max_runs": 0` nghĩa là **chạy vô hạn** cho đến khi bạn bấm `Ctrl+C` (hoặc đặt số dương nếu muốn giới hạn số vòng).

### 3. Kiểm tra kết nối ADB
Mở LDPlayer và vào game Arknights (nên đứng sẵn ở sảnh IS7 `EXPLORE`, hoặc ở sảnh chính Home cũng được), sau đó chạy:

```bash
.venv/bin/python main.py --check-adb
```

Nếu thành công, terminal báo `ADB check PASSED!` và lưu ảnh chụp thử tại `debug/screen.png`.

---

## Hướng dẫn sử dụng

### Cách 1: Chạy 1-click trên Windows (khuyên dùng)
1. Mở [start_farm.bat](start_farm.bat) bằng Notepad và chỉnh lại đường dẫn `--cd "..."` nếu bạn clone repo ở thư mục khác.
2. Bấm đúp **`start_farm.bat`** để chạy vòng lặp vô hạn.
3. Nhấn **`Ctrl+C`** trong cửa sổ terminal bất cứ lúc nào để dừng an toàn.

### Cách 2: Chạy trực tiếp trong WSL Ubuntu
```bash
# Chạy vô hạn (dùng wrapper script)
./run.sh

# Hoặc gọi trực tiếp main.py
.venv/bin/python main.py --run

# Chạy thử đúng 1 vòng rồi dừng
.venv/bin/python main.py --run --max-runs 1

# Bật log chi tiết & lưu ảnh nhận diện vào debug/
.venv/bin/python main.py --run --max-runs 1 --debug

# Ghi đè đường dẫn ADB / địa chỉ thiết bị từ CLI
.venv/bin/python main.py --run --adb-path "/mnt/c/LDPlayer/LDPlayer9/adb.exe" --address "emulator-5554"
```

### Cách 3: Chụp lại template nếu độ phân giải/UI thay đổi
```bash
# Xem danh sách các slot template hỗ trợ
.venv/bin/python main.py --capture list

# Chụp 1 slot cụ thể từ màn hình LDPlayer hiện tại
.venv/bin/python main.py --capture start_explore
```

---

## Xử lý sự cố, Recovery & Crash Guard

- **Lệch màn hình / Reset ngày (18h):** Khi 1 vòng farm không hoàn tất, tool tự chạy pipeline `IS7_RecoverToIS7` ([resource/pipeline/is7_recovery.json](resource/pipeline/is7_recovery.json)):
  - Đóng popup xác nhận -> mở QuickSwitch trên thanh trên -> bấm **Home** -> **Terminal** -> **Integrated Strategies** -> **Stream Stack** -> quay lại sảnh IS7.
  - Nếu thử khôi phục thất bại vượt quá `max_recovery_attempts` (mặc định `3`), tool chụp lại `debug/recovery_failed.png` và dừng an toàn với mã thoát `1`.
- **Game crash / thoát ra Android launcher:** Trước mỗi vòng và khi vòng bị gián đoạn, `is_arknights_foreground()` kiểm tra package `com.YoStarEN.Arknights`. Nếu game đã tắt hoặc văng ra launcher, tool dừng ngay với mã thoát `2` (không tự khởi động lại / không tự đăng nhập lại).
- **Chạy kiểm thử unit test:**
  ```bash
  .venv/bin/python -m unittest discover -s tests -v
  ```

---

## Cấu trúc thư mục

```text
├── main.py                              # CLI entry point, ADB controller, Crash Guard, loop & recovery
├── is7_navigator.py                     # Floor 1 3x5 map recognizer + any_node / surrounding_8 navigator
├── config.json                          # Cấu hình ADB & tùy chọn IS7
├── start_farm.bat                       # Script chạy 1-click trên Windows (gọi WSL)
├── run.sh                               # Script chạy nhanh trên WSL/Linux
├── requirements.txt                     # Python dependencies (maafw==6.0.0, numpy)
├── resource/
│   ├── pipeline/
│   │   ├── is7_farm.json                # State machine farm IS7 chính
│   │   └── is7_recovery.json            # State machine khôi phục an toàn về IS7
│   ├── map/floor1_templates.json        # 3 cấu trúc bản đồ Tầng 1
│   ├── image/                           # Ảnh template YoStarEN + icon dùng chung
│   ├── model/ocr/                       # Model PP-OCRv6 ONNX (det.onnx, rec.onnx, keys.txt)
│   └── extra_resources/                 # Ảnh minh họa Structural Principle & Rogue Trader locations
├── scripts/
│   ├── setup_ocr.py                     # Copy model OCR từ MAA
│   └── sync_maa_assets.py               # Đồng bộ icon/map từ MAA
├── tests/                               # Unit tests (Crash Guard, Recovery, Pipeline bundle)
└── docs/                                # Spec thiết kế & kế hoạch triển khai
```
