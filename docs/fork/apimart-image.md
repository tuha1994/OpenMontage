# APIMart GPT Image 2: nghiệm thu thật

Tài liệu API: https://docs.apimart.ai/en/api-reference/images/gpt-image-2/generation
và https://docs.apimart.ai/en/api-reference/tasks/status.

Ngày 04/12/2026, sau khi người dùng duyệt một lần gọi thật, adapter
`apimart_image` đã gửi một tác vụ `gpt-image-2`, `n=1`, `size=16:9`,
`resolution=1k`, `official_fallback=false`. API trả `task_id`; adapter lưu
checkpoint, hỏi trạng thái và tải ảnh. File PNG mở được, kích thước 1672×941.
`data.cost` báo 0,0085 USD cho lần thử này; đây không phải giá cố định.

API tài liệu có trạng thái `pending` và `cancelled` ngoài `processing`,
`completed`, `failed`; adapter đã được cập nhật và kiểm thử offline cho các
trạng thái đó. Không ghi API key, URL ảnh tạm thời hoặc task ID vào tài liệu.
