# Design: IS7 Recovery (Home -> IS7), Crash Guard & OCR-Safe Smoothness

**Date:** 2026-12-31
**Scope:** Small change (Phương án 3 — separate `resource/pipeline/is7_recovery.json` + Crash Guard in `main.py` + `pre_wait_freezes` polish)

## 1. Intent & Why
Hỗ trợ treo máy farm Originium Ingots dài (tới 500 Ingots / qua mốc **18:00 giờ VN = 04:00 reset ngày server YoStarEN**) mà không bị văng ra menu chính rồi kẹt đứng máy. Đặt **độ ổn định và chính xác nhận diện (kể cả OCR)** lên trên tốc độ thuần túy.

## 2. Goals, Non-Goals & Anti-Goals
- **Goals:**
  1. Tự phát hiện **game crash / thoát app** (`com.YoStarEN.Arknights` không còn chạy ở foreground) -> **dừng tool an toàn ngay lập tức**.
  2. Loại bỏ triệt để lỗi recovery bấm mù `(44, 36)` trong `main.py` (vốn vô tình trúng nút `<` khi đang ở sảnh IS7).
  3. Khi bị đá ra sảnh chính lúc 18:00 hoặc lỡ lạc sang màn phụ trong game: đóng popup ngày mới -> đưa về **Sảnh chính (Home)** -> điều hướng sạch **`Home -> Terminal -> Integrated Strategies -> The Black Flow`** về lại sảnh IS7.
  4. Tăng độ mượt an toàn bằng `pre_wait_freezes` (chờ hết animation rồi mới đọc OCR/TemplateMatch) mà **không rút ngắn ép thời gian đọc OCR**.
- **Non-Goals:**
  - Không tự mở lại app Arknights hoặc tự đăng nhập lại khi game crash.
  - Không tự làm nhiệm vụ ngày / nhận mail / quản lý Base khi ở Home.
- **Anti-Goals:**
  - Không bao giờ bấm mù vào góc trên trái `(44, 36)` nếu chưa xác nhận đúng icon đỏ trong run (`is7_exit_red_icon.png`).
  - Không cắt giảm thời gian chờ/timeout của các node OCR gây đọc trượt `Structural Principle` hoặc chữ ở Home/Terminal.

## 3. Constraints
- Chạy trên WSL Ubuntu -> `/mnt/f/LDPlayer/LDPlayer14/adb.exe` (`emulator-5554`, 1280×720, `RawWithGzip` + `AdbShell`), `maafw==6.0.0`.
- Giữ nguyên sự ổn định của `resource/pipeline/is7_farm.json` đang chạy tốt; tách toàn bộ logic ngoài IS7 sang file pipeline riêng.

## 4. Approaches Considered
1. **Gộp chung vào `is7_farm.json`:** Loại vì file farm chính đã dài (~750 dòng), trộn thêm logic ngoài IS7 làm khó bảo trì.
2. **Viết recovery hoàn toàn bằng Python trong `main.py`:** Loại vì xé đôi luồng UI giữa Python và JSON, khó theo dõi log node thống nhất.
3. **Tách riêng `resource/pipeline/is7_recovery.json` + Crash Guard trong `main.py` (Đã chọn):** MaaFramework tự nạp gộp mọi `.json` trong `resource/pipeline/`. Giữ `is7_farm.json` gọn sạch, toàn bộ bước hồi phục vẫn hiện rõ từng node trong log MaaFramework.

## 5. Design Overview

### A. Crash Guard & Safe Recovery Loop (`main.py`)
- Thêm hàm `is_arknights_foreground(controller, package="com.YoStarEN.Arknights")`:
  - Gọi `controller.post_shell("dumpsys window | grep -E 'mCurrentFocus|mFocusedApp'")` (kèm fallback `pidof com.YoStarEN.Arknights`).
  - Kiểm tra **trước mỗi vòng** và **ngay khi 1 vòng farm bị lỗi**: nếu app Arknights không còn chạy hoặc không ở foreground -> ghi log rõ ràng và **dừng tool an toàn** (không thử recovery).
