# 期刊分区映射（数据不随仓库分发）

期刊先验（journal prior）用的是中科院分区映射表，约 50 MB CSV，不放进仓库。

需要用的话自己生成，脚本会从公开源（IvyScience/journalQuartile 的 FQBJCR 原始表）拉数据并落到本目录：

```bash
python scripts/build_cas_journal_mapping.py --years 2025 2023 2022 2021
```

生成后会得到：

- `cas_journal_mapping_latest_pref_2025.csv` —— 默认读取的这份（对应 `JOURNAL_MAPPING_CSV_PATH`）
- `cas_journal_mapping_long_2025_2023_2022_2021.csv` —— 多年份长表
- `cas_journal_mapping_metadata.json` —— 来源与生成时间

文件不存在也不影响启动：`app/tools.py:_load_journal_prior_index()` 会返回空索引，期刊先验这一路打分直接归零。默认 `FEATURE_JOURNAL_PRIOR_ENABLED=false`，本来就不开。
