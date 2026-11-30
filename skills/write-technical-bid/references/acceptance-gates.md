# 硬件与终验配置

脚本依赖 Python、python-docx、Pillow、numpy、pdfplumber；读取货物清单另需 openpyxl。使用当前文档环境的运行时，不在技能包内保存业务材料或安装项目级私有依赖。配置及报告放本次输出目录。

## 数据配置

`migration.json` 是当轮事实，不随 Skill 发布。必要字段：

- `historical_paths`：实际参考的定稿完整路径；`history_text_files`：这些文件的本次文本提取副本。脚本从定稿上级目录、文件名客户和高频客户表达生成黑名单。
- `target.region`、`target.project_names`、`target.allowed_entities`：本项目地区、全部项目名称与已确认供应商标识；不是任意删除黑名单的豁免开关。
- `goods_records`：完整货物清单逐行对象，原字段名与值原样保存，以 `included` 标识当前包；排除包的名称和编码自动加入黑名单。包含“是否、编码、电压、采购申请、租赁”的字段必须在交付中有响应。
- `hardware_required`；`bom.approved`、`bom.items`、`bom.supply_boundary`、`bom.operating_terminals`、`bom.evidence`、`bom.unresolved`：BOM通过条件是批准、全部必填项有值且未决项为空。机箱、服务器和终端是不同对象，不能互相代填。
- `require_ref_indexes`：默认true，启用后，所有【索引】段必须含有效REF域且书签存在，纯文本显示章节号不算有效交叉引用。
- `warranty_years`：用户确认的唯一年数；`scoring_sections`：必须各有独立索引表的章节完整标题。
- `unverified_performance_patterns`：本项目尚无资源或测试依据的高性能承诺正则；从继承稿与本次门槛的差异提取，正文及表格命中即失败，不能只检查偏差表。
- `require_image_audit`：默认true；`image_policy`：下述图片配置。

用户未确认的硬件能力、零部件或合同条款不能由脚本补造。缺项保留在独立问题单；停止保证值和正式无负偏差声明的生成，其他已获授权工作可以继续。独立证明材料中的历史事实不改写，不从补充文档内的源文件链接推断读取该文件的权限。

## 图片

`image_policy.overview_ids` 按本次文档出现顺序指定 `#001` 等图片编号，默认空，最多1张；不把某个编号固化在 Skill。`figures` 可按编号或原图SHA256覆盖分类或裁剪矩形，分类改变需写 `review_reason`；矩形为原图像素 `[left, top, right, bottom]`。宽高默认 `width_max_cm=14.2`、`height_max_cm=7.4`，`group_heading_level=4`。

检测使用顶部绿色宽条和侧栏分界；找不到可靠分界时按比例裁剪，并在报告中记录fallback，必须查看裁图确认未切掉表单或列。中央弹窗仅保留无菜单的灰底上下文；右抽屉从对话框左缘裁切，保留完整标题及底部操作区；用户的具体裁图要求优先。算法不会从架构和扫描件中凭颜色随意切图，分类不明必须显式核实。颜色/几何检查不是OCR，不能据此宣称所有文字旧名已清除；最终仍检查图片示例文字和功能内容。

图像清单含 `relationship_id`、章节、四类分类、原图及结果哈希、裁剪矩形、检测方式、`residual_menu`、`rendered_width_cm`、`width_deviation`、`pre_image_whitespace_ratio`。裁前状态 `awaiting_render_audit` 不能当通过；实际PDF映射失败、缺测、宽度偏差超过5%、图前空白超过30%或超宽高阈值均退出2。不可仅更新清单哈希绕过图片审计。

## 命令

以下 `python` 是文档运行时解释器；路径按当前项目替换。首次先备份稿件。`run` 只在全部门禁通过后将 candidate 提升为指定输出，失败候选留工作目录供整改。

```text
python scripts/bid_gate.py run working.docx --config migration.json --output accepted.docx --work-dir qa --renderer /absolute/path/render_docx.py --max-attempts 3
```

需要分步定位时：

