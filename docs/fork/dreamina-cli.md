# Dreamina CLI quốc tế: khảo sát giao diện thực tế

Nguồn cài đặt chính thức: https://dreamina.capcut.com/ai-tool/install

Đã cài bản Windows `dreamina-canvas` 1.5.2 (public, global; build 2026-12-03).
CLI này khác giao diện `dreamina` ghi trong `CODEX_ROADMAP.md`. Các lệnh
`dreamina text2video`, `image2video`, `query_result`, `list_task`,
`user_credit` không có trong `dreamina-canvas --help`.

## Lệnh đã xác nhận bằng `--help` và `schema`

- Phiên bản: `dreamina-canvas --format json version`
- Trạng thái đăng nhập: `dreamina-canvas auth status --format json`
- Tạo video: `dreamina-canvas node create video`
  - `--project-id`, `--node-id`, `--update-id`, `--mode t2v|first_last_frame|m2v`, `--model`, `--prompt`,
    `--ratio`, `--resolution`, `--duration`, `--count`, `--ref`, `--run`,
    `--submit-id`, `--credit-ceiling`, `--credit-token`, `--wait`,
    `--timeout`, `--interval`, `--dry-run`, `--format`.
- Báo giá và xác nhận: `dreamina-canvas node quote --node-id <id>`, sau đó
  `dreamina-canvas node confirm --node-id <id> --credit-ceiling <credits>`.
- Gửi node đã lưu: `dreamina-canvas node run --project-id <uuid> --node-id <id>
  --submit-id <uuid> --credit-token <token>`.
- Tiếp tục theo dõi: `dreamina-canvas operation status <submit-id>` hoặc
  `operation wait <submit-id> --timeout <duration>`.
- Ảnh đầu vào địa phương: `dreamina-canvas resource upload --file <path>
  --project-id <id>`; lệnh này hỗ trợ `--resource-id` làm khóa tiếp tục.
- Tải video: `dreamina-canvas resource download <resource-id> --project-id <uuid>
  --output <path>`.

`node create video --dry-run` chỉ kiểm tra cục bộ, không báo giá. `node quote`
báo giá cho node đã lưu. Theo hợp đồng của CLI, chạy `node confirm` chỉ sau
khi người dùng duyệt hạn mức credit. `submit-id` phải được giữ để hỏi lại
tác vụ cũ; timeout không cho phép gửi tác vụ mới.

## Mẫu output đã quan sát

`version --format json` trả về `schemaVersion`, `ok`, và `data` gồm
`version`, `commit`, `buildTime`, `edition`, `distribution`.

`auth status --format json` trả về `data.loggedIn`. Sau khi người dùng hoàn
tất đăng nhập, giá trị đã kiểm tra là `true`; không cần đăng xuất hay đăng nhập
lại. `auth account` trả về `data.availableCredits` dưới dạng **chuỗi chữ số**
trên tài khoản này. Không ghi số dư hoặc thông tin tài khoản vào tài liệu.

`schema` của CLI 1.5.2 mô tả các trường output sau; đây là hợp đồng của CLI,
**chưa phải output quan sát từ một lần tạo video thật**:

| Lệnh | `data` quan trọng |
| --- | --- |
| `node create video` (lưu bản nháp, không `--run`) | `node.nodeId`, `mutation`, `quote` |
| `node quote` | `totalMaxCredits`, `confirmable`, `confirmationRequired`, `items` |
| `node confirm` | `creditConfirmationToken`, `creditCeiling` |
| `node run` | `items[].nodeId`, `items[].submitId`, `items[].state` |
| `operation status/wait` | `state`, `resources[].resourceId`, `resources[].state`, `submissionOutcome` |
| `resource upload` | `resourceId`, `mediaType` |
| `resource get` | `resourceId`, `status` |
| `resource download` | `resourceId`, `path`, `size`, `sha256` |

`model ls --type video` đã xác nhận các ID `seedance_2.0`,
`seedance_2.0_fast`, `seedance_2.0_mini`, `seedance_2.5`,
`seedance_2.5_draft`, `seedance_2.5_flash`. Chế độ text-to-video là `t2v`.
`node create video --dry-run` đã xác nhận cú pháp `t2v`, `first_last_frame`
và `m2v` với ba cờ `--ref` lặp lại mà không gửi tác vụ hay tiêu credits.
Model và tham số cụ thể vẫn phải qua kiểm tra
`--dry-run` và báo giá của tài khoản trước khi gửi thật.

