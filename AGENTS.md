# OpenMontage

**MANDATORY: Read `AGENT_GUIDE.md` before responding to ANY user message.**

Do not act on the user's request until you have read AGENT_GUIDE.md.
It contains routing rules that determine your first action based on what the user asked.
Skipping it WILL cause you to take the wrong action.

There are no instructions in this file. All instructions are in AGENT_GUIDE.md.

<!-- FORK:BEGIN - Phần bổ sung của fork. KHÔNG sửa nội dung upstream phía trên dòng này.
     Bản vá được khai báo tại docs/fork/patches/core.md. Đặc tả đầy đủ: docs/fork/SPEC.md -->

## Fork addendum: Kỷ luật phát triển (bắt buộc cho mọi agent viết code)

Phần phía trên thuộc upstream. Khi người dùng yêu cầu **làm video**, đọc `AGENT_GUIDE.md` như upstream quy định.
Phần dưới đây áp dụng khi nhiệm vụ là **phát triển mã nguồn** trên nhánh `feat/*` của fork.
Trong nhiệm vụ phát triển, nếu hai phần mâu thuẫn thì phần dưới đây thắng.

### 1. Bắt đầu mỗi phiên

1. Đọc theo thứ tự: file này, `AGENTS.override.md` của worktree (nếu có), `docs/fork/HANDOFF.md`
   (trạng thái hiện tại), `docs/fork/SPEC.md`, rồi `CODEX.md`, `AGENT_GUIDE.md`, `PROJECT_CONTEXT.md` khi cần.
   Luật này áp dụng như nhau cho Codex CLI và Claude Code. Claude Code nạp file này qua `CLAUDE.local.md`
   của worktree.
2. Chạy `git branch --show-current`. Không phải `feat/*` -> DỪNG, báo người dùng.
   Chạy `git rev-parse --show-toplevel`: kết quả phải là `D:/Projects/OpenMontage-wt/<tên>`.
   Nếu là `D:/Projects/OpenMontage` (clone chính) hoặc `D:/Projects/OpenMontage-wt/develop` -> DỪNG, báo người dùng.
3. Chạy `git status`. Có thay đổi lạ không do mình tạo -> DỪNG, báo người dùng.
4. Đọc phạm vi của nhánh trong `config/fork/branches.yaml` (nếu file chưa có: SPEC mục 3).
5. Với nhiệm vụ mới: lập kế hoạch ngắn, chờ người dùng duyệt rồi mới sửa code.

### 2. An toàn repo và tài khoản

1. Repo gốc `upstream` (OpenMontageInc/OpenMontage) chỉ để đọc. Không push, không tạo PR, không sửa remote.
2. Không thao tác lên `main`, `develop`, `integration/*`, `sync/*`: không commit, merge, checkout.
3. Cấm: `git rebase`, `git reset --hard`, `git push --force`, `git checkout/switch` sang nhánh khác,
   `git merge`, `git pull`, `git worktree`, sửa `git config`, xóa hoặc đổi tên file của nhánh khác.
   Các việc merge `develop` vào nhánh, push (Chế độ A), mở và merge PR, giải conflict upstream do NGƯỜI DÙNG làm.
4. **Push:** Đợt 0 dùng Codex ở Chế độ A. Claude chỉ dùng Chế độ A sau khi được nghiệm thu riêng. Sau Đợt 0, chỉ Codex trong môi trường cho phép push và chỉ khi `AGENTS.override.md` của worktree ghi
   `PUSH_ALLOWED: true` (Chế độ B) mới được chạy đúng lệnh `git push origin feat/<tên>`, và chỉ sau khi gate push pass.
5. Không đăng nhập, đổi hoặc đọc credential GitHub, Codex, Dreamina. Không chạy `gh auth`.
6. Không bật mạng cho sandbox, không yêu cầu nới quyền sandbox để vượt các luật trong file này.

### 3. Cô lập worktree và phạm vi

1. Mỗi worktree = một nhánh `feat/<tên>` = một agent, tại `D:\Projects\OpenMontage-wt\<tên>`.
   Chỉ đọc/ghi trong thư mục worktree hiện tại; không đọc/ghi worktree khác, clone chính
   `D:\Projects\OpenMontage` hay thư mục `D:\Projects\OpenMontage-local`.
2. Chỉ tạo/sửa file trong phạm vi của nhánh, cộng `docs/fork/<tên>/**` và `docs/fork/patches/<tên>.md`.
   Cần chạm ra ngoài -> dừng, đề xuất, chờ duyệt.
3. File có sẵn của upstream chỉ sửa khi được duyệt. Mỗi chỗ sửa có comment `FORK-PATCH(<tên>): <lý do>`
   và được ghi vào `docs/fork/patches/<tên>.md`.
4. Chỉ `feat/core` sửa `pipeline_defs/ai-film.yaml`. Nhánh khác cần thêm stage thì ghi yêu cầu vào
   `docs/fork/<tên>/requests.md` và báo người dùng.