```text
python scripts/bid_gate.py repair working.docx --output clean.docx --config migration.json --report repair.json
python scripts/bid_images.py clean.docx --output candidate.docx --policy image-policy.json --report images.json --assets-dir figures
python /absolute/path/render_docx.py candidate.docx --output_dir render --emit_pdf --dpi 100
python scripts/bid_gate.py audit candidate.docx --config migration.json --pdf render/candidate.pdf --images images.json --report gate.json
```

退出0仅表示本次已测的门禁通过；退出2为硬失败，包括缺配置、未决BOM、旧名、重复应答、质保不唯一、特殊字段漏项或图片/排版失败。渲染器缺失或崩溃同样失败，不以“环境限制”转换为通过。

自动结构修复只针对有明确机制的表头、连页、幽灵列及冗余分页；超过三轮或语义缺口须保留失败清单，修正内容或向用户核实后重跑，禁止循环降低门槛。标题表格检测、单字表头识别及色带检测属于可解释的自动筛查，既要处理真阳性，也要凭页面证据修正误检，不能直接删规则。提交裁判前仍需逐页查看实际页面。

## 表格与内容硬门禁

折叠列时同步扣减gridBefore/gridAfter，并校平wBefore/wAfter；为0时删除对应占位属性。每行必须满足gridBefore+所有gridSpan+gridAfter等于网格列数，每个单元格tcW须等于所跨gridCol之和，不只检查小于200 twip的列。三线表及复合表头的前几行也检查单字孤行。正文反引号、行首Markdown标题及连字符列表均阻断，转换为正常Word文字或列表。评分索引不得并列保留无REF的旧纯文本对照表。

operating_terminals采用弱化默认满足时，设备结构响应必须写默认满足且不使用机箱替代终端，不列终端型号清单；技术方案不得写成四个终端已供货事实。规范原文要求列保留。

## 系统页面和证明扫描件边界

仅系统页面截图可做去菜单裁剪；总体介绍仅按名单保留，具体功能模块仅留主体用于功能对应。合同、检测报告、制度凭证扫描件严禁裁剪，必须完整呈现，避免客户误解隐瞒信息；document_type属于此三类或证书时，分类为界面即阻断。右抽屉裁切左缘必须等于对话框左缘，不向左保留灰色菜单；中央弹窗允许保留不含菜单的灰底上下文。残留检测同时检查绿色导航和灰色侧栏/右抽屉分割特征。非绿色顶栏界面必须通过image_policy明确分类与裁剪矩形，不能默认判作非界面。

图前空白按同页上一个文字、表格或图片对象底边起算；上一张图片的高度不计为空白。分类、分割、几何检测不冒充OCR，仍须查看裁图。


## 标题、列表与字体门禁

必须在当轮配置提供 `template` 原母版 DOCX 路径，或为 `baseline` / `audit` / `repair` / `run` 传入 `--template`。`audit` 在 formatting 中分开输出 `template_baseline_diff` 和 `added_content`，母版差异错误码统一为 `template_baseline_diff`，详情含 kind 与定位。`run` 在修复前阻断母版差异；带母版的 repair 仅规范新增正文，不修写冻结区。省略母版只保留旧版无基线检查能力，不能用于正式母版继承验收。

基线对比全部固有样式（保留 ID、name 和完整属性）、原编号定义、节属性、原文段落及直接格式、表格属性/网格、固定行单元格及表头标记。新增内容可插入；空白段落为填充位置，空白单元格可填，项目单位/项目名称冒号后的值可追加，明确“…”行表示数据行扩展。固定标题、说明与不可填行不允许改写；复制的母版表格同样继承冻结规则。编辑器 rsid 和书签不属于格式属性，不作为排版差异。母版原段不套新增区字体/缩进要求；表格与图片使用各自版式，新增正文按 profile 校验有效继承字体、字号及段距。

只读命令（不需要 PDF，不代表整本终验）：

```sh
python3 scripts/bid_gate.py baseline candidate.docx --template template.docx --config migration.json --report baseline.json
```

