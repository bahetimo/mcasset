# diff 工作区范围改用 state.json 记录的检出范围

- 编号：S-15
- 状态：Active
- 提出：2026-12-17
- 关联：FR-07、D-18、`contract/commands/diff.md` 的「比较范围与文件集合」「工作区范围推断」「范围提示」、`contract/data-model.md` 的「工作区状态」、`src/mcasset/app/diff.py`、`src/mcasset/workspace/ranges.py`、S-14

## 已知事实

- 工作区模式未显式给出 `--only` / `--exclude` 时，`app/diff.py` 调 `ranges.infer_subpackages(state.files)` 推断一级子包与顶层文件，并只用 `clip_target` 裁剪目标清单；状态记录与磁盘不裁剪。显式范围则同时裁剪目标、状态与磁盘，并对未命中前缀输出警告。
- 推断只到一级子包：`--only textures/block` 会被放大为 `textures`；`--exclude` 无法还原；状态记录为空时退回「按全量目标比较」并提示「工作区没有文件记录」。
- `status` 一侧已确定在 `state.json` 记录规范化后的 `scope`（`only` / `exclude` 两个列表，随成功检出写入，旧状态缺失为「未记录」，见 S-14 与 `docs/spec/archive/state-scope.md`）；`diff` 本轮不改，仍按推断工作。
- 显式范围路径与推断路径的输出字段不同：前者有范围提示与未命中警告，后者有「目标侧只比较工作区已有范围」或「工作区没有文件记录」提示。
- `app/diff.py` 共 234 行，距单文件 250 行上限只剩 16 行；直接增加分支会超限。
- `diff` 两版本模式不读状态，不受该变化影响；工作区模式读状态的判定顺序（损坏 11、schema 过新 10）不变。

## 当前猜想

- 范围来源应为三级优先：显式 `--only` / `--exclude` → `state.scope` → 旧状态（无 `scope` 字段）回退 `infer_subpackages`。显式参数继续最优先，旧状态不强制迁移。
- 状态中有 `scope` 时，按 `manifest.Scope` 走显式范围已有的三集合裁剪逻辑：目标清单、状态记录、磁盘都按范围过滤。代价是范围外被跳过、被保留的改动文件与用户自建文件会从 diff 结果与工作区提示中消失（与显式 `--only` / `--exclude` 行为一致）；另一种选择是只裁剪目标清单，保留范围外文件可见，但与显式范围语义不一致。
- 从状态读出的范围不再输出未命中警告（用户本次没有输入前缀，检出时已有警告）；全量范围（两个列表都空）不输出范围提示；已存范围的提示文案应与显式的「范围限定生效」区分，例如「按上次检出范围比较」。
- `workspace/ranges.py` 的 `infer_subpackages` / `SubpackageSelection` 只作为旧状态回退保留，`scan_disk` 继续使用。
- 推断分支结果字段（`inferred_ranges`、`covers_all`、`fallback_full`）继续服务旧状态；建议在 `DiffResult` 增加范围来源字段，避免把状态读出的范围混入 `scope_only` / `scope_exclude` 后误显示成「范围限定生效」。
- 核心代码改动不大，可通过把范围选择抽到 `src/mcasset/app/` 下的独立模块避开单文件行数上限；复杂点在契约与验收：`contract/commands/diff.md` 的「工作区范围推断」需改写为旧状态回退，并新增已存范围的说明与提示。

## 待验证

- 决定范围外残留文件的处理：裁剪三个集合（与显式范围一致）还是只裁剪目标清单；决定后写进契约的「比较范围与文件集合」与「准确性边界」。
- 决定已存范围的提示措辞，以及全量范围是否静默。
- 确认旧状态继续回退推断；状态有 `scope` 但当前目标清单/磁盘无任何匹配时，应安静地得到空比较结果，不再触发「工作区没有文件记录」。
- 行为变化清单逐项补测试：全量检出后目标新增子包会报「仅目标版本有」；嵌套 `--only` 精确到子目录；`--exclude` 精确排除且包含目标新增子包；零匹配范围不再退回全量；范围外跳过文件在 diff 中不再出现（若选三集合裁剪）。
- 需要回写：`contract/commands/diff.md`、`docs/decisions.md`（D-18 的前提「状态不记录原始范围」已失效，需新增决策或标注被取代）、`docs/architecture.md` 的工作区模式数据流、`docs/acceptance.md` 的 AC-32 与对应测试、`workspace/ranges.py` 的模块注释。

## 结论

（未解决。`status` 一侧完成后单独立项；当前行为与契约保持推断不变，分析见上。）