## Tham chiếu ảnh, audio và video

CLI 1.5.2 có `--mode m2v` (multimodal-to-video) và cho lặp `--ref` theo thứ tự,
ví dụ `--ref res:<imageId> --ref res:<videoId> --ref res:<audioId>`.
`resource upload --type image|video|audio` hỗ trợ file địa phương. Khi dùng
resource của canvas khác, cần khai báo cặp `--resource-source
<resourceId>@<sourceProjectId>` cho từng resource đó. Một ảnh ở chế độ
`first_last_frame` là ảnh đầu khung và khóa tỷ lệ đầu ra theo ảnh; hai ảnh
cùng tỷ lệ lần lượt là khung đầu/cuối. Một ảnh dùng làm tham chiếu với tỷ lệ
đầu ra do caller chọn, hoặc tổ hợp nhiều loại nguồn, dùng `m2v`.

Giới hạn từ `model ls --type video` trong lần kiểm tra này:

| Model, mode `m2v` | Tổng nguồn | Ảnh | Video | Audio | Điều kiện tối thiểu |
| --- | ---: | ---: | ---: | ---: | --- |
| `seedance_2.0_fast` | 1–12 | 0–9 | 0–3 | 0–3 | Ít nhất 1 ảnh hoặc video; audio đơn lẻ không đủ |
| `seedance_2.0` | 1–12 | 0–9 | 0–3 | 0–3 | Ít nhất 1 ảnh hoặc video |
| `seedance_2.5` | 1–50 | 0–30 | 0–10 | 0–10 | Ít nhất 1 ảnh, video hoặc audio |

Adapter `dreamina_cli_video` hỗ trợ `t2v`, một `reference_image_path` qua
`first_last_frame`, và `multimodal_to_video` qua `m2v`. Đầu vào `m2v` nhận
`reference_image_path` / `reference_image_paths`, `reference_video_path` /
`reference_video_paths`, `reference_audio_path` / `reference_audio_paths`.
Các đường dẫn phải là file địa phương; adapter upload và truyền `--ref` theo
thứ tự **ảnh, video, audio**, giữ thứ tự trong từng danh sách. Chỉ một ảnh ở
`reference_image_path` tiếp tục dùng `first_last_frame`; thêm audio/video,
danh sách nhiều ảnh, hoặc `operation: multimodal_to_video` sẽ dùng `m2v`.
Có thể dùng `operation: image_to_video` cùng ảnh và audio; adapter tự chọn
`m2v`. Không hỗ trợ URL hay resource ID có sẵn qua các trường này.

Adapter kiểm tra giới hạn theo model trước khi upload. Với Seedance 2.0 Fast,
tối đa 9 ảnh, 3 video, 3 audio **nhưng tổng cộng không quá 12 nguồn** và
phải có ít nhất một ảnh hoặc video. Audio tham chiếu không bảo đảm lip-sync
chính xác; chưa có thao tác lip-sync riêng trong adapter. Job được lưu cùng
ID upload để có thể tiếp tục sau gián đoạn mà không upload lại mù quáng.
Chưa chạy tác vụ `m2v` tốn credits; quyền truy cập và giá của tác vụ cụ thể
vẫn do server xác nhận.

## Nghiệm thu thật (04/12/2026)

Sau khi người dùng duyệt hạn mức 90 credits, adapter đã tạo một clip thử
`seedance_2.0_fast`, `t2v`, 5 giây, 720p, 16:9. `node quote` trả 90 credits;
`node run` trả đúng `submitId` đã lưu; `operation status` chuyển từ `running`
sang `succeeded`; `resource download` tạo MP4. `ffprobe` xác nhận H.264
1280×720, AAC, thời lượng 5,088 giây; FFmpeg giải mã toàn bộ không lỗi.
Số dư trước và sau lần thử giảm đúng 90 credits. Đây là kết quả của một lần
nghiệm thu, không phải bảng giá cố định. Không ghi thông tin tài khoản,
credit token hay ID tác vụ vào tài liệu.