5. Không sửa `CODEX.md`, `AGENT_GUIDE.md`, `CLAUDE.md`, `.env.example` của upstream.
   Không sửa `docs/fork/SPEC.md`, `docs/fork/baseline.md`, `docs/fork/HANDOFF.md` (chỉ người dùng sửa).
   Không sửa `AGENTS.override.md`, `CLAUDE.local.md`, `.claude/settings*.json` của worktree.
   `config/fork/branches.yaml`, `config/fork/gates.yaml` chỉ `feat/qa` sửa.
6. Dùng venv của worktree (`.venv`). Không cài gói vào Python hệ thống, không sửa `requirements*.txt`
   nếu chưa được duyệt.
7. Không xóa hay ghi đè dữ liệu trong `projects/` mà mình không tạo ra.

### 4. Quality Gate: bắt buộc trước MỌI commit và MỌI push

Chưa chạy gate và chưa pass 100% thì **KHÔNG `git commit`, KHÔNG `git push`**. Không có ngoại lệ,
kể cả commit tài liệu hay "sửa nhanh".

```powershell
python scripts/fork/gate.py --stage commit   # trước mỗi git commit
python scripts/fork/gate.py --stage push     # trước mỗi git push
```

Hook `.githooks/pre-commit` và `.githooks/pre-push` gọi hai lệnh trên. CI chạy lại cùng `gate.py`.

Khi `scripts/fork/gate.py` chưa tồn tại, chạy tay các lệnh dưới đây. Script nào chưa tồn tại thì
ghi rõ "chưa có" trong báo cáo, và người dùng sẽ tự kiểm tra phạm vi.

**Gate COMMIT cho nhánh tính năng** (bootstrap do người dùng chạy theo SPEC mục 8):

```powershell
python scripts/fork/check_branch_scope.py --staged
python scripts/fork/scan_secrets.py --staged
python -m pytest tests/contracts -q
# Với nhánh Python, chạy pytest cho thư mục test riêng trong bảng. UI dùng ba lệnh npm.
# + lệnh riêng của nhánh trong bảng dưới
```

**Gate PUSH cho nhánh tính năng** chạy các test của gate commit cùng các lệnh sau. Kiểm scope và secret từ merge-base với origin/develop đến head thực của nhánh. CI chạy test trên bản merge thử của PR (SPEC mục 6.2).

```powershell
python -m pytest tests -q
# Sau khi bài E2E đầu tiên đã vào develop:
python -m pytest tests/fork/e2e -q
python scripts/fork/check_branch_scope.py --against origin/develop
python scripts/fork/scan_secrets.py --against origin/develop
```

`origin/develop` là ref cục bộ (agent không có mạng); người dùng chạy `git fetch origin` trước gate push.

**Lệnh riêng theo nhánh (chạy ở cả commit và push):**

| Nhánh | Thư mục test | Lệnh riêng bắt buộc |
|---|---|---|
| `feat/core` | `tests/fork/core`, `tests/fork/e2e` | `python -m pytest tests/contracts/test_pipeline_catalog.py -q`; `python -c "from tools.tool_registry import registry; registry.discover()"` không lỗi; test xác nhận registry tìm được tool cụ thể trong package lồng nhau |
| `feat/qa` | `tests/fork/qa` | Test cho chính gate, scope guard, secret scanner (có case chặn đúng và case cho qua đúng) |
| `feat/apimart` | `tests/fork/apimart` | `python -c "from tools.tool_registry import registry; registry.discover(); assert registry.get('apimart_gpt_image')"` |
| `feat/eleven` | `tests/fork/elevenlabs` | `python -c "from tools.tool_registry import registry; registry.discover(); assert registry.get('elevenlabs_sfx')"` |
| `feat/dreamina` | `tests/fork/dreamina` | `python -c "from tools.tool_registry import registry; registry.discover(); assert registry.get('dreamina_video')"`; `python scripts/fork/validate_models.py config/fork/dreamina_models.yaml` |
| `feat/story` | `tests/fork/story` | `python -m pytest tests/contracts/test_skill_reference_paths.py -q`; Fountain round-trip, fixture tiếng Việt, test diff một cảnh |
| `feat/bible`, `feat/board`, `feat/voice`, `feat/frames`, `feat/shoot` | `tests/fork/<tên>` | `python -m pytest tests/contracts/test_skill_reference_paths.py -q`; fixture schema hợp lệ VÀ không hợp lệ |
| `feat/previs` | `tests/fork/previs` | `python -m py_compile` cho mọi file trong `blender_scripts/fork/`; có Blender thì `python -m pytest tests/fork/previs -m requires_blender -q` |
| `feat/cut`, `feat/sound`, `feat/finish` | `tests/fork/<tên>` | Smoke FFmpeg trên media tổng hợp (lavfi testsrc/sine); không file thật, không API |
| `feat/ui` | (trong `studio-film`) | `npm --prefix studio-film run lint`; `npm --prefix studio-film test -- --run`; `npm --prefix studio-film run build` |

