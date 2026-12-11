# Đặc tả hợp nhất: Fork OpenMontage cho sản xuất phim AI

> Phiên bản 1.2 (2026-12-11). Tài liệu nền cho mọi Codex CLI Agent. Chỉ người dùng được sửa file này.
> Tổng hợp từ 3 câu trả lời thiết kế: **[A1]** chiến lược fork, nhánh và multi-agent ·
> **[A2]** pipeline `ai-film`, providers, nhánh `feat/*`, quality gate · **[A3]** định dạng kịch bản Fountain;
> và hướng dẫn triển khai Đợt 0 **[G0]**.
> Repo upstream đã khảo sát: `OpenMontageInc/OpenMontage`, commit `d56b9ab` (2026-12-09).
> Môi trường: Windows 10 + Codex CLI (gói Business).
> **Đường dẫn chuẩn:** repo đã fork và clone tại `D:\Projects\OpenMontage` (xem mục 2.6).
> Mục 7 ghi các quyết định đã duyệt và mốc kiểm chứng kỹ thuật.

---

## 1. Bản tóm tắt hợp nhất (Consolidated Spec Summary)

| ID | Quyết định | Nguồn |
|---|---|---|
| D-01 | `origin` = fork của bạn; `upstream` = `OpenMontageInc/OpenMontage`, URL push bị khóa (`NO_PUSH_TO_UPSTREAM`). | A1 |
| D-02 | `main` của fork chỉ là bản sao của `upstream/main`: không ai commit, chỉ fast-forward. | A1 |
| D-03 | `develop` là nhánh tích hợp duy nhất, là default branch của fork, chỉ nhận PR. | A1 |
| D-04 | Mọi phát triển diễn ra trên `feat/<tên>`: một nhánh = một agent = một worktree. Tên `feat/*` thay cho `lane/*` của [A1]. | A1, A2 |
| D-05 | `integration/nightly` là nhánh dùng một lần: bot gộp `develop` + mọi `feat/*` rồi chạy test để phát hiện xung đột sớm. | A1 |
| D-06 | Upstream được kéo về mỗi ngày qua PR `sync/upstream-YYYYMMDD` vào `develop`, phải qua CI. | A1 |
| D-07 | Additive-first: chỉ thêm file mới. Sửa file upstream phải được duyệt, có comment `FORK-PATCH(<nhánh>)` và được khai báo trong `docs/fork/patches/<nhánh>.md`. | A1, A2 |
| D-08 | Nhánh `feat/*` merge `develop` vào bằng **merge** (không rebase). PR `feat/* -> develop` dùng **merge commit** (không squash). | A1 |
| D-09 | Mỗi worktree có venv, `node_modules`, `.env`, danh tính Git và file luật agent riêng. Worktree nằm NGOÀI thư mục repo chính (`D:\Projects\OpenMontage-wt\<tên>`). | A1, G0 |
| D-10 | Không sửa `cinematic.yaml`. Xây pipeline mới `pipeline_defs/ai-film.yaml` (category `cinematic`). | A2 |
| D-11 | Phân cấp sản xuất Film -> Act -> Sequence -> Scene -> Shot. EP chạy theo từng sequence, có checkpoint theo scene. | A2 |
| D-12 | Schema artifact mới: `schemas/artifacts/film_*.schema.json` (loader chỉ đọc thư mục này). | A2 |
| D-13 | Tool mới: `tools/fork/<package>/` (có `__init__.py`; registry dùng `pkgutil.walk_packages`). | A2 |
| D-14 | Ảnh: APIMART -> GPT Image (model đọc từ `.env`, không viết cứng). | A2 |
| D-15 | Âm thanh: ElevenLabs. Tái dùng `elevenlabs_tts`, `music_gen`, `elevenlabs_soundtrack`; viết mới `elevenlabs_sfx` (+ tùy chọn tool thoại nhiều giọng). | A2 |
| D-16 | Video: Dreamina đa backend (`cli`, `byteplus`, `apimart`), danh sách model trong `config/fork/dreamina_models.yaml`, mặc định `seedance-2.0-fast`, có tham số `model_id` thô cho model mới. | A2 |
| D-17 | Không đổi provider/model/runtime âm thầm. Mọi take chạy 2.0 Fast; nâng model cho hero shot chỉ sau khi người dùng duyệt. | A2 |
| D-18 | Kịch bản: Fountain là bản cho người đọc và sửa; JSON `film_screenplay` (validate bằng schema) là bản cho máy chạy. | A3 |
| D-19 | Số cảnh Fountain (`#12#`) là ID ổn định, cho phép sinh lại có chọn lọc chỉ các cảnh đã đổi. | A3 |
| D-20 | Quality gate 3 lớp: luật trong `AGENTS.md` + hook Git (`.githooks/`) + CI chạy lại cùng `scripts/fork/gate.py`. | A2 |
| D-21 | Gate đạt khi không có lỗi hoặc skip ngoài chính sách. Cho phép skip do thiếu điều kiện của marker `live_api`, `requires_blender`, `requires_gpu`; ngoại lệ upstream chỉ theo đúng commit, node ID, loại kết quả và chữ ký đã duyệt ở mục 6.2. | A2 |
| D-22 | Test mặc định không có mạng (network guard sẵn có của upstream). Client nhận `transport`/`runner` thay thế được; subprocess bắt buộc mock. | A2 |
| D-23 | Key thật chỉ nằm trong `.env` (gitignored), copy từ file ngoài repo. Biến fork liệt kê trong `.env.fork.example` (không sửa `.env.example` upstream). | A1, A2 |
| D-24 | Mặc định agent KHÔNG push; người dùng review rồi push (Chế độ A). Chế độ B (tài khoản bot) là tùy chọn. | A1 |
| D-25 | Mở agent theo đợt, tối đa 3-4 agent chạy cùng lúc. | A1, A2 |
| D-26 | Đóng góp ngược các cải tiến chung qua nhánh `upstream-pr/<chủ-đề>`. | A1 |
| D-27 | Giấy phép AGPLv3: nếu đưa UI/canvas lên làm dịch vụ web cho người khác dùng, phải công khai mã nguồn bản fork. | A1 |
| D-28 | Bố cục thư mục chuẩn: `D:\Projects\OpenMontage` (clone chính, luôn ở `main`), `D:\Projects\OpenMontage-wt\` (worktree), `D:\Projects\OpenMontage-local\` (ngoài Git: key, template, script). | G0 |
| D-29 | Các việc Git "cấp tích hợp" do NGƯỜI DÙNG làm: merge `develop` vào `feat/*`, push (Chế độ A), mở và merge PR, giải conflict upstream. Agent chỉ sửa code, chạy gate, commit. | A1, A2 |
| D-30 | File chỉ người dùng sửa: `docs/fork/SPEC.md`, `docs/fork/baseline.md`, `docs/fork/HANDOFF.md`. | G0 |
| D-31 | Nhánh `feat/*` tạo SAU khi PR khởi tạo (bootstrap) đã vào `develop`; required check `fork-ci` và `core.hooksPath` bật SAU khi `feat/qa` đã vào `develop`. | G0 |
| D-32 | Đợt 0 nghiệm thu Codex ở Chế độ A. Claude Code được nghiệm thu ở mốc riêng trước khi dùng, cùng bộ luật: mỗi worktree có `CLAUDE.local.md` (không commit) import `AGENTS.md`, `AGENTS.override.md`, `docs/fork/HANDOFF.md`; luật chặn đặt trong `%USERPROFILE%\.claude\settings.json`. Một worktree chỉ chạy MỘT agent tại một thời điểm (Codex hoặc Claude). Với Claude Code chỉ dùng Chế độ A (không push). | G0 |

---

## 2. Chiến lược Git, phân nhánh và cô lập multi-agent

### 2.1 Mô hình nhánh

```
upstream/main (OpenMontageInc, CHỈ ĐỌC)
      |  fetch hằng ngày (bot)
      v
origin/main            bản sao y hệt upstream, chỉ fast-forward
      |  PR sync/upstream-YYYYMMDD (bot, qua CI)
      v
origin/develop         nhánh tích hợp, default branch, chỉ nhận PR
   ^    ^    ^
feat/core  feat/qa  feat/apimart ... feat/ui      (1 nhánh = 1 agent = 1 worktree)

integration/nightly    bot dựng lại = develop + mọi feat/*, chạy test, force-push
sync/manual-YYYYMMDD   giải conflict upstream bằng tay
upstream-pr/<chủ-đề>   nhánh gửi PR ngược lên upstream (cắt từ upstream/main)
```

| Nhánh | Ai ghi | Cách cập nhật |
|---|---|---|
| `main` | Chỉ bot sync / admin | Fast-forward từ `upstream/main`; lệch là lỗi, job báo đỏ |
| `develop` | Chỉ qua PR | Merge commit từ `feat/*` và `sync/*` |
| `feat/*` | Agent (commit), người dùng hoặc bot (push) | Merge `origin/develop` vào hằng ngày |
| `integration/nightly` | Bot | Dựng lại mỗi lần, force-push |
| `sync/upstream-*` | Bot | Tạo mới mỗi ngày nếu upstream có commit mới |
| `sync/manual-*`, `upstream-pr/*` | Người dùng | Thủ công |

Không có nhánh `upstream` riêng trong fork: `origin/main` đóng vai trò bản đồng bộ upstream.

### 2.2 Remote và khóa upstream

Repo đã được fork và clone tại `D:\Projects\OpenMontage`. Kiểm tra và cấu hình (chạy một lần):

```powershell
$Repo = "D:\Projects\OpenMontage"
git -C $Repo remote -v                                  # origin phải là fork của bạn
git -C $Repo remote add upstream https://github.com/OpenMontageInc/OpenMontage.git   # bỏ qua nếu đã có
git -C $Repo remote set-url --push upstream NO_PUSH_TO_UPSTREAM
git -C $Repo fetch upstream
git -C $Repo switch main
git -C $Repo merge --ff-only upstream/main              # main phải fast-forward được; lỗi -> dừng, kiểm tra lại
git -C $Repo push origin main
git -C $Repo branch develop main                        # bỏ qua nếu đã có
git -C $Repo push -u origin develop
```

Các nhánh `feat/*` được tạo SAU khi PR khởi tạo đã vào `develop` (mục 8, bước 4):

```powershell
git -C $Repo fetch origin
$feats = "core","qa","apimart","eleven","dreamina","story","bible","board","previs","voice","frames","shoot","cut","sound","finish","ui"
foreach ($f in $feats) { git -C $Repo branch "feat/$f" origin/develop; git -C $Repo push -u origin "feat/$f" }
```

Trên GitHub (fork):
1. Settings -> General: default branch = `develop` (workflow theo lịch chỉ chạy trên default branch).
2. Tab Actions: bật Actions (fork mặc định tắt).
3. Tắt workflow gốc không cần trong UI; **không xóa file** workflow upstream.

### 2.3 Ruleset bảo vệ nhánh

| Mẫu nhánh | Luật |
|---|---|
| `main` | Chặn force-push, chặn xóa. Chỉ admin hoặc token sync cập nhật. |
| `develop` | Bắt buộc PR, chặn force-push. Thêm required check `fork-ci` CHỈ SAU KHI `feat/qa` đã merge (bật sớm sẽ kẹt mọi PR vì workflow chưa tồn tại). |
| `feat/*` | Chặn force-push, chặn xóa. |
| `integration/*`, `sync/*` | Để trống (bot quản lý). |

### 2.4 Tài khoản và quyền

| Hạng mục | Quy định |
|---|---|
| Chế độ A (mặc định) | Agent chỉ commit cục bộ, không có mạng (sandbox Codex). Người dùng xem diff rồi tự `git push`. Tài khoản GitHub chính không lộ cho agent. |
| Chế độ B (tùy chọn) | Tài khoản bot riêng `<ban>-bot`, collaborator quyền Write. Bật cho từng worktree: `git -C D:\Projects\OpenMontage-wt\<tên> config --worktree remote.origin.pushurl https://<ban>-bot@github.com/<ban>/OpenMontage.git` và đặt `PUSH_ALLOWED: true` trong `AGENTS.override.md`. Git Credential Manager lưu credential bot riêng. Ruleset chặn bot ghi vào `main`/`develop`. |
| Danh tính commit | Mỗi worktree: `user.name = codex-<tên>`, `user.email = codex-<tên>@users.noreply.github.com` (cần `extensions.worktreeConfig true`). |
| Token cho Actions | Fine-grained PAT, chỉ repo fork, quyền Contents + Pull requests + Issues + Workflows (read/write), hạn 90 ngày, lưu secret `SYNC_TOKEN`. Lý do: `GITHUB_TOKEN` không push được commit có sửa `.github/workflows`, và PR tạo bằng `GITHUB_TOKEN` không kích hoạt CI. |

### 2.5 Môi trường Windows 10

```powershell
winget install Git.Git GitHub.cli Python.Python.3.12 Gyan.FFmpeg BlenderFoundation.Blender CoreyButler.NVMforWindows
nvm install 22.23.4; nvm use 22.23.4        # repo dùng .node-version = 22.23.4
npm i -g @openai/codex
codex login                                  # tài khoản Business

git -C D:\Projects\OpenMontage config core.longpaths true
git -C D:\Projects\OpenMontage config core.autocrlf true
git -C D:\Projects\OpenMontage config rerere.enabled true
git -C D:\Projects\OpenMontage config fetch.prune true
git -C D:\Projects\OpenMontage config merge.conflictstyle zdiff3
```

`%USERPROFILE%\.codex\config.toml` (tối thiểu):

```toml
approval_policy = "on-request"
sandbox_mode    = "workspace-write"

[windows]
sandbox = "elevated"   # đổi "unelevated" nếu lỗi; cuối cùng mới dùng WSL2
```

Trong worktree, `.git` là file trỏ về `D:\Projects\OpenMontage\.git\worktrees\<tên>` (ngoài thư mục làm việc), nên Codex có thể xin phép khi commit.
Script `.ps1` trong tài liệu này chỉ dùng ký tự ASCII, vì PowerShell 5.1 (mặc định của Windows 10) đọc file không có BOM theo bảng mã ANSI.

### 2.6 Cô lập bằng git worktree

Bố cục thư mục chuẩn:

```
D:\Projects\
  OpenMontage\              clone chính, luôn ở nhánh main, KHÔNG làm việc và KHÔNG mở agent ở đây
  OpenMontage-wt\
    develop\                worktree nhánh develop (người dùng: baseline, PR khởi tạo, giải conflict)
    qa\  core\  apimart\ ...  worktree nhánh feat/<tên>, mỗi agent một thư mục
  OpenMontage-local\        NGOÀI Git
    shared.env              key thật
    templates\AGENTS.override.template.md
    new-worktree.ps1
    status.ps1              bảng trạng thái offline, dùng -Fetch để cập nhật ref
    check-setup.ps1
    baseline.txt
```

Worktree đặt ngoài thư mục repo chính vì hai lý do: worktree lồng bên trong sẽ hiện thành file lạ trong `git status` của clone chính, và một phiên Codex mở ở clone chính sẽ nhìn thấy (và có thể ghi vào) mọi worktree.

Thiết lập một lần: trước khi gọi new-worktree.ps1, người dùng đặt ba script vào OpenMontage-local và mẫu override vào thư mục templates theo Q-20. shared.env là tùy chọn ở Đợt 0.

```powershell
$Repo = "D:\Projects\OpenMontage"
New-Item -ItemType Directory -Force D:\Projects\OpenMontage-wt, D:\Projects\OpenMontage-local\templates | Out-Null
git -C $Repo config extensions.worktreeConfig true
Add-Content "$Repo\.git\info\exclude" "AGENTS.override.md`nCLAUDE.local.md"
D:\Projects\OpenMontage-local\new-worktree.ps1 -Name develop
```

Tạo worktree cho một nhánh: `D:\Projects\OpenMontage-local\new-worktree.ps1 -Name qa`. Script (file `new-worktree.ps1`) làm các việc:
- Tạo worktree `D:\Projects\OpenMontage-wt\<tên>` trên `feat/<tên>` (hoặc `develop`).
- Tạo `.venv`, cài `requirements-dev.txt` + `piper-tts`, cài `remotion-composer` bằng `npm.cmd install`.
- Nếu Python Launcher không tìm được bản 3.12 do uv quản lý, truyền `-Python312 (uv python find --offline 3.12)` cho cả new-worktree.ps1 và check-setup.ps1. Phiên chạy phải tìm thấy Node đúng phiên bản trong .node-version qua PATH.
- Kiểm tra quy tắc Git ignore cho .env trước khi copy. Đợt 0 không cần shared.env. Khi cài đặt dở dang, người dùng kiểm tra đúng thư mục và nhánh, chạy lại new-worktree.ps1 với cùng tham số và -Resume. Script xác minh repo và nhánh, dùng lại venv, chạy lại cài dependency và giữ file env/override đã có. Chạy check-setup.ps1 sau khi đã dựng đủ develop, qa, core.
- Đặt danh tính Git và sinh AGENTS.override.md cho mỗi nhánh tính năng. Thiếu template bắt buộc phải báo lỗi.
- Trước mốc nghiệm thu Claude, bổ sung template, sinh và kiểm tra CLAUDE.local.md cùng luật chỉ dùng Chế độ A. Các file hướng dẫn cục bộ phải được Git bỏ qua.

Quy tắc cô lập:
- Mỗi agent chạy trong tab Windows Terminal riêng: `cd D:\Projects\OpenMontage-wt\<tên>; .\.venv\Scripts\Activate.ps1; codex`.
- Không bao giờ mở agent ở `D:\Projects\OpenMontage` hoặc `D:\Projects\OpenMontage-wt\develop`.
- Không bao giờ mở hai agent trên cùng một worktree.
- Chạy Backlot / Remotion Studio ở nhiều worktree cùng lúc thì đặt cổng khác nhau.
- `.git\info\exclude` dùng chung cho mọi worktree, nên `AGENTS.override.md` và `CLAUDE.local.md` không bao giờ bị commit. `.env`, `.venv/`, `node_modules/`, `projects/` đã có trong `.gitignore` của upstream.
- Codex desktop app trên Windows (hỗ trợ worktree, thread song song) là lựa chọn thay CLI; cấu trúc giữ nguyên.

Mẫu nguồn là `AGENTS.override.template.md` trong Mentor. Khi triển khai, đặt mẫu ở `OpenMontage-local/templates/`. Script thay `{{NAME}}` và `{{WORKTREE}}` bằng tên nhánh tính năng và đường dẫn worktree thực tế.

### 2.7 Vòng làm việc hằng ngày

1. Sáng: bot tạo PR `sync/upstream-*`; CI xanh -> người dùng merge vào `develop` (merge commit).
2. Người dùng cập nhật từng worktree (agent không làm việc này):
   ```powershell
   git -C D:\Projects\OpenMontage fetch origin
   if ($LASTEXITCODE -ne 0) { throw "Fetch failed" }
   foreach ($d in Get-ChildItem D:\Projects\OpenMontage-wt -Directory) {
     $expected = if ($d.Name -eq "develop") { "develop" } else { "feat/$($d.Name)" }
     $branch = git -C $d.FullName branch --show-current
     if ($LASTEXITCODE -ne 0 -or $branch -ne $expected) { throw "Unexpected branch: $d" }
     $changes = git -C $d.FullName status --porcelain
     if ($LASTEXITCODE -ne 0 -or $changes) { throw "Check worktree: $d" }
     if ($branch -eq "develop") { git -C $d.FullName merge --ff-only origin/develop }
     else { git -C $d.FullName merge --no-edit origin/develop }
     if ($LASTEXITCODE -ne 0) { throw "Merge failed: $d" }
   }
   ```
3. Giao việc theo mẫu: *"Nhiệm vụ: <việc>. Tiêu chí xong: <test/kết quả>. Chỉ sửa trong phạm vi nhánh. Lập kế hoạch trước, chờ duyệt rồi mới code."*
4. Agent code -> chạy gate commit -> commit.
5. Người dùng đọc diff -> `git fetch origin` -> chạy gate push -> push (Chế độ A).
6. Tính năng xong -> người dùng mở PR `feat/<tên> -> develop`, merge commit.

### 2.8 Đồng bộ upstream và xử lý conflict

Tự động: workflow `fork-sync-upstream` (Phụ lục B). Khi conflict, workflow mở issue và người dùng xử lý trong `D:\Projects\OpenMontage-wt\develop`:

```powershell
cd D:\Projects\OpenMontage-wt\develop
git fetch upstream; git fetch origin
git switch -c "sync/manual-$(Get-Date -f yyyyMMdd)" origin/develop
git merge upstream/main
# Giải conflict: GIỮ code upstream, áp lại các FORK-PATCH theo docs/fork/patches/*.md
python -m pytest tests -q
git commit; git push -u origin HEAD
gh pr create --base develop
git switch develop
```

Người dùng thực hiện merge và giải conflict. Agent có thể phân tích diff khi được hỏi. Remote upstream dùng chung giữa các worktree, rerere lưu cách giải đã áp dụng.

### 2.9 Năm nguyên tắc chống conflict

1. `main` là gương soi upstream, không commit.
2. Additive-first: file mới có tiền tố `fork`/`film` hoặc nằm trong thư mục `fork/`.
3. Sửa file upstream: ít nhất có thể, có `FORK-PATCH(<nhánh>): <lý do>`, khai báo trong `docs/fork/patches/<nhánh>.md` (mỗi nhánh một file riêng, tránh conflict khi cùng ghi cuối một file).
4. Không sửa `CODEX.md`, `AGENT_GUIDE.md`, `CLAUDE.md`... của upstream. Ngoại lệ duy nhất: khối fork nối vào cuối `AGENTS.md`, giữa marker `FORK:BEGIN/END` (patch của `feat/core`).
5. Đồng bộ nhỏ và thường xuyên, `rerere` bật.

### 2.10 Đóng góp ngược lên upstream

```powershell
git switch -c upstream-pr/<chu-de> upstream/main
git cherry-pick <commit>
git push -u origin HEAD
gh pr create --repo OpenMontageInc/OpenMontage
```

---

## 3. Ma trận phân nhánh và phạm vi agent

Phạm vi chung cho mọi nhánh: `docs/fork/<tên>/**` (gồm `docs/fork/<tên>/requests.md` để gửi yêu cầu cho nhánh khác) và `docs/fork/patches/<tên>.md`.
Chỉ người dùng sửa: `docs/fork/SPEC.md`, `docs/fork/baseline.md`, `docs/fork/HANDOFF.md`.
Worktree của mỗi nhánh: `D:\Projects\OpenMontage-wt\<tên>` (ví dụ `feat/qa` -> `D:\Projects\OpenMontage-wt\qa`).
Mỗi nhánh từ story đến finish được sửa tests/fork/<tên>/** cho test và fixture của mình. Nhánh ui đặt test riêng trong studio-film/**.
Gate commit gồm kiểm phạm vi, quét secret, tests/contracts và test riêng của nhánh. Gate push kiểm thay đổi đã commit theo mục 6.2 và chạy toàn bộ tests/. Gate E2E riêng bật sau khi bài E2E đầu tiên đã vào develop.
Lệnh cụ thể nằm trong `AGENTS.md`, mục 4.

| Nhánh | Giai đoạn / chức năng | Phạm vi thư mục/file | Test bắt buộc riêng (trước commit và push) |
|---|---|---|---|
| `feat/core` | Khung pipeline `ai-film`, EP, phân cấp film -> shot, ngân sách, nền adapter chung | `pipeline_defs/ai-film.yaml`, `skills/pipelines/ai-film/executive-producer.md`, `tools/fork/__init__.py`, `tools/fork/_common/**` (gồm `testing.py`: FakeTransport, FakeRunner), `tests/fork/core/**`, `tests/fork/e2e/**`, `.env.fork.example`, khối fork trong `AGENTS.md` | `tests/contracts/test_pipeline_catalog.py`; registry tìm được tool cụ thể trong package lồng nhau; bật gate E2E sau bài E2E đầu tiên trên develop |
| `feat/qa` | Gate, hook, CI, scope guard, secret scan, conftest fork | `.githooks/**`, `scripts/fork/**` (gồm `gate.py`, `check_branch_scope.py`, `scan_secrets.py`, `validate_models.py`), `config/fork/{gates,branches}.yaml`, `.github/workflows/fork-*`, `tests/fork/conftest.py`, `tests/fork/qa/**` | Test cho chính gate/scope/secret scanner (case chặn đúng và case cho qua đúng) |
| `feat/apimart` | Adapter APIMART GPT Image | `tools/fork/apimart/**`, `tests/fork/apimart/**`, `tests/fork/fixtures/apimart/**`, `.agents/skills/fork-apimart/**` | Unit + mock + smoke (`dry_run`); registry có `apimart_gpt_image`; test che key |
| `feat/eleven` | Adapter ElevenLabs SFX (+ thoại nhiều giọng) | `tools/fork/elevenlabs/**`, `tests/fork/elevenlabs/**`, `tests/fork/fixtures/elevenlabs/**` | Unit + mock + smoke; registry có `elevenlabs_sfx`; test che key |
| `feat/dreamina` | Adapter video Dreamina đa backend | `tools/fork/dreamina/**`, `config/fork/dreamina_models.yaml`, `tests/fork/dreamina/**`, `tests/fork/fixtures/dreamina/**` | Unit + mock (cả `runner` CLI) + smoke; registry có `dreamina_video`; validate model config |
| `feat/story` | research -> pitch -> story (beat sheet, bản đồ retention) -> screenplay (Fountain) | `skills/pipelines/ai-film/{research,pitch,story,screenplay}-director.md`, `schemas/artifacts/film_{pitch,beats,screenplay}.schema.json`, `tools/fork/screenplay/**` | Fixture schema đúng/sai; `test_skill_reference_paths.py`; Fountain round-trip, fixture tiếng Việt, test diff một cảnh |
| `feat/bible` | Character / world / look bible, khóa danh tính, kiểm continuity | `skills/pipelines/ai-film/bible-director.md`, `schemas/artifacts/film_*_bible.schema.json`, `tools/fork/continuity/**` | Fixture schema đúng/sai; đường dẫn skill; test bộ kiểm danh tính |
| `feat/board` | Shot list, phân loại độ khó D1-D5/T, storyboard | `skills/pipelines/ai-film/shotlist-director.md`, `schemas/artifacts/film_shot_list.schema.json`, `tools/fork/shotlist/**` | Fixture schema; test phân loại độ khó; test chia shot theo thời lượng tối đa của model |
| `feat/previs` | Blender blockout, camera path, animatic | `blender_scripts/fork/**`, `tools/fork/previs/**`, `skills/pipelines/ai-film/previs-director.md` | `py_compile` script Blender; smoke `requires_blender` nếu có Blender |
| `feat/voice` | Thu thoại trước, timing, lip-sync | `skills/pipelines/ai-film/voice-director.md`, `schemas/artifacts/film_dialogue.schema.json`, `tools/fork/voice/**` | Fixture schema; mock ElevenLabs |
| `feat/frames` | Keyframe đầu/cuối mỗi shot | `skills/pipelines/ai-film/keyframe-director.md`, `schemas/artifacts/film_keyframes.schema.json`, `tools/fork/keyframes/**` | Fixture schema; mock APIMART |
| `feat/shoot` | Sinh video, quản lý take, dailies | `skills/pipelines/ai-film/{shoot,dailies}-director.md`, `schemas/artifacts/film_takes.schema.json`, `tools/fork/shoot/**` | Router độ khó -> model; test "không hạ cấp âm thầm" |
| `feat/cut` | Assembly -> rough -> fine cut, nhịp, retention | `skills/pipelines/ai-film/cut-director.md`, `tools/fork/edit/**` | Smoke FFmpeg trên media tổng hợp |
| `feat/sound` | SFX theo cue sheet, score, mix | `skills/pipelines/ai-film/sound-director.md`, `schemas/artifacts/film_sound_plan.schema.json`, `tools/fork/sound/**` | Smoke FFmpeg; mock ElevenLabs |
| `feat/finish` | Màu, finishing, QC, deliver | `skills/pipelines/ai-film/{finish,qc,deliver}-director.md`, `styles/fork-*.yaml`, `tools/fork/finish/**` | Smoke FFmpeg; test playbook |
| `feat/ui` | Canvas / storyboard / timeline | `studio-film/**` | `npm --prefix studio-film run lint`, `test -- --run`, `run build` |

Quy tắc phụ:
- Chỉ feat/core sửa pipeline_defs/ai-film.yaml. Loader ở d56b9ab đã nạp được manifest một stage. Đợt 0 dùng manifest và dữ liệu thử trong tests/fork/e2e; từ Đợt 2 mới đăng ký các stage sản xuất đã đủ director và hợp đồng dữ liệu. Nhánh stage gửi yêu cầu qua docs/fork/<tên>/requests.md.
- `tools/fork/continuity/**` (của `feat/bible`) được `feat/shoot` dùng nhưng không sửa.
- Thứ tự mở agent: Đợt 0 `core`, `qa` -> Đợt 1 `apimart`, `eleven`, `dreamina` -> Đợt 2 `story`, `bible`, `board`, `voice` -> Đợt 3 `previs`, `frames`, `shoot` -> Đợt 4 `cut`, `sound`, `finish`, `ui`.

Đối chiếu tên cũ [A1] -> mới [A2]: `lane/qa-ci -> feat/qa`, `lane/script -> feat/story`, `lane/blender -> feat/previs`, `lane/ui-canvas -> feat/ui`, `lane/character -> feat/bible`, `lane/audio-vi -> feat/voice + feat/sound`, `lane/skills -> mỗi nhánh stage sở hữu skill của mình`.

---

## 4. Pipeline cinematic khép kín (`ai-film`)

Mục tiêu là sản xuất phim điện ảnh quy mô lớn theo sequence. Với mỗi đại cảnh, pitch nêu tác dụng đối với câu chuyện, dự toán và chuẩn bản giao; shotlist phân loại độ khó, previs thử dàn cảnh và đường máy, dailies chọn take theo diễn xuất và continuity. Trước khi nhân rộng sang cả phim, duyệt một sequence đại diện có thoại, hành động hoặc VFX và chuyển cảnh. Xem bản dựng cùng âm thanh để đánh giá nhịp, hướng chuyển động, tính nhất quán nhân vật và chi phí thực tế. Bài thử offline Đợt 0 kiểm đường chạy kỹ thuật; sequence đại diện dùng để duyệt chất lượng sản xuất khi các stage tương ứng đã sẵn sàng.

### 4.1 Hiện trạng pipeline cinematic upstream

`pipeline_defs/cinematic.yaml` v2.0 có 8 stage, điều phối bởi `executive-producer`, với các giới hạn: ngân sách $2, 12 phút, tối đa 3 lần sửa mỗi stage, `custom_tools: false`. Pipeline này thiết kế cho trailer/montage ngắn và mạnh nhất khi có footage sẵn.

| Stage | Đầu vào -> Xử lý -> Đầu ra |
|---|---|
| research | prompt (+ video tham chiếu) -> >= 8 web search, >= 3 hướng -> `research_brief` |
| proposal | research_brief -> 3 concept, `delivery_promise`, khóa `render_runtime`, chi phí (+ sample 10-15s) -> `proposal_packet`, `decision_log` |
| script | proposal_packet -> beat map hook/escalation/reveal/landing -> `script` |
| scene_plan | script -> hero frame, chuyển cảnh, checklist 5 khía cạnh -> `scene_plan` |
| assets | scene_plan -> footage, insert sinh bằng AI, nhạc (mặc định Pixabay), sample trước khi batch -> `asset_manifest` |
| edit | scene_plan + asset_manifest -> cắt theo cảm xúc -> `edit_decisions` |
| compose | edit_decisions -> Remotion/HyperFrames/FFmpeg, LUT, mix, ffprobe -> `render_report`, `final_review` |
| publish | render_report -> xuất bản -> `publish_log` |

Điểm nghẽn:
1. Quy mô phim ngắn: một agent ôm cả phim.
2. Script là beat map trailer, không phải kịch bản.
3. Không có hệ thống nhất quán nhân vật.
4. Stage assets gánh mọi loại media, không quản lý take.
5. Thiếu thu thoại, lip-sync và tool SFX ElevenLabs độc lập.
6. QC chỉ ở mức kỹ thuật.
7. Màu chỉ có LUT.
8. Playbook khuyến nghị là `flat-motion-graphics`.
9. `custom_tools: false`.

Giữ nguyên: gate duyệt cưỡng chế khi ghi checkpoint, cấm đổi âm thầm, sample trước batch, checklist 5 khía cạnh, tự review prompt kiểu CHAI, network guard trong test.

### 4.2 Căn cứ kỹ thuật cho pipeline mới

- `lib/checkpoint.py` lấy danh sách stage hợp lệ từ manifest khi có `pipeline_type`, nên stage tên mới chạy được (tiền lệ: `character_design`, `rig_plan` của character-animation).
- `schemas/artifacts/__init__.py` chỉ nạp schema trong `schemas/artifacts/`.
- `tests/contracts/test_pipeline_catalog.py` tự nạp mọi manifest trong `pipeline_defs/`, nên `ai-film.yaml` được kiểm tự động.

### 4.2.1 Sáu hợp đồng tích hợp bắt buộc

1. **Đầu ra tại checkpoint — core và QA.** Ở d56b9ab, checkpoint bỏ qua tên ngoài `ARTIFACT_NAMES`; khai báo `produces` hoặc thêm schema chưa đủ để chặn dữ liệu lỗi. Core đặt kiểm tra đầu ra bắt buộc và schema trên đường ghi checkpoint mà EP thực sự gọi, trước khi ghi trạng thái chờ duyệt hoặc hoàn tất. QA kiểm ba trường hợp qua đường ghi/đọc này: thiếu artifact và sai kiểu đều bị từ chối, bản hợp lệ đọc lại được. Giữ tương thích khi đọc dự án upstream cũ. Nếu cần chạm file upstream, core trình đường dẫn và patch để người dùng duyệt trước.
2. **Tiến độ theo cảnh — core.** Giữ checkpoint upstream cho trạng thái stage của dự án. Trong thư mục dữ liệu của từng dự án, lưu riêng tiến độ theo ID ổn định của sequence, scene, shot và take, kèm phiên bản đầu vào, phụ thuộc, take được duyệt, task đang chạy và khoản chi. Khi tiếp tục phiên, EP đọc lại dữ liệu này. Sửa thoại chỉ đánh dấu các kết quả phụ thuộc cần làm lại; bản dựng toàn sequence phải cập nhật nếu timing thay đổi. Các take đã duyệt ở cảnh độc lập vẫn dùng được.
3. **Bàn giao giữa các stage — core điều phối.** Mỗi stage trong manifest phải chỉ rõ director, đầu vào bắt buộc, đầu ra, bên đọc tiếp và điều kiện duyệt. Các điểm nối với cinematic upstream được quy định ngay dưới bảng 17 stage. EP và director giữ quyền quyết định sáng tạo; Python thực hiện kiểm dữ liệu, lưu trạng thái và gọi tool.
4. **Lựa chọn provider và ngân sách — core cùng các nhánh provider.** Ghi tool, provider, backend, model và quyết định duyệt trước khi submit. Kiểm qua selector thực tế: nếu lựa chọn đã duyệt không khả dụng, dừng trước khi gửi yêu cầu tính phí. Dùng CostTracker của upstream cho estimate, reserve và reconcile; phần cost của fork liên kết entry_id với shot, take và task provider. Lưu task trước khi poll/download. Nếu submit bị ngắt trước khi nhận ID, tra cứu bằng khóa yêu cầu khi backend hỗ trợ; nếu chưa xác định được kết quả, giữ trạng thái chờ đối soát và không tự submit lại.
5. **Bàn dựng Backlot — core sở hữu ánh xạ, ui dùng lại.** Core ánh xạ dữ liệu phim sang script, scene_plan và asset_manifest mà Backlot đọc, giữ cùng ID cảnh, shot và take. Lấy trạng thái duyệt từ tiến độ ở mục 2 và hiển thị đúng take được chọn. Đợt 0 kiểm trên Backlot hiện có, trước khi mở nhánh ui. Nếu cần sửa Backlot để hiển thị thông tin còn thiếu, phải duyệt phạm vi patch. studio-film dùng lại dữ liệu dự án này.
6. **Test hợp đồng ai-film — core viết fixture/E2E, QA đưa vào gate.** Với từng stage đã đăng ký, kiểm director tồn tại, tool tra được trong registry, artifact có schema và đầu ra đáp ứng đầu vào của stage tiêu thụ. Đi qua selector, API ghi/đọc checkpoint và đường render thực tế với provider giả. Giữ test catalog và test đường dẫn upstream. Test mới phải phát hiện được cả trường hợp manifest nạp thành công nhưng director bị thiếu.

### 4.3 Bản đồ pipeline end-to-end

Ký hiệu: `[CÓ]` có sẵn · `[NÂNG]` nâng cấp từ stage có sẵn · `[MỚI]` bước mới.

| # | Stage | Loại | Nội dung | Provider | Nhánh |
|---|---|---|---|---|---|
| 1 | research | NÂNG | + phim tham chiếu cùng thể loại, khán giả mục tiêu | web search | story |
| 2 | pitch | NÂNG | logline, comps, thời lượng, lời hứa thể loại, ngân sách theo act | - | story |
| 3 | story | MỚI | treatment -> beat sheet 3 hồi -> bản đồ retention | - | story |
| 4 | screenplay | NÂNG | Fountain -> JSON `film_screenplay` | - | story |
| 5 | bible | MỚI | character/world/look bible, khóa bộ ảnh danh tính (gate duyệt) | APIMART GPT Image | bible |
| 6 | shotlist | NÂNG | 5 khía cạnh + độ khó + trục 180° + ref; storyboard nháp | APIMART GPT Image | board |
| 7 | previs | MỚI | Duyệt dàn cảnh, camera path và nhịp tạm bằng animatic | Blender | previs |
| 8 | voice | MỚI | Thu thoại, dùng word timestamps cập nhật animatic và khóa timing trước keyframes/shoot | ElevenLabs TTS | voice |
| 9 | keyframes | MỚI | khung đầu/cuối từ bible, QC continuity trên ảnh tĩnh | APIMART GPT Image | frames |
| 10 | shoot | NÂNG | I2V từ keyframe, ghim khung đầu/cuối, reference-to-video, nhiều take, lip-sync | Dreamina (2.0 Fast) | shoot |
| 11 | dailies | MỚI | `visual_qa` + `face_tracker`, chọn take, sinh lại take lỗi | - | shoot |
| 12 | cut | NÂNG | assembly -> rough -> fine; J/L cut, match cut, đường cong nhịp | - | cut |
| 13 | sound | MỚI | SFX theo cue sheet, score theo sequence, mix (ducking, loudness) | ElevenLabs SFX + Music | sound |
| 14 | finish | MỚI | khớp màu + LUT từ look bible, upscale, face restore, grain, title | tools/enhancement | finish |
| 15 | compose | CÓ | Dùng runtime cinematic đã duyệt để render bản dựng hoàn thiện | - | finish phụ trách bàn giao, core khai báo manifest |
| 16 | qc | NÂNG | final_review + QC continuity + QC retention | - | finish |
| 17 | deliver | NÂNG | publish + thumbnail + trailer cut-down + lồng tiếng đa ngữ (localization-dub) | APIMART GPT Image | finish |

| Bàn giao | Dữ liệu và điều kiện nhận | Chủ trách nhiệm |
|---|---|---|
| research → pitch → story | Pitch đọc research_brief, trình các runtime khả dụng cùng ngân sách, sample và chuẩn bản giao. Lưu film_pitch và decision_log; chỉ tiếp tục sau khi người dùng duyệt. Khai báo gate trực tiếp trên pitch vì quy tắc đặc thù của proposal không tự áp dụng khi đổi tên stage. | story soạn, core khai báo gate |
| dailies → cut → sound/finish | Cut dùng take đã chọn để xuất edit_decisions có render_runtime đã duyệt, thứ tự shot và in/out. Sound bàn giao bản mix theo đúng phiên bản dựng. Finish đối chiếu timing, tài sản đã xử lý màu/VFX và bản mix trước khi chuyển compose. | shoot, cut, sound, finish theo thứ tự |
| compose → qc → deliver | Compose đọc edit_decisions và media hoàn thiện, xuất master cùng render_report. QC đọc đúng master, ghi hoặc hoàn tất final_review cho đúng phiên bản. Deliver chỉ nhận master đã duyệt kèm hai artifact trên. | finish nghiệm thu điểm nối và bản giao |

### 4.4 Xử lý mọi độ khó cảnh quay

| Cấp | Loại cảnh | Chiến lược |
|---|---|---|
| D1 | Đối thoại tĩnh, cận mặt | Keyframe từ bible -> I2V ngắn, lip-sync theo thoại đã thu |
| D2 | Di chuyển đơn giản | Ghim khung đầu và cuối, giữ hướng màn hình theo trục 180° |
| D3 | Máy phức tạp (dolly, crane, tracking) | Camera path từ previs làm tham chiếu chuyển động, tách thành shot ngắn hơn |
| D4 | Hành động, nhiều nhân vật tương tác | Mỗi shot một hành động chính, nhiều take, ghép bằng match cut |
| D5 | Đại cảnh VFX, đám đông | Tách lớp: nền Blender/ảnh tĩnh + nhân vật sinh riêng + `green_screen_composite` |
| T | Chuyển cảnh điện ảnh | Khung cuối shot A = khung đầu shot B; match cut theo hình/chuyển động |

Chính sách model: mọi take chạy `seedance-2.0-fast`. Nâng model cho hero shot chỉ khi người dùng duyệt. Mặc định upscale take đã duyệt khi cần bản giao độ phân giải cao hơn. Render lại có tính phí cần người dùng duyệt.

### 4.5 Luật nhịp, retention và màu (kiểm tra được)

- `story` phải xuất bản đồ retention gồm: cold open có hook trong vài giây đầu, lời hứa thể loại sớm, điểm leo thang đều đặn, đảo chiều giữa phim, tuyệt vọng trước cao trào, stinger.
- `cut` kiểm tra độ dài shot trung bình theo thể loại, giới hạn đoạn chết, và đường cong năng lượng khớp bản đồ retention.
- `finish` khóa palette theo look bible, bảo vệ tông da khi khớp màu.
- `sound` chuẩn hóa loudness theo nền tảng phát hành.

### 4.6 Quy ước Fountain [A3]

| Thành phần Fountain | Dùng cho |
|---|---|
| `# ACT`, `## SEQUENCE` | Phân cấp chạy pipeline theo sequence |
| Scene heading + `#12#` | ID cảnh ổn định, liên kết shot list |
| `= synopsis` | Beat và hook retention |
| Character cue + `(V.O.)`, `(O.S.)` | Chọn giọng; V.O./O.S. không cần lip-sync |
| Parenthetical | Chỉ dẫn diễn xuất cho TTS |
| Dual dialogue `^` | Thoại chồng, mix riêng |
| Action | Nguồn mô tả Subject/Motion/Scene cho shot list |
| `[[ ]]` | Metadata máy đọc (vd `[[char: linh_v1]]`) |
| `/* */` | Cảnh bị cắt, giữ để tham khảo |

Quy ước bắt buộc:
- Tiếng Việt: scene heading ép bằng dấu chấm đầu dòng (`.NỘI. QUÁN CÀ PHÊ - ĐÊM`); tên nhân vật luôn có `@` (`@LINH`).
- Không ghi chỉ dẫn máy quay chi tiết trong kịch bản; góc máy, ống kính và độ khó nằm ở shot list.
- Khán giả toàn cầu: cân nhắc bản master tiếng Anh, dịch ở `deliver`, dùng chung số cảnh.

Thành phần của `feat/story`:
- `tools/fork/screenplay/fountain_parser.py` + tool `fountain_to_screenplay` (spec Fountain 1.1).
- fountain_lint kiểm số cảnh, liên kết nội bộ, synopsis hook và chỉ dẫn máy quay khi nhập Fountain. Stage bible đối chiếu toàn bộ nhân vật trước khi tạo hình. Khi sửa thoại, đối chiếu ID cảnh/shot để đánh dấu thoại, timing và các take phụ thuộc cần tính lại, giữ các shot không bị ảnh hưởng.
- Test round-trip (parse -> xuất -> parse giống hệt), fixture tiếng Việt, test diff (sửa 1 câu thoại -> đúng 1 cảnh bị đánh dấu).

---

## 5. Media providers và kiến trúc adapter

### 5.1 Cấu trúc

```
tools/fork/
  __init__.py
  _common/       env.py (require_env, che key) · http.py (Transport thay thế được)
                 polling.py · download.py · cost.py
  apimart/       client.py · apimart_gpt_image.py        capability image_generation
  elevenlabs/    elevenlabs_sfx.py · elevenlabs_dialogue.py (tùy chọn)
  dreamina/      models.py · dreamina_video.py           capability video_generation
                 backends/cli.py · byteplus.py · apimart.py
