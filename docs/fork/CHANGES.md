# Thay đổi của bản fork OpenMontage

Ngày 04/12/2026, hai nhánh tính năng được gộp bằng merge commit vào `custom`:

| Nguồn | Merge commit | Tính năng |
| --- | --- | --- |
| `feature/apimart-image` | `73dce80` | Tạo ảnh qua APIMart GPT Image 2 |
| `feature/dreamina-cli` | `55e1470` | Tạo video qua Dreamina Canvas CLI |

`main` và `upstream` không được sửa hoặc push. Hai nhánh feature vẫn tách riêng.

## File đã thêm

| Nhánh | File | Vai trò |
| --- | --- | --- |
| APIMart | `tools/graphics/apimart_image.py` | Provider ảnh, lưu task ID, hỏi trạng thái và tải file |
| APIMart | `tests/tools/test_apimart_image.py` | Kiểm thử offline gửi, hỏi, tải, lỗi và tiếp tục tác vụ |
| APIMart | `docs/fork/apimart-image.md` | Hợp đồng API và nghiệm thu thật |
| Dreamina | `tools/video/dreamina_cli_video.py` | Adapter CLI, báo giá credit, duyệt hạn mức và tiếp tục theo submit ID |
| Dreamina | `tests/tools/test_dreamina_cli_video.py` | Kiểm thử CLI giả, timeout, đường dẫn Unicode và chặn tham chiếu chưa hỗ trợ |
| Dreamina | `docs/fork/dreamina-cli.md` | Cú pháp CLI 1.5.2, giới hạn model và nghiệm thu thật |
| Dreamina | `.agents/skills/dreamina-canvas-cli/SKILL.md` | Trỏ tới Skill chính thức đi cùng CLI đã cài |
| Gộp | `docs/fork/CHANGES.md` | Tóm tắt thay đổi và cách cấu hình |

## File gốc đã sửa

Chỉ `.env.example` được bổ sung dòng `APIMART_API_KEY=`. Không sửa
`openai_image.py`, `jimeng_video.py`, `AGENTS.md`, `CODEX.md` hoặc selector.
Registry và selector tự nhận hai provider theo `capability` và `provider`.

## Cấu hình và sử dụng

- Đặt `APIMART_API_KEY` trong `.env` ở gốc checkout `custom`. File `.env` được
  Git bỏ qua; không đưa key vào mã, log, test hoặc commit. Khi không có key,
  provider APIMart báo `UNAVAILABLE`.
- Cài CLI quốc tế `dreamina-canvas` theo hướng dẫn chính thức và đăng nhập.
  Adapter Dreamina báo `UNAVAILABLE` khi thiếu CLI hoặc chưa đăng nhập.
- `image_selector` nhìn thấy provider `apimart` cho `image_generation`;
  `video_selector` nhìn thấy provider `dreamina` cho `video_generation`.
  Có thể yêu cầu chính xác tool `apimart_image` hoặc `dreamina_cli_video`
  qua `preferred_tool` khi không muốn selector chọn provider khác.
- APIMart nhận `prompt`, `size`/`aspect_ratio`, `resolution` và `output_path`;
  mặc định `official_fallback=false`. Giá chưa biết trước phải được xác nhận
  theo tài khoản; không coi đó là tác vụ miễn phí.
- Dreamina nhận `project_id`, `prompt`, `model`, `aspect_ratio`/`ratio`,
  `resolution`, `duration` và `output_path`. Lần gọi đầu lưu bản nháp và trả
  báo giá cùng số dư. Chỉ gọi tiếp với `approved_credits` sau khi người dùng
  duyệt hạn mức cụ thể. Timeout giữ nguyên `submit_id` để hỏi lại tác vụ cũ.
  Adapter hỗ trợ text-to-video, một ảnh địa phương làm khung đầu, và `m2v`
  với nhiều ảnh/video/audio địa phương. Với Seedance 2.0 Fast, giới hạn là
  9 ảnh, 3 video, 3 audio, tối đa 12 nguồn cộng lại; phải có ảnh hoặc video.
  `reference_audio_path` là audio tham chiếu, chưa bảo đảm lip-sync chính xác.
  Xem `docs/fork/dreamina-cli.md` để biết tên trường và cách tiếp tục job.

## Kiểm tra

Hai nhánh feature đã qua contract suite độc lập và nghiệm thu thật riêng:
APIMart tạo PNG mở được; Dreamina Seedance 2.0 Fast tạo MP4 5 giây giải mã
được. Media nằm trong `projects/` (Git bỏ qua). Xem hai tài liệu provider
ở trên để biết thông số và chi phí ghi nhận cho từng lần thử; đó không phải
bảng giá cố định.

Kiểm tra tích hợp một ảnh APIMart làm đầu vào cho một clip Dreamina vẫn chưa
chạy vì cần báo giá và phê duyệt credit riêng trước lần tạo mới.
