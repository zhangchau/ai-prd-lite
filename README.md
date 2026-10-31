# ai-prd-lite

面向 AI 产品经理学员辅导的 PRD 生成与审改 Skill。采用七节主干结构，目标篇幅为 3000–4000 字（含表格），约 5–6 页。

## 下载

- 在 [Releases](https://github.com/zhangchau/ai-prd-lite/releases/latest) 下载打包版本。
- 也可以点击仓库页面的 **Code → Download ZIP** 下载最新源码。

## 文件说明

| 文件 | 作用 |
| --- | --- |
| `SKILL.md` | 原则、模式、各节要点和审核清单 |
| `assets/prd-template.md` | AI 产品 PRD 精简模板 |
| `scripts/init_prd_project.py` | 从模板创建新 PRD，不覆盖已有文件 |
| `scripts/validate_prd.py` | 检查七节、字数、图、占位符、形态、Harness 九层和用例覆盖 |

## 使用方法

创建一份新的 PRD：

```bash
python3 scripts/init_prd_project.py "项目名称" --project-type course --output-dir ./output
```

检查已完成的 PRD：

```bash
python3 scripts/validate_prd.py ./output/项目名称_AI产品PRD.md
```

`--project-type` 支持 `real`、`course` 和 `simulation`。

## 运行环境

- Python 3.9 或更高版本
- 不依赖第三方 Python 包
