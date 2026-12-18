# 验收台账

> 每条 AC 一行；结论与指针，不复制判据。判据见 `docs/acceptance.md` 的「验收标准」。
> `auto` 行由 release 门禁转发执行；`real` 行只能本地验，记录方法与实测值，门禁只校形状。

| 编号 | 结论 | 类型 | 引用 | 复核提交 | 环境与备注 |
|---|---|---|---|---|---|
| AC-01 | 通过 | real | | 5fa8cd1 | 方法：cfg、list --all、list --json 三方比对；实测：版本 15/15/15，索引 12/12；仅本地：需真实仓库的多实例与多索引；Windows 11 / Python 3.10 / 2026-12-13 |
| AC-02 | 通过 | real | | 5fa8cd1 | 方法：按清单的 from 字段各取 20 条等距样本，逐条与 jar 与 objects 源文件比 SHA-1；实测：40/40 一致；仅本地：需真实 jar 与 objects；Windows 11 / Python 3.10 / 2026-12-13 |
| AC-03 | 通过 | real | | 5fa8cd1 | 方法：同目录增量切换、另一目录直接检出，比路径集合与内容 SHA-1；实测：两份各 9415 条，内容不同 0；仅本地：需两个 600 MB 量级的工作区；Windows 11 / Python 3.10 / 2026-12-13 |
| AC-04 | 通过 | real | | 5fa8cd1 | 方法：执行前后各记仓库全部文件的路径、体积与 mtime；实测：169705 个文件前后一致，变更 0；仅本地：需真实仓库全量快照；Windows 11 / Python 3.10 / 2026-12-13 |
| AC-05 | 通过 | auto | tests/acceptance/test_checkout_acceptance.py::test_unknown_version_lists_candidates | 7cb5157 | Windows 11 / Python 3.10 / 2026-12-13 |
| AC-06 | 通过 | real | | 5fa8cd1 | 方法：全量检出后执行 --only textures，遍历全部产出路径；实测：2272 条全在范围内，范围外残留 0；仅本地：需真实仓库全量检出；Windows 11 / Python 3.10 / 2026-12-13 |
| AC-07 | 通过 | real | | 5fa8cd1 | 方法：读 cfg 输出里每个多实例版本的一致性结论；实测：6 个多实例版本均给出结论且全部一致；仅本地：需真实仓库的同版本多实例；Windows 11 / Python 3.10 / 2026-12-13 |
| AC-08 | 通过 | real | | 5fa8cd1 | 方法：检出与另一版本共用索引的版本，看提示行；实测：3 组共享索引均输出提示；仅本地：需真实仓库的共享索引；Windows 11 / Python 3.10 / 2026-12-13 |
| AC-09 | 通过 | auto | tests/acceptance/test_checkout_acceptance.py::test_repeating_the_same_checkout_writes_nothing | 7cb5157 | Windows 11 / Python 3.10 / 2026-12-13 |
| AC-10 | 通过 | auto | tests/acceptance/test_checkout_acceptance.py::test_non_empty_directory_is_refused | 7cb5157 | Windows 11 / Python 3.10 / 2026-12-13 |
| AC-11 | 通过 | real | | 5fa8cd1 | 方法：把工作区放在足够深的目录里，使最长清单路径超过 260 字符；实测：绝对路径 339 字符检出成功且内容一致；仅本地：深目录构造依赖本机路径长度与卷映射；Windows 11 / Python 3.10 / 2026-12-13 |
| AC-12 | 通过 | auto | tests/acceptance/test_checkout_acceptance.py::test_user_changes_survive_a_switch_until_forced | 7cb5157 | Windows 11 / Python 3.10 / 2026-12-13 |
| AC-13 | 通过 | auto | tests/acceptance/test_checkout_acceptance.py::test_stale_manifest_is_rebuilt | 7cb5157 | Windows 11 / Python 3.10 / 2026-12-13 |
| AC-14 | 通过 | auto | tests/acceptance/test_checkout_acceptance.py::test_argument_errors_use_the_usage_code | 7cb5157 | Windows 11 / Python 3.10 / 2026-12-13 |
| AC-15 | 通过 | auto | tests/acceptance/test_export_acceptance.py::test_export_matches_checkout | 7cb5157 | Windows 11 / Python 3.10 / 2026-12-13 |
| AC-16 | 通过 | real | | 5fa8cd1 | 方法：diff 两个共用索引 1.18 的版本（modpack-A 与 modpack-B）；实测：仅多 1 条、同名不同 73 条、相同 9341 条；仅本地：需真实仓库的这对版本；Windows 11 / Python 3.10 / 2026-12-13 |
| AC-17 | 近似 | real | | 5fa8cd1 | 方法：静态扫 src 的网络相关 import，再在运行期看 stderr 有无连接、超时、代理消息；实测：0 处网络 import，stderr 无相关消息；近似：未真正断网，只证明了无网络调用路径；仅本地：需要可控的断网环境；Windows 11 / Python 3.10 / 2026-12-13 |
| AC-18 | 通过 | real | | 5fa8cd1 | 方法：空目录检出 5 秒后强杀进程，检查 .mcasset 与 state.json，再重跑两次；实测：state.json 不存在，重跑成功，再跑四类计数全 0；仅本地：需 600 MB 量级检出与真实时序；Windows 11 / Python 3.10 / 2026-12-13 |
| AC-19 | 通过 | real | | 5fa8cd1 | 方法：合成仓库放一个 256 MB 单文件，轮询子进程峰值工作集；实测：峰值 10.1 MB（限 128 MB）；仅本地：依赖 Windows 进程计数器；Windows 11 / Python 3.10 / 2026-12-13 |
| AC-20 | 通过 | auto | tests/acceptance/test_paths_version_acceptance.py::test_chinese_and_space_paths_work | 7cb5157 | Windows 11 / Python 3.10 / 2026-12-13 |
| AC-21 | 通过 | real | | 5fa8cd1 | 方法：机械盘上三组计时（首次检出、零差异重复、收窄后切回全量）；实测：45.1 / 1.8 / 42.8 秒，限 60 / 10 / 60；仅本地：需机械盘与真实仓库；Windows 11 / Python 3.10 / 2026-12-13 |
| AC-22 | 通过 | auto | tests/acceptance/test_checkout_acceptance.py::test_adopt_overwrites_same_path_files_only | 7cb5157 | Windows 11 / Python 3.10 / 2026-12-13 |
| AC-23 | 通过 | auto | tests/acceptance/test_checkout_acceptance.py::test_dry_run_writes_nothing | 7cb5157 | Windows 11 / Python 3.10 / 2026-12-13 |
| AC-24 | 通过 | auto | tests/acceptance/test_checkout_acceptance.py::test_rebuild_flag_forces_manifest_rebuild | 7cb5157 | Windows 11 / Python 3.10 / 2026-12-13 |
| AC-25 | 通过 | auto | tests/acceptance/test_paths_version_acceptance.py::test_parent_directory_escapes_are_refused | 7cb5157 | Windows 11 / Python 3.10 / 2026-12-13 |
| AC-26 | 通过 | auto | tests/acceptance/test_export_acceptance.py::test_workspace_export_uses_the_snapshot | 7cb5157 | Windows 11 / Python 3.10 / 2026-12-13 |
| AC-27 | 通过 | auto | tests/acceptance/test_export_acceptance.py::test_workspace_export_reports_changes_and_missing | 7cb5157 | Windows 11 / Python 3.10 / 2026-12-13 |
| AC-28 | 通过 | auto | tests/acceptance/test_export_acceptance.py::test_workspace_export_without_snapshot_is_refused | 7cb5157 | Windows 11 / Python 3.10 / 2026-12-13 |
| AC-29 | 通过 | auto | tests/acceptance/test_export_acceptance.py::test_export_output_collisions_and_unsafe_paths | 7cb5157 | Windows 11 / Python 3.10 / 2026-12-13 |
| AC-30 | 通过 | real | | 5fa8cd1 | 方法：对共用索引但 jar 不同的版本对查询差异；实测：同名不同 73 条，未被同索引短路；仅本地：需真实仓库的这对版本；Windows 11 / Python 3.10 / 2026-12-13 |
| AC-31 | 通过 | auto | tests/acceptance/test_diff_acceptance.py::test_workspace_diff_classifies_and_stays_read_only | c72a38f | Windows 11 / Python 3.10 / 2026-12-13 |
| AC-32 | 通过 | auto | tests/acceptance/test_diff_acceptance.py::test_workspace_diff_infers_the_subpackage | c72a38f | Windows 11 / Python 3.10 / 2026-12-13 |
| AC-33 | 通过 | auto | tests/acceptance/test_diff_acceptance.py::test_cross_1_13_hint_follows_the_diff | c72a38f | Windows 11 / Python 3.10 / 2026-12-13 |
| AC-34 | 通过 | auto | tests/acceptance/test_verify_acceptance.py::test_verify_reports_three_kinds_of_damage_and_stays_read_only | fc2753b | Windows 11 / Python 3.10 / 2026-12-13 |
| AC-35 | 通过 | auto | tests/acceptance/test_verify_acceptance.py::test_verify_total_schema_too_new_is_unreadable,tests/acceptance/test_verify_acceptance.py::test_verify_total_corrupt_cache_is_unreadable,tests/acceptance/test_verify_acceptance.py::test_verify_total_unopenable_jar_is_unreadable,tests/acceptance/test_verify_acceptance.py::test_verify_total_mixed_refs_reports_both,tests/acceptance/test_verify_acceptance.py::test_verify_total_without_cache_exits_zero | fc2753b | Windows 11 / Python 3.10 / 2026-12-13 |
| AC-36 | 通过 | auto | tests/acceptance/test_verify_acceptance.py::test_verify_jar_mtime_drift_is_warning_only,tests/acceptance/test_verify_acceptance.py::test_verify_index_drift_is_warning_only,tests/acceptance/test_verify_acceptance.py::test_verify_missing_index_is_warning_only,tests/acceptance/test_verify_acceptance.py::test_verify_truncates_missing_lists_by_default | fc2753b | Windows 11 / Python 3.10 / 2026-12-13 |
| AC-37 | 通过 | auto | tests/acceptance/test_status_clean_acceptance.py::test_status_counts_only_real_changes | 7cb5157 | Windows 11 / Python 3.10 / 2026-12-13 |
| AC-38 | 通过 | auto | tests/acceptance/test_boundaries_acceptance.py::test_status_boundaries | c72a38f | Windows 11 / Python 3.10 / 2026-12-13 |
| AC-39 | 通过 | auto | tests/acceptance/test_status_clean_acceptance.py::test_clean_removes_resources_and_keeps_user_files,tests/acceptance/test_status_clean_acceptance.py::test_clean_keeps_changed_files_until_forced | 7cb5157 | Windows 11 / Python 3.10 / 2026-12-13 |
| AC-40 | 通过 | auto | tests/acceptance/test_boundaries_acceptance.py::test_clean_boundaries | c72a38f | Windows 11 / Python 3.10 / 2026-12-13 |
| AC-41 | 通过 | auto | tests/acceptance/test_status_clean_acceptance.py::test_clean_dry_run_reports_without_deleting,tests/acceptance/test_boundaries_acceptance.py::test_clean_truncates_and_keeps_a_non_empty_marker | c72a38f | Windows 11 / Python 3.10 / 2026-12-13 |
| AC-42 | 通过 | real | | 5e62fb9 | 方法：合成仓库的工作区预建 assets/minecraft/textures 指向外部空目录的 junction，加 --adopt 检出；把状态记录所在的 block 目录移到外部目录并在原位置建 junction，执行 clean 与 clean --dry-run；把 .mcasset 移到外部目录并在原位置建 junction，执行检出与清理；实测：检出 8、外部新增 0、未创建 .mcasset；清理均 11、外部文件内容与 mtime 不变、外部 state 未改写；仅本地：需本机 junction 与外部目录；Windows 11 / Python 3.10 / 2026-12-13 |
| AC-43 | 通过 | auto | tests/acceptance/test_paths_version_acceptance.py::test_version_is_visible | 7cb5157 | Windows 11 / Python 3.10 / 2026-12-13 |
| AC-44 | 通过 | real | | 5fa8cd1 | 方法：-X utf8=0 且把 --help 重定向到文件，再按 UTF-8 严格解码；实测：可解码、无 BOM、含中文，错误消息同为 UTF-8；仅本地：需真实控制台的代码页 936 与 PyInstaller 产物；Windows 11 / Python 3.10 / 2026-12-13 |
| AC-45 | 通过 | auto | tests/acceptance/test_menu_acceptance.py::test_menu_first_run_configures_and_accepts_launch_dir | 5c6a70c | Windows 11 / Python 3.10 / 2026-12-13 |
| AC-46 | 通过 | auto | tests/acceptance/test_menu_acceptance.py::test_menu_e_switches_workspace_and_restores_launch_dir | 5c6a70c | Windows 11 / Python 3.10 / 2026-12-13 |
| AC-47 | 通过 | auto | tests/acceptance/test_menu_acceptance.py::test_menu_refuses_workspace_equal_to_repo,tests/acceptance/test_menu_acceptance.py::test_menu_refuses_workspace_inside_repo,tests/acceptance/test_menu_acceptance.py::test_menu_refuses_workspace_containing_repo,tests/acceptance/test_menu_acceptance.py::test_menu_does_not_warn_about_program_dir | 5c6a70c | Windows 11 / Python 3.10 / 2026-12-13 |
| AC-48 | 通过 | auto | tests/acceptance/test_menu_acceptance.py::test_menu_validates_fields_in_place_without_running_commands | 5c6a70c | Windows 11 / Python 3.10 / 2026-12-13 |
| AC-49 | 通过 | auto | tests/acceptance/test_menu_acceptance.py::test_menu_retry_reuses_inputs_and_succeeds_with_adopt,tests/acceptance/test_menu_acceptance.py::test_menu_declining_retry_keeps_failure_code | 5c6a70c | Windows 11 / Python 3.10 / 2026-12-13 |
| AC-50 | 通过 | auto | tests/acceptance/test_menu_acceptance.py::test_no_args_with_piped_stdin_prints_help,tests/acceptance/test_menu_acceptance.py::test_menu_pipe_reads_to_end_and_keeps_last_code,tests/acceptance/test_menu_acceptance.py::test_menu_help_does_not_enter_menu | 5c6a70c | Windows 11 / Python 3.10 / 2026-12-13 |
| AC-51 | 通过 | real | | 5e62fb9 | 方法：用独立可执行文件在新建控制台（等效双击）于空目录执行 status，回车关闭；在 cmd 窗口执行同一文件；以空管道执行 --version；实测：新建控制台显示「按回车退出……」并停留，回车后退出码 1；cmd 中无提示且立即返回，退出码 1；管道下 --version 立即输出 mcasset 0.1.1、退出 0；仅本地：需独立可执行文件与真实控制台；Windows 11 / Python 3.10 / 2026-12-13 |
| AC-52 | 通过 | auto | tests/acceptance/test_checkout_acceptance.py::test_checkout_prunes_empty_dirs_and_protects_changes,tests/acceptance/test_checkout_acceptance.py::test_checkout_empty_scope_leaves_only_marker | 6d5928f | Windows 11 / Python 3.10 / 2026-12-14 |
| AC-53 | 通过 | auto | tests/acceptance/test_checkout_acceptance.py::test_legacy_empty_dirs_are_swept_once | 6d5928f | Windows 11 / Python 3.10 / 2026-12-14 |
| AC-54 | 通过 | auto | tests/acceptance/test_checkout_acceptance.py::test_directory_delete_failure_is_partial_failure | 6d5928f | Windows 11 / Python 3.10 / 2026-12-14 |
| AC-55 | 通过 | auto | tests/test_cli_progress.py::test_default_bar_tty_format_and_clear,tests/test_cli_progress.py::test_non_tty_default_bar_is_silent | 57b55ae | Windows 11 / Python 3.10 / 2026-12-16 |
| AC-56 | 通过 | auto | tests/test_cli_progress.py::test_checkout_progress_detail_and_failure,tests/test_cli_progress.py::test_export_progress_detail_repo_and_workspace,tests/test_cli_progress.py::test_clean_progress_detail,tests/test_cli_progress.py::test_verify_progress_detail_single_and_total | 57b55ae | Windows 11 / Python 3.10 / 2026-12-16 |
| AC-57 | 通过 | auto | tests/test_cli_progress.py::test_checkout_progress_detail_and_failure,tests/test_cli_progress.py::test_checkout_failure_clears_default_bar,tests/test_cli_progress.py::test_stderr_failure_does_not_change_result | 57b55ae | Windows 11 / Python 3.10 / 2026-12-16 |
| AC-58 | 通过 | auto | tests/test_cli_progress.py::test_dry_run_and_computation_have_no_progress,tests/test_cli_progress.py::test_verify_progress_detail_single_and_total,tests/test_cli_progress.py::test_progress_flag_help_and_rejection | 57b55ae | Windows 11 / Python 3.10 / 2026-12-16 |
| AC-59 | 通过 | auto | tests/acceptance/test_state_scope_acceptance.py::test_checkout_records_normalized_scope | 86463cb | Windows 11 / Python 3.10 / 2026-12-17 |
| AC-60 | 通过 | auto | tests/acceptance/test_state_scope_acceptance.py::test_status_displays_scope | 86463cb | Windows 11 / Python 3.10 / 2026-12-17 |
| AC-61 | 通过 | auto | tests/acceptance/test_diff_acceptance.py::test_case_only_directory_rename_is_not_a_difference,tests/test_export.py::test_check_output_overlap_case_variant,tests/test_export.py::test_check_output_not_in_state_case_variant,tests/test_export.py::test_check_output_rejects_inside_repo_case_variant,tests/test_export.py::test_check_output_rejects_manifest_cache_case_variant,tests/test_cli_menu.py::test_overlap_text_and_inside_fold_case_variant | d3d2ae2 | Windows 11 / Python 3.10 / 2026-12-18 |