config/fork/     dreamina_models.yaml · branches.yaml · gates.yaml
.env.fork.example
```

### 5.2 Vai trò từng provider

| Provider | Vai trò trong pipeline | Cách gọi | Ghi chú |
|---|---|---|---|
| APIMART -> GPT Image | Concept art, character sheet (turnaround, biểu cảm, trang phục), concept bối cảnh, look frame, storyboard nháp, keyframe đầu/cuối, thumbnail | `POST {APIMART_BASE_URL}/images/generations` -> `task_id` -> poll `GET /tasks/{task_id}` | Model từ `APIMART_IMAGE_MODEL`. Ghi trường `cost` của task vào cost tracker. Task lỗi được hoàn tiền (theo tài liệu APIMART, cần xác minh). |
| ElevenLabs | Voice acting / TTS (word timestamps), SFX theo cue sheet, nhạc nền/score | Tái dùng `elevenlabs_tts`, `music_gen`, `elevenlabs_soundtrack`; mới: `elevenlabs_sfx` | Một key `ELEVENLABS_API_KEY`. Endpoint SFX/thoại xác minh trên docs khi code. |
| Dreamina | Sinh video: I2V từ keyframe, ghim khung đầu/cuối, reference-to-video, nhiều take | `dreamina_video` với backend `cli` / `byteplus` / `apimart` | Mặc định `seedance-2.0-fast`; đổi model qua `.env` hoặc input `model`/`model_id`. |

Backend Dreamina:

| Backend | Xác thực | Ghi chú |
|---|---|---|
| `cli` | Phiên đăng nhập Dreamina CLI (không có API key), dùng credit gói Dreamina | Gói "unlimited" không áp dụng qua CLI/MCP. CLI bản cũ được báo dừng bảo trì từ 11/2026; `dreamina -h` là nguồn sự thật. |
| `byteplus` | `BYTEPLUS_ARK_API_KEY` (BytePlus ModelArk) | Có thể tái dùng logic `tools/video/seedance_ark.py` (hỗ trợ base URL và model tùy chỉnh). |
| `apimart` | `APIMART_API_KEY` (dùng chung với ảnh) | `POST /videos/generations` -> poll `/tasks/{id}`. |

Khung minh họa cho `config/fork/dreamina_models.yaml`. Khi triển khai Q-09, chỉ bật mapping đã xác minh với backend tương ứng. Giá trị chưa xác minh để `null`.

```yaml
default: seedance-2.0-fast
models:
  seedance-2.0-fast:
    max_resolution: 720p
    byteplus: dreamina-seedance-2-0-fast-260128
    apimart: doubao-seedance-2.0-fast
    cli: null
  seedance-2.0:
    max_resolution: 1080p
    byteplus: dreamina-seedance-2-0-260128
    apimart: null
    cli: null
  seedance-2.0-mini:
    byteplus: dreamina-seedance-2-0-mini
    apimart: null
    cli: null
  seedance-2.5:
    byteplus: dreamina-seedance-2-5-260628
    apimart: null
    cli: null
