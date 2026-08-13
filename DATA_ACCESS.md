# DATA_ACCESS — 数据来源、Schema 与获取方式

本仓库复现东方证券《涨停板事件对股票价格行为的影响——因子选股系列研究之七十一》。原始数据**不随仓库分发**，本文说明复现所需数据、来源与获取方式。

## 1. 数据来源与授权

| 数据 | 来源 | 授权 | 分发状态 |
|------|------|------|----------|
| A 股日行情、涨跌停价、市值、ST/PT 历史、指数权重 | CSMAR（国泰安）学术数据库 | 四川大学机构授权 | **不随仓库分发**（授权数据） |
| 指数历史成分（CSI300/500 调入调出、月末成分） | 免费源：中证指数公司公告 + 用户下载快照 | 公开 | 不随仓库分发（体积/一致性考虑，可自行下载） |
| 原研报 PDF | 东方证券 | 版权作品 | **不随仓库分发**（无再分发授权；仓库仅保留引用信息） |

## 2. 必需数据文件（`data/raw/`）

Notebook 检查以下 5 个文件（Cell 5），缺失即报错：

| 文件 | 说明 | 关键字段 |
|------|------|----------|
| `daily_prices_csmar.parquet` | A 股日行情（核心文件，约 530 MB） | `stock_code`, `trade_date`, `open/high/low/close`, `pre_close`, `close_qfq`（前复权）, `up_limit`, `down_limit`, `market_value`（流通市值）, `trade_status`, `suspend_flag` 等 |
| `stock_info_csmar.parquet` | 股票基础信息 | `stock_code`, `list_date`（上市日期）, `industry`（申万）, `board`, `delist_flag`（退市状态） |
| `st_history_csmar.parquet` | ST/PT 历史事件 | `stock_code`, `start_date`, `end_date` |
| `no_limit_dates_csmar.parquet` | 无涨跌停限制日期（新股首日、复牌首日等） | `stock_code`, `trade_date` |
| `index_weights_csmar_monthly.parquet` | 指数月频权重（用于成分派生） | `index_code`, `trade_date`, `stock_code`, `weight` |

覆盖范围：4,310 只 A 股（含 330 只退市股），1990-12-19 ~ 2020-12-31。CSMAR 导出表名（部分）：`TRD_Dalyr`（日行情）、`StockBasicInfo`、`ST` 事件表、`IndexMemberWeight` 等；具体导出字段以 `scripts/` 内导入日志与 AI_REPRODUCTION.md 记载为准。

### 辅助校验文件（可选）

| 文件 | 说明 |
|------|------|
| `index_membership_history_index_constitution.parquet` | 免费源 CSI300/500 调入调出历史（中证指数公告） |
| `index_membership_monthly_index_constitution.parquet` | 免费源月末历史成分（保留作审计） |
| `index_membership_monthly_hs300_csi500_derived.parquet` | CSMAR CSI800 与免费 HS300 派生的 HS300/CSI500 月末成分 |
| `hs300_current_constituents_download.parquet` / `csi500_current_constituents_download.parquet` | 当前成分快照（辅助校验） |
| `hs300_annual_snapshots_download.parquet` | HS300 年度快照（低频校验） |
| `csmar_import_log.json` | CSMAR 数据导入日志 |

## 3. 派生文件说明

- **`trade_calendar.parquet`**（已从仓库移除）：交易日历（8,797 天，1990-12-19 ~ 2026-12-31），由 CSMAR 日行情派生。Notebook 未实际使用该文件（Cell 5 仅定义路径变量，未纳入检查与计算）。如需重建：`daily_prices_csmar.parquet` 中 `trade_date` 的唯一集合即为交易日序列。

## 4. 复现步骤

1. 通过授权渠道下载 CSMAR 数据，按 §2 字段整理为 Parquet 放入 `data/raw/`。
2. `conda env update -f environment.yml`（或 `pip install -r requirements.txt`）。
3. `jupyter notebook notebooks/Limit_reproduction.ipynb` → `Kernel → Restart & Run All`（约 31 分钟）。
4. 结果输出至 `tables/`、`figures/`、`reports/`。

## 5. 数据与版权边界

- CSMAR 原始数据与派生 Parquet 受机构授权约束，**不得**再分发。
- 原研报 PDF 为东方证券版权作品，仓库不包含其副本；引用信息（标题、作者、日期）见 `reports/final_reproduction_report.md`。
- 本仓库 `LICENSE`（MIT）仅覆盖原创代码与文档；**东方证券研报与 CSMAR 数据不在 MIT 许可范围内**（各自版权/授权约束见本表与上文）。
- 仓库内 `tables/`、`figures/` 为本地生成的分析产物（汇总统计，不含原始行情），随复现可重新生成。

## 6. 发布前注意事项（已记录，未执行）

- **HISTORY_PURGE_COMPLETED_20260813**：东方证券研报 PDF 与 CSMAR 派生 `trade_calendar.parquet` 已通过 `git filter-repo --invert-paths`（仅上述两个路径）从全部历史移除；原历史完整备份于本地镜像。工作区数据文件与复现流程不受影响。
- **REPORT_BINARY_REFRESH_COMPLETED_20260813**：`reports/price_limit_event_study_reproduction.pdf` 已由 `scripts/build_report_outputs.py` 从 canonical 文本 `reports/final_reproduction_report.md` 重新生成并入库；DOCX（`reports/final_reproduction_report.docx`）仅本地生成，不入库。旧版二进制（2026-06-22 用户版本）备份于本地 `reports/bak_20260622/`（gitignored）。
- **AI_REPRODUCTION.md / CLAUDE.md**：本地项目文档（gitignored），不在仓库分发范围；发布前需决定是否纳入。