**Gate đạt** khi không còn lỗi/skip ngoài chính sách. Chấp nhận skip do thiếu điều kiện môi trường của marker
`live_api`, `requires_blender`, `requires_gpu`. Với ngoại lệ upstream, chạy test và đối chiếu đúng commit nền,
node ID, loại kết quả và chữ ký lỗi hoặc lý do skip đã được người dùng duyệt trong `docs/fork/baseline.md`.
Lỗi/skip mới hoặc khác chữ ký làm gate đỏ. Báo cả số liệu thô trước khi áp dụng ngoại lệ.

**Cấm tuyệt đối:**

- `--no-verify`, tắt hoặc sửa hook.
- Sửa, xóa, skip, xfail test hay nới assertion để gate xanh.
- Sửa `scripts/fork/gate.py`, `config/fork/gates.yaml`, các `conftest.py`, `.githooks/` (trừ `feat/qa` khi được giao).
- Test fail ngoài baseline đã duyệt do code upstream hoặc nhánh khác: DỪNG, báo người dùng kèm log; không tự sửa.

**Code mới phải đi kèm test mới:**

- Provider adapter: unit (payload, chọn model, lỗi thiếu key, che key trong log) + mock
  (submit -> poll -> download, timeout, retry, task lỗi) + smoke qua `dry_run()`.
- Schema `schemas/artifacts/film_*.schema.json`: ít nhất 1 fixture hợp lệ và 1 fixture không hợp lệ.
- Tool mới: test registry phát hiện được và `get_info()` hợp lệ.

### 5. Commit

1. Commit nhỏ, mỗi commit một ý. Message: `<tên-nhánh>: <mô tả ngắn>`, ví dụ `dreamina: add cli backend runner`.
2. Chỉ `git add` file trong phạm vi, liệt kê từng đường dẫn; không `git add -A`/`git add .`.
3. Không commit file sinh ra (media, `projects/`, cache, `.venv`, `node_modules`).

### 6. API key và `.env`

1. Key thật CHỈ nằm trong `.env` của worktree (copy từ file ngoài repo). `git check-ignore .env` phải trả về `.env`.
   Không bao giờ `git add -f .env`.
2. Biến của fork liệt kê trong `.env.fork.example`, giá trị bí mật luôn để TRỐNG.
3. KHÔNG mở, in, tóm tắt, trích nội dung `.env` (`cat`, `type`, `Get-Content`, `print(os.environ)`...).
4. Code đọc key qua `tools/fork/_common/env.py` (`require_env(...)`): thiếu key -> lỗi rõ ràng, không có giá trị mặc định là key thật.
5. Không viết cứng key, URL có token, model id trong code, test, fixture, docs, commit message, tên file.
   Model id lấy từ `.env` hoặc `config/fork/*.yaml`.
6. Log và lỗi chỉ hiện key đã che (ví dụ `sk-...a1b2`); mỗi adapter có test chứng minh việc che key.
7. Phiên đăng nhập Dreamina CLI là thông tin xác thực: không đọc, không copy vào repo.
8. Nghi ngờ lộ key: DỪNG, báo người dùng để thu hồi. Không tự viết lại lịch sử Git.

### 7. Mock test, không tốn credit thật

1. Test mặc định không có mạng: `tests/conftest.py` của upstream chặn socket. Không được vô hiệu hóa.
2. Test dùng key giả (`monkeypatch.setenv("APIMART_API_KEY", "test-apimart-key")`).
3. Client nhận `transport` (HTTP) thay thế được; test dùng fake transport + fixture JSON đã làm sạch
   trong `tests/fork/fixtures/<provider>/`.
4. **Subprocess không được network guard chặn.** Backend Dreamina CLI nhận `runner` thay thế được;
   test bắt buộc mock `runner`, không gọi lệnh `dreamina` thật.
5. Test gọi API thật mang `@pytest.mark.live_api`, CHỈ người dùng chạy:
   `$env:OPENMONTAGE_ALLOW_NETWORK="1"; python -m pytest -m live_api tests/fork/<provider> -q`,
   với cấu hình rẻ nhất và tôn trọng `FORK_LIVE_MAX_USD`. Agent không được đặt biến `OPENMONTAGE_ALLOW_NETWORK`.
6. Fixture ghi từ phản hồi thật chỉ do người dùng tạo, đã xóa URL có chữ ký, token, email, ID tài khoản.
7. Code có thể tiêu tiền phải qua `estimate_cost` và tôn trọng ngân sách pipeline.
   Không đổi provider/model âm thầm.

### 8. Báo cáo khi kết thúc mỗi task

Liệt kê (đường dẫn file dùng dạng tương đối so với gốc worktree):
- Các lệnh gate đã chạy và kết quả (số passed/skipped).
- File đã đổi.
- FORK-PATCH mới (nếu có).
- Commit đã tạo.
- Việc còn dở hoặc cần người dùng quyết.

<!-- FORK:END -->
