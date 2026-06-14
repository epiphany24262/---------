# 涨停板事件对股票价格行为的影响：研报复现

本项目复现东方证券《涨停板事件对股票价格行为的影响——因子选股系列研究之七十一》的主要事件研究与因子研究框架。

## 1. 运行环境

默认使用 conda 环境 `QuantEnv`，Notebook kernel 使用 `Python (QuantEnv)`。

```bash
conda activate QuantEnv
jupyter notebook notebooks/01_full_reproduction_standalone.ipynb
```

打开 Notebook 后执行 `Kernel → Restart & Run All`，完整运行约 **25 分钟**。

## 2. 项目概述

- **数据源**：CSMAR（国泰安）学术数据库，通过四川大学授权访问
- **数据覆盖**：4,310 只 A 股（含 330 只退市股），1990-12-19 ~ 2020-12-31
- **Notebook**：38 个可执行 Cell，独立运行，不依赖任何外部 .py 文件
- **自检**：24/24 PASS
- **项目大小**：~641 MB

## 3. 数据文件（`data/raw/`）

### CSMAR 主数据（当前使用）

| 文件 | 大小 | 说明 |
|------|------|------|
| `daily_prices_csmar.parquet` | 529 MB | 日行情（OHLCV + 复权价 + 涨跌停价 + 市值 + 交易状态），4,310 股，11,097,363 行，1990-12-19 ~ 2020-12-31 |
| `stock_info_csmar.parquet` | 165 KB | 股票基础信息（上市日期、申万 72 行业、板块、退市状态），5,854 股 |
| `index_weights_csmar_daily.parquet` | 13 MB | 11 个指数日度权重，4,013,718 行，2010-01-04 ~ 2020-12-31 |
| `index_weights_csmar_monthly.parquet` | 382 KB | 同上月频版，201,101 行 |
| `st_history_csmar.parquet` | 120 KB | ST/PT 历史事件，3,807 条，1998-04-28 ~ 2026-06-08 |
| `no_limit_dates_csmar.parquet` | 66 KB | 无涨跌停限制日期（新股首日、复牌首日等），7,135 条 |
| `trade_calendar.parquet` | 52 KB | 交易日历，8,797 天，1990-12-19 ~ 2026-12-31 |

### 指数成分与辅助校验

| 文件 | 说明 |
|------|------|
| `index_membership_history_index_constitution.parquet` | 免费源 CSI300/500 调入调出历史，来源声明为中证指数公告 |
| `index_membership_monthly_index_constitution.parquet` | 免费源月末历史成分，保留作审计 |
| `index_membership_monthly_hs300_csi500_derived.parquet` | CSMAR CSI800 与免费 HS300 派生的 HS300/CSI500 月末成分 |
| `hs300_current_constituents_download.parquet` / `csi500_current_constituents_download.parquet` | 用户下载当前成分快照，作辅助校验 |
| `hs300_annual_snapshots_download.parquet` | 用户下载 HS300 年度快照，作低频校验 |
| `csmar_import_log.json` | CSMAR 数据导入日志 |

## 4. 使用的本地 Skills

| Skill | 用途 |
|-------|------|
| `pdf` | 解析原研报 PDF |
| `data-analysis` | 数据清洗、质量检查、CSMAR 导入 |
| `quantitative-research` | CBBM 模型、因子构造、事件研究 |
| `quant-factor-screener` | 因子构造与筛选 |
| `brokerage-report` | 券商研报风格审阅 |
| `paper-writing` / `academic-writing` | 研报撰写 |
| `chart-visualization` | 图表生成 |
| `code-review-and-quality` | 代码质量审查 |
| `diagnose` | OOM/超时诊断与修复 |

完整 Skills 使用记录见 `logs/skills_used.md`。

## 5. 文件结构

```
├── README.md
├── CLAUDE.md                        # 项目规范与指令
├── AI_REPRODUCTION.md               # 复现详细规格
├── environment.yml                   # Conda 环境
├── requirements.txt                  # pip 依赖
├── config.yaml                       # 全局参数
│
├── data/raw/                         # 原始数据（CSMAR Parquet）
├── figures/                          # 输出图表（17 张 PNG）
├── tables/                           # 输出表格（43 个 CSV）
├── reports/                          # 中文复现研报与提交版研报（MD/DOCX/PDF）
├── logs/                             # 复现日志、差异说明、审计记录、Skills 记录
├── notebooks/                        # Jupyter Notebook（唯一执行入口）
│   └── 01_full_reproduction_standalone.ipynb
└── scripts/                          # 辅助脚本（Notebook 不依赖）
    ├── run_notebook.py
    ├── audit_downloaded_index_data.py
    ├── audit_reproduction_closeness.py
    ├── import_index_constitution_free.py
    ├── compute_derived_index_factor_rankic.py
    ├── recompute_policy_prepost.py
    └── build_report_outputs.py
```

