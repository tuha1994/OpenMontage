# Bàn giao Đợt 0 — pipeline ai-film

Cập nhật ngày 11/12/2026. Trạng thái: chuẩn bị bootstrap. Kế hoạch và sáu hợp đồng tích hợp đã được duyệt trong `D:\Projects\Mentor\SPEC.md`; bản triển khai sẽ nằm ở `docs/fork/SPEC.md`.

## Điểm xuất phát

- Fork tuha1994/OpenMontage dùng develop làm nhánh mặc định. Nhánh bootstrap dựa trên commit upstream d56b9ab8d55af571f53b13f74257dd8e2929bc74. Remote upstream chỉ đọc.
- Baseline Windows dùng Python 3.12.16, Node 22.23.4 và chế độ offline. Xem `docs/fork/baseline.md` để biết kết quả thô và các ngoại lệ được duyệt.
- Mentor được người dùng ủy quyền tích hợp riêng cho Đợt 0 sau khi gate đạt. Agent qa và core ở Chế độ A. Người dùng cấu hình SYNC_TOKEN trên fork để nghiệm thu workflow đồng bộ.
## Sau khi bootstrap đã merge

1. Dựng hai worktree qa và core từ develop đã cập nhật. Chạy check-setup.ps1 và xác nhận mỗi phiên Codex nhận đúng nhánh, phạm vi và Chế độ A.
2. **QA** lập kế hoạch cho bảng phạm vi, gate và test chứng minh thay đổi hợp lệ đi qua, file ngoài phạm vi bị chặn và CI phát hiện secret giả trong commit dù index sạch.
3. **Core** lập kế hoạch cho checkpoint, tiến độ từng cảnh, liên kết take/task với CostTracker và bài E2E hai cảnh dùng provider giả. Nêu rõ mọi patch upstream cần người dùng duyệt trước khi sửa.

Điều kiện mở Đợt 1: đạt các tiêu chí ở SPEC mục 8, gồm render có hình và tiếng, Backlot hiện đúng hai cảnh và take đã duyệt, sửa thoại A giữ take B, resume sau submit chỉ ghi nhận một task và một khoản chi. Người dùng chốt cấu hình provider Q-09 đến Q-11 trước khi mở các nhánh adapter.

## Kết quả khảo sát trước khi mở nhánh tính năng

- QA phát hiện tests/contracts/test_kling_official_core.py::test_optional_live_doc_snapshot_check gọi pytest.skip trong chế độ offline, thiếu marker live_api. Chỉ chấp nhận skip này nếu khớp đúng ngoại lệ đã duyệt cho commit nền trong baseline.md. Giữ chế độ offline và báo riêng lỗi collection, failure và skip.
- QA dùng kho Git giả để thử file rename qua biên phạm vi, index khác working tree và PR head khác SHA merge thử. Ca secret giả cần phát hiện cả khi index sạch. Quét thêm lịch sử commit để phát hiện key đã thêm rồi xóa là đề xuất chờ duyệt.
- Core cần thử hai tool cùng provider: selector phải dừng trước execute nếu tool/backend/model lệch lựa chọn đã duyệt. Với Backlot, chỉ chiếu visual của take đã chọn vào asset_manifest và ghi quyết định duyệt vào Decisions rail. Nếu cần nhãn duyệt ngay trên từng thẻ cảnh, trình patch Backlot trước khi sửa.
- Dùng bộ lọc upstream tools/provider_routing.py để khóa preferred_tool, hosting_provider và model. Adapter vẫn phải kiểm mapping backend/model trước submit, đặc biệt khi tool nhận tên model tự do. Lưu entry_id từ CostTracker cùng take để resume dùng lại đúng khoản chi.
