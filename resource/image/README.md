# Danh sách ảnh template `.png` trong `resource/image/`

Toàn bộ ảnh template trong thư mục này đã được đồng bộ từ MAA và cắt trực tiếp từ giả lập 1280×720 (16:9), ưu tiên nhận diện điểm ảnh để không bị ảnh hưởng bởi font chữ cách điệu của IS7 (BlackFlow).

## 1. Template đồng bộ từ MAA (`scripts/sync_maa_assets.py`)
- Icon bản đồ BlackFlow: `bf_node_shop.png`, `bf_node_hide_invisible.png` (Unknown Mystery), `bf_node_hide_battle.png` (Unknown Threat), `bf_node_battle_normal.png`, `bf_node_battle_elite.png`, `bf_node_battle_savage.png`, `bf_node_empty.png`, `bf_node_light.png`, `bf_node_incident.png`, `bf_node_rest.png`, `bf_node_wish.png`, `bf_node_scrap_shop.png`, `bf_node_final.png`, `bf_node_evacuate.png`, `bf_current_marker.png`, `bf_map_zoom_out.png`, `bf_map_zoom_in.png`.
- Movement & điều hướng chung: `bf_movement_m11.png` (`Structural Principle`), `bf_encounter_option_bar.png`, `bf_close_event.png`, `bf_close_collection.png`, `bf_integrated_strategies.png`, `bf_quick_home.png`, `bf_return_btn.png`, `bf_exit_then_abandon.png`, `bf_invest_arrow.png`.
- Template máy đầu tư/rời shop YoStarEN: `en_trader_*.png`.

## 2. Template YoStarEN IS7 (BlackFlow) cắt thực tế
- Sảnh & độ khó: `is7_start_explore.png`, `is7_continue_explore.png`, `is7_choose_difficulty.png`, `is7_initial_collectible.png`
- Chọn Squad & Role: `is7_squad_special.png`, `is7_role_slow_steady.png` (`Steady Win`), `is7_confirm_card_bar.png`
- Chiêu mộ & nâng E2 Mechanist: `is7_recruit_defender.png`, `is7_op_mechanist.png`, `is7_choose_oper_confirm.png`, `is7_recruit_voucher.png`, `is7_recruit_sniper.png`, `is7_recruit_give_up.png`, `is7_dialog_red_confirm.png`, `is7_enter_after_recruit.png`
- Bản đồ & Movement: `is7_map_zoom_out.png`, `is7_movement_walk_icon.png`, `is7_movement_engine.png`, `is7_move_preview_enter.png`
- Đầu tư trong Rogue Trader: `is7_trader_invest_system.png`, `is7_trader_exit.png`, `is7_invest_entrance.png`, `is7_invest_nevermind.png`, `is7_invest_confirm.png`, `is7_invest_cancel.png`, `is7_invest_limited.png`
- Thoát, Abandon & Settlement: `is7_exit_red_icon.png`, `is7_abandon.png`, `is7_abandon_confirm.png`, `is7_scatter_screen.png`, `is7_settlement_confirm.png`, `is7_special_exp_screen.png`
- Khôi phục điều hướng về IS7: `is7_topbar_quickswitch.png`, `is7_quickswitch_home.png`, `is7_theme_stream_stack.png`

Nếu sau này game cập nhật UI cần chụp lại 1 nút bất kỳ, chạy:
```powershell
# Windows PowerShell
.\.venv-win\Scripts\python.exe main.py --capture list
```
(Hoặc dùng `IS7-Auto-Invest.exe --capture list` với bản `.exe`.)
