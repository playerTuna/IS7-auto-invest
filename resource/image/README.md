# Danh sách ảnh template `.png` trong `resource/image/` (Đã hoàn tất & xác minh live 100%)

Toàn bộ ảnh template trong thư mục này đã được đồng bộ từ MAA và cắt trực tiếp từ LDPlayer 14 (1280×720), **không phụ thuộc OCR** trên các màn dùng font chủ đề IS7 (BlackFlow).

## 1. Template đồng bộ tự động từ MAA (`scripts/sync_maa_assets.py` — 26 file)
- Icon bản đồ BlackFlow: `bf_node_shop.png`, `bf_node_hide_invisible.png` (Unknown Mystery), `bf_node_hide_battle.png` (Unknown Threat), `bf_node_battle_normal.png`, `bf_node_battle_elite.png`, `bf_node_battle_savage.png`, `bf_node_empty.png`, `bf_node_light.png`, `bf_node_incident.png`, `bf_node_rest.png`, `bf_node_wish.png`, `bf_node_scrap_shop.png`, `bf_node_final.png`, `bf_node_evacuate.png`, `bf_current_marker.png`, `bf_map_zoom_out.png`, `bf_map_zoom_in.png`.
- Template máy đầu tư/rời shop YoStarEN & icon chung: `en_trader_*.png`, `bf_exit_then_abandon.png`, `bf_invest_arrow.png`.

## 2. Template YoStarEN IS7 (BlackFlow) đã cắt & xác minh live (25 file)
- Sảnh & độ khó: `is7_start_explore.png`, `is7_choose_difficulty.png`, `is7_initial_collectible.png`
- Chọn Squad & Role: `is7_squad_special.png`, `is7_role_slow_steady.png` (`Steady Win`), `is7_confirm_card_bar.png`
- Chiêu mộ & nâng E2 Mechanist: `is7_recruit_defender.png`, `is7_op_mechanist.png`, `is7_choose_oper_confirm.png`, `is7_recruit_voucher.png`, `is7_recruit_give_up.png`, `is7_dialog_red_confirm.png`, `is7_enter_after_recruit.png`
- Bản đồ & Standard Engine: `is7_movement_walk_icon.png`, `is7_movement_engine.png`, `is7_move_preview_enter.png`
- Đầu tư trong Rogue Trader: `is7_trader_invest_system.png`, `is7_trader_exit.png`, `is7_invest_entrance.png`, `is7_invest_nevermind.png`, `is7_invest_confirm.png`, `is7_invest_cancel.png`, `is7_invest_limited.png`
- Thoát, Abandon & Settlement: `is7_exit_red_icon.png`, `is7_abandon.png`, `is7_abandon_confirm.png`, `is7_scatter_screen.png`, `is7_settlement_confirm.png`, `is7_special_exp_screen.png`

Nếu sau này game cập nhật UI cần chụp lại 1 nút bất kỳ, chạy:
```bash
.venv/bin/python main.py --capture list
```