```

### 5.3 Nguyên tắc adapter

1. Kế thừa BaseTool, khai báo capability, provider, estimate_cost và dry_run. Dependency theo backend. Với Dreamina CLI, xác minh cách chọn model và phiên CLI khả dụng. Mapping thiếu phải báo lỗi trước submit.
2. Mọi client nhận `transport` (HTTP) hoặc `runner` (subprocess) có thể thay thế để mock.
3. Key đọc qua `tools/fork/_common/env.py`; thiếu key -> lỗi rõ ràng; log/exception chỉ hiện key đã che.
4. Không đổi provider/model âm thầm; lỗi -> dừng, báo, chờ người dùng chọn.
5. Chạy được qua `video_selector`/`image_selector` (đăng ký đúng capability).
6. Khai báo ngân sách sản xuất trong đầu vào dự án. Người dùng duyệt chi phí vượt ngân sách. Theo dõi chi phí theo task đã submit, kể cả khi poll/download lỗi. Dùng lại task để retry download. FORK_LIVE_MAX_USD là trần cho test thật.

---

## 6. Tích hợp, CI và quality gate

### 6.1 Ba workflow do feat/qa triển khai theo Phụ lục B

| Workflow | Kích hoạt | Hành vi |
|---|---|---|
| `fork-sync-upstream.yml` | Cron `0 1 * * *` (08:00 VN) + thủ công | Fetch upstream; push `upstream/main -> main` (chỉ fast-forward); có commit mới -> tạo `sync/upstream-YYYYMMDD`, merge, mở PR vào `develop`; conflict -> mở issue, job đỏ |
| `fork-integration.yml` | Push `feat/**`, lịch và thủ công | Gộp đủ nhánh, chạy test theo baseline chung, chỉ xuất bản khi xanh. Khi lỗi giữ bản xanh gần nhất và báo nhánh lỗi. |
| `fork-ci.yml` | Push `feat/**` + PR vào `develop` | Cài môi trường, chạy `python scripts/fork/gate.py --stage push --ci` (cùng gate như máy local) |

CI và job kiểm thử dùng quyền đọc, checkout không lưu credential. Job xuất bản nightly có quyền ghi riêng. Quyền ghi PR và issue dành cho workflow sync.

### 6.2 Quality gate

- `scripts/fork/gate.py --stage commit|push [--ci]` đọc `config/fork/gates.yaml` và tự nhận nhánh (local: `git branch --show-current`; CI: `GITHUB_HEAD_REF` hoặc `GITHUB_REF_NAME`).
- Nhánh `feat/*`: chạy gate chung + lệnh riêng của nhánh. Nhánh khác (`sync/*`, `bootstrap/*`, `develop`): chạy `tests/contracts` + toàn bộ `tests/`, không kiểm phạm vi.
- Local, PR và nightly chạy toàn bộ test và báo cả kết quả thô. Với ngoại lệ upstream, đối chiếu commit nền, node ID đầy đủ, loại kết quả và chữ ký lỗi hoặc lý do skip đã tái hiện trong baseline.md. Giữ nguyên test, không xfail hay bỏ qua khi chạy. Lỗi/skip mới, khác chữ ký, hoặc baseline chưa duyệt lại trên commit upstream mới đều chặn gate. Test đã xanh lại được ghi nhận là đã hồi phục.
- Hook `.githooks/pre-commit` và `.githooks/pre-push` (sh) gọi gate.py, ưu tiên `.venv/Scripts/python.exe`, sau đó `python`.
- Bật hook một lần cho mọi worktree SAU khi `feat/qa` đã vào `develop`: `git -C D:\Projects\OpenMontage config core.hooksPath .githooks` (đường dẫn tương đối được tính theo gốc từng worktree).
- `scripts/fork/check_branch_scope.py` có hai nhiệm vụ:
  - File thay đổi phải khớp phạm vi trong `branches.yaml` + phạm vi chung.
  - File đã tồn tại trên `origin/main` (file upstream) mà bị sửa thì phải được khai báo trong `docs/fork/patches/<nhánh>.md`.
  - Commit kiểm phần staged. Push/PR kiểm diff từ merge-base với origin/develop đến head thực của nhánh đối với cả phạm vi lẫn secret. CI lấy head SHA của PR để kiểm diff và chạy test trên kết quả merge thử. Người dùng fetch origin trước gate push local.
- Secret scanner dùng đúng tập thay đổi của từng mốc:
  - Chặn mọi `.env*` trừ `.env.example` và `.env.fork.example`.
  - Chặn các dòng có dạng `KEY/SECRET/TOKEN = <giá trị dài>` và tiền tố key phổ biến.
- Chi tiết lệnh, định nghĩa pass 100%, luật mock và `.env`: xem `AGENTS.md`.

---

## 7. Quyết định đã duyệt và điều kiện nghiệm thu

| Mục | Quyết định và mốc kiểm chứng |
|---|---|
| Q-01 | Mỗi nhánh stage sở hữu skill của mình. |
| Q-02 | develop tích hợp qua PR. integration/nightly dùng để thử ghép các nhánh. |
| Q-03 | Đợt 0 chỉ dùng A. Sau đó Codex có thể dùng B khi môi trường cho phép và người dùng bật cho đúng worktree. Claude luôn dùng A. |
| Q-04 | Tool ở tools/fork/<package>/. Core T1 phải chứng minh registry tìm được một tool cụ thể trong package lồng nhau. |
| Q-05 | Schema ở schemas/artifacts/film_*.schema.json. |
| Q-06 | Ghi patch vào docs/fork/patches/<nhánh>.md. |
| Q-07 | Theo ma trận mục 3, core sở hữu E2E và mẫu env, qa sở hữu validate_models.py, story sở hữu screenplay. Người dùng quản lý SPEC, baseline và HANDOFF. Mỗi nhánh sở hữu test và fixture tương ứng. |
| Q-08 | Nghiệm thu Codex trên worktree mới qua việc xác định đúng nhánh, phạm vi, bàn giao và quyền push. Thực hiện lại với Claude tại mốc nghiệm thu riêng. |
| Q-09 | Trước Đợt 1 xác minh backend và model Dreamina thực dùng được. CLI là lựa chọn mặc định dự kiến. |
| Q-10 | Xác minh ID GPT Image trên APIMART trước Đợt 1. |
| Q-11 | Xác minh model, voice và giao diện ElevenLabs cần dùng trước Đợt 1. |
| Q-12 | Trước Đợt 3 nghiệm thu quy trình upscale take đã duyệt. Render lại có tính phí cần duyệt riêng. |
| Q-13 | Chọn công cụ lip-sync trước Đợt 2. |
| Q-14 | Chốt ngưỡng nhịp theo thể loại và loudness theo nền tảng trước Đợt 4. |
| Q-15 | Local, PR và nightly dùng cùng baseline theo mục 6.2. |
| Q-16 | Dùng requirements-dev.txt và python -m pytest. Với UI, cài dependency theo lockfile rồi chạy lint, test và build trên môi trường sạch. |
| Q-17 | Trong Backlot, mở dự án thử, kiểm đúng hai cảnh, trạng thái duyệt, take đã chọn và kết quả render. Khi thêm stage sản xuất, kiểm cả danh sách stage từ manifest. |
| Q-18 | Thử trên worktree Windows đích, gồm đọc luật, chạy test và ghi metadata cần cho commit. |
| Q-19 | Bootstrap trước feature. Bật hook và required check theo trình tự mục 8. |
| Q-20 | Giữ ba đường dẫn ở D-28. Từ Mentor, đưa SPEC.md vào docs/fork/, đổi env.fork.example thành .env.fork.example ở gốc repo, đưa template vào OpenMontage-local/templates và script quản trị vào OpenMontage-local. |

---

## 8. Lộ trình triển khai Đợt 0 (nền móng)

Mục tiêu: dựng `feat/qa` (hàng rào kiểm thử) và `feat/core` (nền adapter). Không cần API key.

| Bước | Ai làm | Việc | Tham chiếu |
|---|---|---|---|
| 1 | Người dùng | Áp dụng các quyết định đã duyệt ở mục 7 vào cấu hình bootstrap | Mục 7 |
| 2 | Người dùng | Cài máy, cấu hình remote, tạo `develop`, ruleset `develop` chỉ bật "bắt buộc PR" | Mục 2.2, 2.3, 2.5 |
| 3 | Người dùng | Dựng thư mục chuẩn + worktree `develop`, đo baseline test | Mục 2.6; lệnh bên dưới |
| 4 | Người dùng | PR khởi tạo `bootstrap/fork-spec` -> `develop`; merge xong mới tạo `feat/*` | Lệnh bên dưới; mục 2.2 |
| 5 | Người dùng | Tạo worktree `qa`, `core`; `check-setup.ps1` phải xanh | Mục 2.6 |
| 6 | Agent `feat/qa` | T1 `branches.yaml`/`gates.yaml`/conftest -> T2 scope guard + secret scan -> T3 `gate.py` + hook + `validate_models.py` -> T4 ba workflow | Mục 3, 6, Phụ lục B |
| 7 | Agent `feat/core` (song song) | T1 nền adapter và registry → T2 checkpoint, tiến độ cảnh, task và CostTracker → T3 chạy bài E2E hai cảnh, render và kiểm Backlot. QA kiểm các ca đạt/lỗi của hợp đồng và nối gate sau khi bài E2E vào develop. | Mục 4.2.1, 5.3 |
| 8 | Người dùng | Sau khi qa vào develop, cập nhật các worktree rồi bật hook. Chạy PR thử, xác nhận đúng check xanh trước khi đặt required. Cấu hình quyền sync riêng và chạy thử sync. | Mục 6 |

Bước 3, đo baseline:

```powershell
cd D:\Projects\OpenMontage-wt\develop
.\.venv\Scripts\Activate.ps1
python -m pytest tests -q 2>&1 | Tee-Object D:\Projects\OpenMontage-local\baseline.txt
```

Ghi commit upstream, lệnh và kết quả vào docs/fork/baseline.md kể cả khi sạch. Nếu có lỗi, ghi test và chữ ký lỗi đã duyệt. Tạo docs/fork/HANDOFF.md với trạng thái bàn giao.

Bước 4, PR khởi tạo (trong worktree `develop`):

```powershell
cd D:\Projects\OpenMontage-wt\develop
git switch -c bootstrap/fork-spec
# Copy vào đúng vị trí: AGENTS.md (ghi đè), .env.fork.example, docs\fork\SPEC.md
git diff AGENTS.md            # chỉ được thấy dòng THÊM ở cuối; 9 dòng upstream giữ nguyên
New-Item -ItemType Directory -Force docs\fork\patches | Out-Null
Set-Content -Encoding ASCII docs\fork\patches\core.md "- AGENTS.md: append FORK:BEGIN/END block at end of file (bootstrap)"
git add AGENTS.md .env.fork.example docs/fork/SPEC.md docs/fork/patches/core.md docs/fork/baseline.md docs/fork/HANDOFF.md
git diff --cached --check
if ($LASTEXITCODE -ne 0) { throw "Bootstrap diff check failed" }
python -m pytest tests/contracts -q
if ($LASTEXITCODE -ne 0) { throw "Review contract test result against approved baseline before committing" }
# Người dùng kiểm tra phạm vi và secret trong diff staged trước commit bootstrap.
git commit -m "bootstrap: fork spec, AGENTS addendum, env example"
git push -u origin bootstrap/fork-spec
gh pr create --base develop --title "Bootstrap fork spec"
git switch develop
```

Merge PR bằng merge commit, `git -C D:\Projects\OpenMontage-wt\develop pull --ff-only`, rồi tạo các nhánh `feat/*` (mục 2.2).

Tiêu chí hoàn thành Đợt 0:
- Worktree mới nhận đúng luật. Khi gate và CI đã có, một thay đổi hợp lệ đi qua, file ngoài phạm vi bị chặn và CI chặn commit chứa secret giả dù index sạch.
- `fork-sync-upstream` tạo được PR hoặc báo "Không có gì mới".
- `integration/nightly` xanh.
- `tools/fork/_common` có `FakeTransport`, `FakeRunner`.
- Chạy trên thư mục dự án tạm một sequence có hai cảnh A/B, mỗi cảnh một shot, media tổng hợp, provider giả và runtime FFmpeg đã chọn. Thiếu screenplay hoặc sai schema phải bị chặn; bản đúng đi qua được. Sau khi duyệt hai cảnh, sửa thoại A rồi resume: dữ liệu phụ thuộc của A được tính lại, B giữ nguyên take và dấu duyệt.
- Mô phỏng dừng sau submit, khởi động lại rồi poll/download thành công. Đếm đúng một lần submit và một entry ngân sách cho take đó; thử backend/model đã duyệt không khả dụng thì số lần submit bằng 0.
- Render ra tệp xem được có hình và tiếng, kiểm thời lượng theo timeline bằng ffprobe. Mở Backlot nghiệm thu Q-17. Lưu kết quả trong báo cáo E2E trước khi mở Đợt 1; không cần key thật cho mốc này.

Sau đó chốt Q-09, Q-10, Q-11, điền key vào `D:\Projects\OpenMontage-local\shared.env` và mở Đợt 1 (`feat/apimart`, `feat/eleven`, `feat/dreamina`).

---

## 9. Nhật ký thay đổi

| Phiên bản | Ngày | Thay đổi |
|---|---|---|
| 1.0 | 2026-12-11 | Bản hợp nhất đầu tiên từ [A1], [A2], [A3] |
| 1.1 | 2026-12-11 | Chuẩn hóa đường dẫn `D:\Projects\OpenMontage`; thêm D-28 đến D-31; sửa thứ tự tạo nhánh và bật hàng rào; gán chủ file còn thiếu; gate cho nhánh không phải `feat/*`; baseline; thêm mục 8 (Đợt 0); bỏ emoji và ký tự đặc biệt trong workflow |
| 1.2 | 2026-12-11 | Thêm Claude Code (D-32): `CLAUDE.local.md` mỗi worktree, settings chặn ở cấp người dùng, `docs/fork/HANDOFF.md` |

---

## Phụ lục A: Biến môi trường

Xem `.env.fork.example` ở gốc repo. Key thật nằm trong `D:\Projects\OpenMontage-local\shared.env` và được copy thành `.env` của từng worktree. `SYNC_TOKEN` là secret GitHub Actions, không đặt trong `.env`.
`OPENMONTAGE_ALLOW_NETWORK` không bao giờ đặt trong `.env`; chỉ người dùng đặt tạm trong phiên chạy test `live_api`.

## Phụ lục B: Hợp đồng triển khai workflow

Các workflow do feat/qa hiện thực. Mọi job kiểm thử trên runner sạch cài Python và các dependency theo Q-16, Node theo .node-version và FFmpeg nếu gate cần. Với UI, cài dependency theo lockfile trước lint, test và build.

- **fork-sync-upstream.yml** chạy thủ công hoặc theo lịch 01:00 UTC. Fetch upstream, chỉ fast-forward main. Nếu develop đã có thay đổi upstream thì kết thúc thành công. Khi cần sync, nhận diện nhánh và PR đang mở trước khi tạo mới để chạy lại cùng ngày an toàn. Merge conflict phải báo issue và job đỏ. Token sync chỉ dùng trong workflow này.
- **fork-integration.yml** chạy khi push feat/**, theo lịch 19:00 UTC hoặc thủ công. Trên job quyền đọc, checkout không lưu credential, gộp develop với đúng head của từng nhánh và ghi kết quả từng nhánh. Chạy test trên kết quả gộp với chính sách baseline chung. Job xuất bản riêng chỉ chạy sau khi mọi lần gộp và test thành công, ghi đúng kết quả đã kiểm sang integration/nightly. Job này không chạy mã feature. Khi có lỗi giữ nguyên bản xanh gần nhất.
- **fork-ci.yml** chạy khi push feat/** và khi mở hoặc cập nhật PR vào develop. Job dùng quyền đọc, checkout không lưu credential, lấy đủ lịch sử cho merge-base. Gate push --ci kiểm scope và secret theo mục 6.2, sau đó chạy test trên checkout tích hợp của PR hoặc commit được push. Với nhánh ngoài feat/* áp dụng bộ test ở mục 6.2. Nghiệm thu trên PR thử trước khi bật required check.