- Khi vòng farm thất bại nhưng Arknights vẫn đang ở foreground:
  - **Xóa bỏ hoàn toàn** `controller.post_click(44, 36)` và `post_click(100, 100)` bấm mù.
  - Gọi task **`IS7_RecoverToIS7`** trong `resource/pipeline/is7_recovery.json`.
  - Nếu recovery thất bại 3 lần liên tiếp -> chụp màn hình vào `debug/recovery_failed.png` và dừng tool an toàn.

### B. Navigation Recovery State Machine (`resource/pipeline/is7_recovery.json`)
```text
IS7_RecoverToIS7
  ├── [Đã ở trong IS7] (thấy EXPLORE / CONTINUE / ABANDON / is7_exit_red_icon) -> IS7_RecoverDone
  ├── [Popup reset 18:00 / Điểm danh / Bảng tin]
  │     ├── OCR ("Confirm", "Close", "Receive", "Data updated") hoặc nút X đóng thông báo -> Click -> quay lại IS7_RecoverToIS7
  ├── [Đang ở Sảnh chính Home] (OCR "Terminal" vùng phải [750, 120, 480, 280])
  │     └── IS7_NavHomeToTerminal (click "Terminal")
  │           -> IS7_NavTerminalToIS (TemplateMatch `bf_integrated_strategies.png` hoặc OCR "Integrated Strategies")
  │           -> IS7_NavSelectBlackFlow (OCR "Black Flow" / "Drowning Seekers")
  │           -> IS7_RecoverDone (thấy EXPLORE / CONTINUE / ABANDON)
  └── [Màn phụ khác trong game]
        ├── TemplateMatch nút Home thanh trên (`bf_quick_home.png` từ MAA `QuickSwitch/Home.png`) -> Click -> quay lại IS7_RecoverToIS7
        └── TemplateMatch nút Back thanh trên (`bf_return_btn.png` từ MAA `Return.png`) -> Click -> quay lại IS7_RecoverToIS7
```
- Tất cả các bước chuyển màn có chữ OCR ở Home/Terminal/IS đều đặt **`pre_wait_freezes: {"time": 300}`** và **`post_delay: 900–1200ms`** để chữ hiện rõ hoàn toàn rồi mới đọc.

### C. OCR-Safe Smoothness Polish (`is7_farm.json` & `sync_maa_assets.py`)
- Đồng bộ thêm 3 icon không chữ từ MAA vào `resource/image/` qua `scripts/sync_maa_assets.py`:
  - `QuickSwitch/Home.png` -> `bf_quick_home.png`
  - `ReturnButton/Return.png` -> `bf_return_btn.png`
  - `Roguelike/base/Roguelike@IntegratedStrategies.png` -> `bf_integrated_strategies.png`
- Giữ nguyên thời gian OCR thoải mái ở `IS7_EquipStructuralPrinciple`, bổ sung `pre_wait_freezes: {"time": 300}` để khay di chuyển trượt ra dừng hẳn trước khi OCR đọc.
- Ở `IS7_EnterAfterRecruit` và `IS7_MovePreviewEnter`: giữ delay đủ an toàn cho hiệu ứng chuyển cảnh + dựa vào `pre_wait_freezes` ở màn đích (`IS7_MapZoomOut` / `IS7_InTraderShop`) thay vì kéo dài sleep mù.

## 6. Verification Plan
1. Unit test hàm `is_arknights_foreground` (mock output `dumpsys window` cho cả case đang chạy lẫn case đã crash ra launcher).
2. Kiểm tra `Resource().post_bundle("resource")` nạp sạch cả `is7_farm.json` lẫn `is7_recovery.json` (không trùng tên node, đủ ảnh).
3. Test live trên LDPlayer:
   - Điều hướng về **Sảnh chính (Home)** -> chạy `IS7_RecoverToIS7` xác minh tự đi `Home -> Terminal -> Integrated Strategies -> The Black Flow` về tới `EXPLORE`.
   - Chạy 1 vòng farm hoàn chỉnh xác nhận tốc độ mượt và nhận diện `Structural Principle` ổn định.