## 6. 环境依赖

```bash
conda env update -f environment.yml
# 或
pip install -r requirements.txt
```

核心依赖：`pandas numpy matplotlib scipy statsmodels openpyxl pyarrow tqdm`

## 7. 复现口径

| 参数 | 设定 | 说明 |
|------|------|------|
| 涨跌停识别 | CSMAR 交易所官方 `up_limit`/`down_limit` + 未复权 `pre_close` | 不用复权价格 |
| 收益计算 | `close_qfq` 前复权价格 | — |
| 事件定义 | 前一交易日收盘涨停且当日不再收盘涨停 | 触板后开板 |
| 样本过滤 | 事件研究：上市满 3 月、非 ST、10% 涨跌幅限制、事件日 ≤ 2020-07-31；因子回测：月频样本延伸至 2020-10-31 | — |
| CBBM | K=50，事件日前一日流通市值匹配，排除自身/ST/新股 | 等权基准收益 |
| 因子频率 | 月频调仓（月末计算，下月持有） | — |
| REV | 过去 21 个交易日 | 剔除涨停日 → REV1 |
| MOM | t-252 至 t-21 | 剔除涨停日 → MOM1 |
| 行业中性化 | 扩展审计采用板块代理变量 + 市值控制 | 历史申万行业数据未完整接入 |
| 指数成分 | CSMAR CSI800 + 免费历史 HS300 派生 HS300/CSI500 | 历史成分，无当前成分回填 |

## 8. 核心结果

| 指标 | CSMAR 复现值 | 原研报 | 方向 |
|------|-------------|--------|------|
| 涨停开板 5 日 CBBM CAAR | **-1.256%** | -1.33% | ✅ 一致 |
| 政策前虚拟 10% 5 日 CAAR | -0.299% | -0.42% | ✅ 更接近原研报 |
| 政策后开板 5 日 CAAR | -1.226% | -1.10% | ✅ 一致 |
| 跌停开板 5 日 CAAR | 0.417% | 0.12% | ✅ 方向一致 |
| REV0 → REV1 全市场 RankIC | -5.65% → -0.34% | — | ✅ 反转减弱 |
| MOM0 → MOM1 全市场 RankIC | -1.02% → +2.91% | — | ✅ 动量增强 |
| 沪深300 MOM1 RankIC | +7.67% | +8.03% | ✅ 高度接近 |

### 三大核心结论

1. ✅ 涨停开板事件后存在持续显著负向异常收益（5 日 CAAR = -1.256%）
2. ✅ 真实涨停板相比虚拟触及 10% 导致更强的过度反应
3. ✅ 剔除涨停日收益后，反转因子(REV)减弱、动量因子(MOM)增强

详见 `tables/table_original_vs_reproduction.csv`、`reports/reproduction_report.md` 和提交版 `reports/final_reproduction_report.md`。提交前文件选择见 `reports/submission_checklist.md`。

## 9. 已知限制

1. **指数口径**：CSMAR 缺少 CSI_300/CSI_500 独立权重，当前用免费历史 HS300 与 CSMAR CSI800 交集确定沪深300，并以 CSI800 差集派生中证500。少数月份存在 299/301 边界差异。
2. **ST 历史**：CSMAR ST 事件从 1998-04-28 开始，此前 ST 状态依赖股票名称推断。
3. **本地下载 HS300/ZZ500**：当前快照和年度快照已用于辅助校验，但不作为主历史成分表。

## 10. 迭代历史

| 轮次 | 日期 | 内容 | Gate |
|------|------|------|------|
| Round 1 | 2026-06-02 | 早期免费行情数据 + 基础 Notebook | ✅ 运行通过 |
| Round 2 | 2026-06-03 AM | 口径修正 + 交易所信息 | ✅ 数值偏差 < 3% |
| Round 3 | 2026-06-03 PM | 早期行情 + 历史指数成分 | ✅ 结论方向一致 |
| **Round 4** | **2026-06-04** | **CSMAR 全量切换 + 派生指数成分补齐** | **✅ 24/24 PASS** |

完整迭代记录见 `logs/reproduction_log.md` 和 `logs/skills_used.md`。
