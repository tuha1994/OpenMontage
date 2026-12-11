# Baseline upstream — Windows

Ngày 11/12/2026. Checkout sạch, Python 3.12.16, Node 22.23.4, FFmpeg, PYTHONUTF8=1 và TEMP/TMP riêng. Test offline.

Lệnh: `python -m pytest tests -q -rs --junitxml=baseline-final.xml`.

Kết quả thô: 1 failed, 2939 passed, 18 skipped, 1 subtests passed in 505.48s (0:08:25).

Ngoại lệ do người dùng duyệt theo commit upstream, node ID, outcome và signature bên dưới. Một skip lúc thu thập dùng đường dẫn module. Kết quả mới hoặc khác chữ ký chặn gate. Khi test đạt trở lại, báo hồi phục.

```json
{
  "commit": "d56b9ab8d55af571f53b13f74257dd8e2929bc74",
  "exceptions": [
    {
      "nodeid": "tests/backlot/test_ui_bug_bash.py",
      "outcome": "skipped",
      "signature": "could not import 'playwright.sync_api': No module named 'playwright'"
    },
    {
      "nodeid": "tests/contracts/test_kling_official_core.py::test_optional_live_doc_snapshot_check",
      "outcome": "skipped",
      "signature": "Set RUN_KLING_DOC_LIVE_CHECK=1 to compare fixture against current Kling docs HTML."
    },
    {
      "nodeid": "tests/contracts/test_phase1_golden.py::TestGoldenScenarioArtifacts::test_golden_file_structure",
      "outcome": "skipped",
      "signature": "Golden scenario file not found"
    },
    {
      "nodeid": "tests/contracts/test_phase2_comparison.py::TestPhase2Comparison::test_baseline_exists",
      "outcome": "skipped",
      "signature": "Test footage not available"
    },
    {
      "nodeid": "tests/contracts/test_phase2_comparison.py::TestPhase2Comparison::test_enhanced_exists",
      "outcome": "skipped",
      "signature": "Test footage not available"
    },
    {
      "nodeid": "tests/contracts/test_phase2_comparison.py::TestPhase2Comparison::test_both_have_valid_duration",
      "outcome": "skipped",
      "signature": "Test footage not available"
    },
    {
      "nodeid": "tests/contracts/test_phase2_comparison.py::TestPhase2Comparison::test_enhancements_were_applied",
      "outcome": "skipped",
      "signature": "Test footage not available"
    },
    {
      "nodeid": "tests/contracts/test_phase2_comparison.py::TestPhase2Comparison::test_report",
      "outcome": "skipped",
      "signature": "Test footage not available"
    },
    {
      "nodeid": "tests/contracts/test_phase2_contracts.py::TestDiagramGenUnit::test_render_box_diagram",
      "outcome": "skipped",
      "signature": "No diagram renderer available"
    },
    {
      "nodeid": "tests/contracts/test_phase2_contracts.py::TestDiagramGenUnit::test_render_mermaid_fallback",
      "outcome": "skipped",
      "signature": "No diagram renderer available"
    },
    {
      "nodeid": "tests/qa/test_09_hyperframes_compose.py::test_hyperframes_scaffold_lint_validate",
      "outcome": "skipped",
      "signature": "HyperFrames QA is opt-in. Set HYPERFRAMES_QA=1 to run scaffold+lint+validate, and HYPERFRAMES_QA_RENDER=1 to additionally run the real render."
    },
    {
      "nodeid": "tests/qa/test_09_hyperframes_compose.py::test_hyperframes_full_render",
      "outcome": "skipped",
      "signature": "HyperFrames QA is opt-in. Set HYPERFRAMES_QA=1 to run scaffold+lint+validate, and HYPERFRAMES_QA_RENDER=1 to additionally run the real render."
    },
    {
      "nodeid": "tests/test_network_guard.py::TestLiveApiMarkerIsSkipped::test_this_should_never_run_by_default",
      "outcome": "skipped",
      "signature": "live API test — costs money; set OPENMONTAGE_ALLOW_NETWORK=1 to run"
    },
    {
      "nodeid": "tests/tools/test_fal_resume_output_format.py::test_checkpoint_only_resume_preserves_media_format[webp]",
      "outcome": "failure",
      "signature": "expected data:image/webp;base64,; received data:image/png;base64,UklGR"
    },
    {
      "nodeid": "tests/tools/test_makefile_run_python_quoting.py::test_ensure_venv_succeeds_when_the_venv_path_contains_spaces",
      "outcome": "skipped",
      "signature": "make is not installed"
    },
    {
      "nodeid": "tests/tools/test_stock_source_adapters.py::test_mixkit_falls_back_to_json_ld_video_objects",
      "outcome": "skipped",
      "signature": "could not import 'bs4': No module named 'bs4'"
    },
    {
      "nodeid": "tests/tools/test_stock_source_adapters.py::test_mixkit_json_ld_keeps_declared_portrait_dimensions[numbers]",
      "outcome": "skipped",
      "signature": "could not import 'bs4': No module named 'bs4'"
    },
    {
      "nodeid": "tests/tools/test_stock_source_adapters.py::test_mixkit_json_ld_keeps_declared_portrait_dimensions[strings]",
      "outcome": "skipped",
      "signature": "could not import 'bs4': No module named 'bs4'"
    },
    {
      "nodeid": "tests/tools/test_stock_source_adapters.py::test_mixkit_json_ld_keeps_declared_portrait_dimensions[quantitative-value]",
      "outcome": "skipped",
      "signature": "could not import 'bs4': No module named 'bs4'"
    }
  ]
}
```
