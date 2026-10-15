# 从截图提取设计规范

`extract-app-design-system` 是供 Codex 使用的 Skill：从一张或多张 App 截图提取有来源证据的设计规范草稿，供设计师审阅，也供编码 agent 使用。

![从 App 截图提取设计规范：将界面中的颜色、圆角与组件整理成 DESIGN.md 和可视化预览](docs/images/screenshot-to-design-system.png)

提供截图文件或本地截图目录即可开始。Skill 识别界面中的颜色、文字层级、间距、圆角、组件及可见状态，生成设计文档、结构化 token、CSS 与可视化预览。输出默认是 `draft`，缺少证据的信息保持未知。

## 安装与依赖

在目标项目根目录运行：

```bash
git clone https://github.com/jieqinghua/extract-app-design-system.git \
  .agents/skills/extract-app-design-system
python3 -m pip install -r .agents/skills/extract-app-design-system/requirements.txt
```

- Python 3.9+；像素测量与测试依赖 Pillow、NumPy。
- macOS 与 Apple Vision：用于可选的本地 OCR。
- Node.js 18+：用于可选校准和基准截图生成。校准脚本所需依赖通过 Skill 目录下的 `npm install` 安装，使用 Playwright 时还需准备对应浏览器。默认测量流程不依赖这些 Node 脚本。

## 使用

在 Codex 中提供截图并调用 Skill，例如：

```text
使用 extract-app-design-system，从 ./screenshots 里的 App 截图提取设计规范。
生成到 ./design-system，保留来源证据与不确定项，并打开预览供我审阅。
```

可附加 `context.md`，但无需预先填写 App 名称、平台、设备比例或主题。不同 App、平台、主题或版本的截图应明确区分。

这是由 agent 执行的工作流：辅助脚本负责测量、归一化、导出和验证，没有独立完成全部截图理解的一键 CLI。

## 主要能力

- **来源与区域分类**：记录尺寸、哈希、重复项，区分 App 界面、系统栏、设备框、水印和内容图片。
- **按图换算逻辑点**：新包采用 schema `0.5` 与 `pt`，逐图检测源像素与逻辑点的比例，不再统一缩放到 390px。比例无法确定时请求设备信息，支持手动覆盖。
- **像素测量**：用角部面积估计圆角，测量容器内边距与块间距；文字测量推断字号、字重、颜色，多行文字还可推断行高。
- **数值归一化**：在测量不确定区间内整理数值，合并颜色噪声及符合规则的跨截图轻微偏差，保留偏差记录；不同状态和变体保持独立，未解决的差异记录为冲突。
- **排版层级**：从文字测量结果构建字号与字重层级，一个层级可关联多种文字角色。
- **证据关联组件**：只描述可见结构、选中态与变体；证据不足时展示来源实例。
- **统一导出**：以 JSON 为唯一结构化来源，生成文档、CSS、证据清单与中文优先的中英双语预览，并检查一致性。

## 产物

```text
design-system/
├── DESIGN.md                 # 面向设计师与编码 agent 的规范
├── design-tokens.json        # token、观察记录、测量值与证据引用
├── design-tokens.css         # CSS 自定义属性
├── design-preview.html       # 可视化审阅页面
├── design-preview-assets/    # 来源截图资源
├── extraction-evidence.md    # 证据与测量记录
├── design-overrides.md       # 用户修正记录，保留已有内容
└── source-manifest.json      # 来源清单与哈希
```

## 工作流程

1. 清点图片，识别重复项与需排除的区域。
2. 建立观察记录，逐图确认比例并测量。
3. 归一化数值，建立 token、排版层级与组件，记录偏差和冲突。
4. 从 JSON 生成文档、CSS、证据清单与预览，运行验证器。
5. 在浏览器审阅预览；用户明确确认且高影响冲突解决后，才执行最终验证。

已有完整 token 模型时，可以在 Skill 根目录运行以下命令重建输出：

```bash
python3 scripts/render_design_md.py /path/to/design-system/design-tokens.json --output /path/to/design-system/DESIGN.md
python3 scripts/render_css.py /path/to/design-system/design-tokens.json --output /path/to/design-system/design-tokens.css
python3 scripts/render_evidence.py /path/to/design-system/design-tokens.json --output /path/to/design-system/extraction-evidence.md
python3 scripts/render_preview.py /path/to/design-system/design-tokens.json --source-dir /path/to/screenshots --output /path/to/design-system/design-preview.html
python3 scripts/validate_package.py /path/to/design-system
```

测量命令、参数和数据约束见 [SKILL.md](SKILL.md)、[测量规则](references/measurement-rules.md) 与 [数据结构](references/output-schema.md)。旧 schema `0.4` 保持可读，新包使用 `0.5`。

## 隐私与准确性边界

- 默认本地测量；本次交互获得明确同意前，不向云端视觉模型发送图片。
- 每个 token 或组件必须有截图证据，系统栏、水印、内容图片的颜色不成为品牌颜色。
- 字体及文字测量属于推断；字号模型以 Apple 系统字体校准，自定义字体可能产生额外误差。
- 静态截图不能证明隐藏状态、交互行为、响应式规则、无障碍行为或精确 CSS 阴影。
- 静态验证不能替代浏览器审阅；草稿不能自动视为用户确认的正式规范。

## 测试与基准

在 Skill 根目录运行：

```bash
python3 -m unittest discover -s tests -p 'test_*.py' -v
```

本次发布运行了 113 项测试，全部通过。基准提供已知设计规格的合成界面，覆盖单设备、混合设备与刻意加入的数值偏差，用来检验测量与评分规则，不代表所有真实 App 的提取准确率。

生成与评分方法见 [基准说明](tests/benchmark/README.md)，历史结果见 [结果目录](tests/benchmark/results/)。生成基准截图需要 Google Chrome、Node.js 18+ 与 macOS `sips`。测试生成目录 `out/` 不随源码发布。

## 许可证

本项目采用 [MIT 许可证](LICENSE)。使用截图时，请确认来源素材的使用权限。