不传 config 时只检查母版基线；传 config 时同时检查新增正文。完整终验仍须 `audit --template template.docx` 加 PDF、图片清单及独立裁判。检查不会为取得绿灯自动改写母版或扩展豁免。

仓库一键回归（仓库根目录；Python 环境先安装 `tests/requirements.txt`，另需 Node）：

```sh
bash scripts/check-bid-template.sh
# 指定 Python 环境并追加只读实稿冒烟：
BID_CHECK_PYTHON=/path/to/venv/bin/python bash scripts/check-bid-template.sh candidate.docx --template template.docx --config migration.json --report /tmp/baseline.json
```

当轮 `formatting` 必填，缺失即停止 run 预检。由目标框架实际使用的段落直接格式核定 `font`、`size_half_points` 及 `spacing`（before、after、line、lineRule）；不要只读 Normal 样式默认值。`required_headings` 为本轮应独立成章的精确标题与 level，项目标题仅存本次配置。`max_list_items` 默认50，超过阈值须拆分真实分组，不能按输出值抬高阈值。

`bid_format.normalize(document, profile, template=原母版路径)` 在最终保存前执行，`repair --config` 同样调用。仅对新增正文与标题统一 rFonts 四个槽位、sz/szCs 和 spacing；母版固有样式、编号和段落冻结；保留应答颜色、高亮、下划线、书签与 REF 域。表格和图片保留各自版式，不能为了正文一致将表内小字或图片单倍行距改坏。独立章节精确匹配后赋予对应 Heading，不按“加粗”猜测所有段落的语义。

标题按 w:name（heading 1–9，大小写不敏感）及 outlineLvl 识别，数字 styleId 同样合法，禁止重命名原 styleId 或改写其引用。存在母版时保留其大纲、字体、行距、编号及直接格式；新增标题使用实际样式绑定，不能强制套 HeadingN。新 abstractNum 必须有唯一八位十六进制 nsid，避免 Word 将迁入的编号定义合并；按 OOXML 属性顺序保存。多级章节使用 hybridMultilevel，省略显式 lvlRestart，采用上级标题触发的标准重启；兼容模式中显式重启值可能使中间级别变成空编号，heading_restart_compatibility 将其阻断。各节一级列表及每个上级条目下的子列表分别分配 numId 和 startOverride=1，同组允许穿插说明、表格或图片，不与下一节继续滚号。

硬失败包括 missing_format_profile、heading_numbering_binding、missing_independent_heading、multiple_chapter_number_instances、numbering_identity_missing/collision、list_cross_section_continuation、list_restart_missing、list_ordinal_overflow、font_size_drift 和 paragraph_spacing_drift。修复后重跑全部内容、图片与渲染门禁，刷新 REF 缓存；不得把章节号改成手写文字规避绑定检查。

最终另以 Microsoft Word 打开交付副本：导航窗格逐级显示真实章节号，新增独立章节可导航；抽查相邻章节及跨页小列表从1/a重起、同组增删后顺延；刷新交叉引用后章节号不能为0或报错。Word 与其他渲染器不一致时按 Word 实际结果继续修复，记录两者的页数和检查范围，不把 XML 合规等同于 Word 显示正确。


普通叙述正文统一首行缩进2字符。迁入补充材料后逐段清洗 w:ind：写入 firstLineChars=200，并按本段字号写入2字符对应的 firstLine twip 兼容值，清除 hanging/hangingChars；不得用行首空格、全角空格或 Tab 模拟缩进。`bid_format.normalize_body_indents` 可在已验收稿上单独修复缩进，保留已核验的编号定义与图片，完整 normalize 也会调用它。`bid_gate.py audit` 将缺失、悬挂冲突、兼容值不一致或手打空白判为 body_first_line_indent_drift 并阻断终验。范围为正文中的普通叙述段；Heading、自动列表、规范原条款编号、居中/右对齐图表题、图片段、表格单元格和模板项目信息栏分别遵循自身版式，不套用正文缩进。修复后重新做全量渲染及图片布局审计，不能只核对用户指出的一节。
