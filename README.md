# 数据工程师实操项目

欧洲电力系统时间序列数据的 ETL 管道。

## Quickstart

```bash
# 1. 安装依赖
pip install -r requirements.txt

# 2. 运行ETL（下载数据、转换、入库）
python etl.py

# 3. 执行数据质量验证
python validate.py

# 4. 查看表结构
sqlite3 power_data.db "PRAGMA table_info(power_time_series);"

# 5. 执行BI查询
sqlite3 power_data.db < queries/bi_queries.sql
```

## 项目结构

```
.
├── config.yaml           # 配置文件
├── etl.py               # ETL主脚本
├── validate.py          # 数据质量验证
├── requirements.txt     # Python依赖
├── queries/
│   └── bi_queries.sql   # BI分析SQL
└── README.md
```

## 配置说明

编辑 `config.yaml`:

| 配置项 | 说明 | 默认值 |
|--------|------|--------|
| `source_url` | 数据源URL | 官方原始链接 |
| `start_date` | 处理开始日期 | 2020-01-01 |
| `end_date` | 处理结束日期 | 2020-01-31 |
| `database.path` | SQLite数据库路径 | power_data.db |
| `database.table_name` | 表名 | power_time_series |

> 注：数据列会自动识别，保留数据源中所有国家的所有指标数据

## 数据模型

### 表结构: power_time_series (宽表格式)

| 列名 | 类型 | 说明 | 单位 |
|------|------|------|------|
| utc_timestamp | TEXT | UTC时间戳 (ISO格式) | - |
| {COUNTRY}_load_actual_entsoe_transparency | REAL | 实际负荷 | MW |
| {COUNTRY}_load_forecast_entsoe_transparency | REAL | 日前预测负荷 | MW |
| {COUNTRY}_solar_generation_actual | REAL | 太阳能发电量 | MW |
| {COUNTRY}_wind_generation_actual | REAL | 风电发电量 | MW |
| {COUNTRY}_wind_onshore_generation_actual | REAL | 陆上风电 | MW |
| {COUNTRY}_wind_offshore_generation_actual | REAL | 海上风电 | MW |
| {COUNTRY}_price_day_ahead | REAL | 日前电价 | EUR/MWh |

> {COUNTRY} 替换为具体国家代码，如 DE, AT, FR

### 数据格式示例

```
utc_timestamp           | DE_load_actual | AT_load_actual | DE_solar | DE_price
-----------------------|----------------|----------------|----------|----------
2020-01-01 00:00:00   | 50000.0        | 8000.0         | 2000.0   | 35.50
2020-01-01 01:00:00   | 48000.0        | 7800.0         | 1500.0   | 34.20
```

### 设计优势

| 优势 | 说明 |
|------|------|
| **语义清晰** | 每列含义明确，单位统一 |
| **便于分析** | 可以直接对同一指标的多个国家做对比 |
| **保留原始结构** | 与数据源格式一致 |
| **BI友好** | SQL 查询更直观 |

## BI查询说明

本项目实现了4个可用查询：

| 查询 | 状态 | 说明 |
|------|------|------|
| 查询1 | ✓ 可用 | 每日总负荷及峰值时刻 |
| 查询2 | ✓ 可用 | 可再生能源渗透率（风电+光伏占比） |
| 查询3 | ✓ 可用 | 负荷预测偏差分析 |
| 查询4 | ✓ 可用 | 工作日/周末负荷曲线差异 |

### 查询示例

```bash
# 查询德国每日负荷统计（查询1）
sqlite3 power_data.db "
WITH 
daily_total AS (
    SELECT DATE(utc_timestamp) AS date,
           SUM(DE_load_actual_entsoe_transparency) AS total_daily_load
    FROM power_time_series GROUP BY DATE(utc_timestamp)
),
daily_peak_hour AS (
    SELECT DATE(utc_timestamp) AS date,
           STRFTIME('%H:00', utc_timestamp) AS peak_hour,
           DE_load_actual_entsoe_transparency AS peak_load,
           ROW_NUMBER() OVER (
               PARTITION BY DATE(utc_timestamp)
               ORDER BY DE_load_actual_entsoe_transparency DESC
           ) AS rn
    FROM power_time_series
)
SELECT dt.date, dt.total_daily_load, ph.peak_load, ph.peak_hour
FROM daily_total dt
INNER JOIN daily_peak_hour ph ON dt.date = ph.date
WHERE ph.rn = 1 ORDER BY dt.date;
"

# 查询可再生能源渗透率（查询2）
sqlite3 power_data.db "
WITH daily_stats AS (
    SELECT DATE(utc_timestamp) as date,
           DE_load_actual_entsoe_transparency as total_load,
           (DE_solar_generation_actual + DE_wind_generation_actual) as renewable_gen
    FROM power_time_series
    WHERE DE_load_actual_entsoe_transparency IS NOT NULL
      AND DE_solar_generation_actual IS NOT NULL
      AND DE_wind_generation_actual IS NOT NULL
)
SELECT date,
       ROUND(total_load, 2) as total_load_mw,
       ROUND(renewable_gen, 2) as renewable_mw,
       ROUND((renewable_gen / NULLIF(total_load, 0)) * 100, 2) as renewable_share_pct
FROM daily_stats
WHERE total_load > 0 ORDER BY date;
"
```

## 验证方式

### 自动验证
```bash
python validate.py
```

### 手动验证
```bash
# 检查表是否存在
sqlite3 power_data.db ".tables"

# 检查记录数
sqlite3 power_data.db "SELECT COUNT(*) FROM power_time_series;"

# 检查时间范围
sqlite3 power_data.db "SELECT MIN(utc_timestamp), MAX(utc_timestamp) FROM power_time_series;"

# 检查表结构
sqlite3 power_data.db "PRAGMA table_info(power_time_series);"
```

## 已知限制

1. 默认只处理1个月数据（2020年1月），修改 config.yaml 可调整范围
2. 部分国家在某些时间段可能缺少特定指标数据
3. 电价单位因国家而异（EUR/GBP），分析时需注意
4. 数据来源为欧洲电力系统数据，仅覆盖指定国家

## 技术栈

- Python 3.9+
- pandas - 数据处理
- SQLite - 目标数据库（内置，无需安装）
- PyYAML - 配置管理

## 数据来源

[Open Power System Data - Time Series 2020-10-06](https://data.open-power-system-data.org/time_series/2020-10-06)

> 欧洲电力系统开放数据平台，汇集各国电网运营商官方数据
