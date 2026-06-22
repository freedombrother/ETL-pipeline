-- =============================================
-- BI查询 - 欧洲电力数据分析
-- 表: power_time_series (宽表格式)
-- 国家: DE (德国)
-- 
-- 数据完整性说明:
--   ✓ DE_load_actual_entsoe_transparency    - 完整
--   ✓ DE_solar_generation_actual          - 完整
--   ✓ DE_wind_generation_actual           - 完整
--   ✓ DE_load_forecast_entsoe_transparency - 完整
--   ✗ DE_price_day_ahead                  - 不存在/全空
-- =============================================

-- =============================================
-- 查询1: 每天总用电负荷及峰值时刻 ✓ (可用)
-- 说明: 分析每天的总负荷和峰值出现时刻
-- 使用列: DE_load_actual_entsoe_transparency (完整)
-- =============================================
-- 原始代码修正版：使用 CTE 先计算峰值，再关联获取峰值时刻
-- WITH daily_peak AS (
--     SELECT 
--         DATE(utc_timestamp) as date,
--         ROUND(SUM(DE_load_actual_entsoe_transparency), 2) as total_daily_load_mw,
--         ROUND(MAX(DE_load_actual_entsoe_transparency), 2) as peak_load_mw
--     FROM power_time_series
--     WHERE DE_load_actual_entsoe_transparency IS NOT NULL
--     GROUP BY DATE(utc_timestamp)
-- )
-- SELECT 
--     dp.date,
--     dp.total_daily_load_mw,
--     dp.peak_load_mw,
--     (SELECT STRFTIME('%H:00', utc_timestamp)
--      FROM power_time_series p2
--      WHERE DATE(p2.utc_timestamp) = dp.date
--        AND p2.DE_load_actual_entsoe_transparency = dp.peak_load_mw
--      LIMIT 1) as peak_hour
-- FROM daily_peak dp
-- ORDER BY dp.date;

WITH 
-- 第一步：计算每天的总负荷（按天压缩）
daily_total AS (
    SELECT 
        DATE(utc_timestamp) AS date,
        SUM(DE_load_actual_entsoe_transparency) AS total_daily_load
    FROM power_time_series
    GROUP BY DATE(utc_timestamp)
),

-- 第二步：找出每天负荷最大的那一小时（带上小时信息）
daily_peak_hour AS (
    SELECT 
        DATE(utc_timestamp) AS date,
        STRFTIME('%H:00', utc_timestamp) AS peak_hour,      -- 峰值出现的具体小时（0-23）
        DE_load_actual_entsoe_transparency AS peak_load,
        ROW_NUMBER() OVER (
            PARTITION BY DATE(utc_timestamp)   -- 按天分组
            ORDER BY DE_load_actual_entsoe_transparency DESC         -- 负荷从高到低排
        ) AS rn
    FROM power_time_series
)

-- 第三步：将日总量和日峰值合并到同一行
SELECT 
    dt.date,
    dt.total_daily_load,
    ph.peak_load,
    ph.peak_hour
FROM daily_total dt
INNER JOIN daily_peak_hour ph 
    ON dt.date = ph.date
WHERE ph.rn = 1   -- 只取每天负荷最高（排名第1）的那一小时
ORDER BY dt.date;

-- =============================================
-- 查询2: 风电与光伏合计发电量占总负荷比例 ✓ (可用)
-- 说明: 分析可再生能源渗透率
-- 使用列: DE_load_actual, DE_solar_generation_actual, DE_wind_generation_actual (均完整)
-- =============================================
WITH daily_stats AS (
    SELECT 
        DATE(utc_timestamp) as date,
        DE_load_actual_entsoe_transparency as total_load,
        (DE_solar_generation_actual + DE_wind_generation_actual) as renewable_gen
    FROM power_time_series
    WHERE DE_load_actual_entsoe_transparency IS NOT NULL
      AND DE_solar_generation_actual IS NOT NULL
      AND DE_wind_generation_actual IS NOT NULL
)
SELECT 
    date,
    ROUND(total_load, 2) as total_load_mw,
    ROUND(renewable_gen, 2) as renewable_mw,
    ROUND((renewable_gen / NULLIF(total_load, 0)) * 100, 2) as renewable_share_pct
FROM daily_stats
WHERE total_load > 0
ORDER BY date;

-- =============================================
-- 查询4: 负荷预测与实际值的偏差分析 ✓ (可用)
-- 说明: 分析预测偏差，偏差越大说明预测越不准
-- 使用列: DE_load_actual, DE_load_forecast_entsoe_transparency (均完整)
-- =============================================
SELECT 
    DATE(utc_timestamp) as date,
    ROUND(DE_load_actual_entsoe_transparency, 2) as actual_load_mw,
    ROUND(DE_load_forecast_entsoe_transparency, 2) as forecast_load_mw,
    ROUND(ABS(DE_load_actual_entsoe_transparency - DE_load_forecast_entsoe_transparency), 2) as abs_deviation_mw
FROM power_time_series
WHERE DE_load_actual_entsoe_transparency IS NOT NULL
  AND DE_load_forecast_entsoe_transparency IS NOT NULL
ORDER BY abs_deviation_mw DESC;

-- =============================================
-- 查询5: 工作日与周末的平均小时负荷曲线差异 ✓ (可用)
-- 说明: 对比工作日和休息日的负荷曲线模式
-- 使用列: DE_load_actual_entsoe_transparency (完整)
-- =============================================
SELECT 
    CASE 
        WHEN STRFTIME('%w', utc_timestamp) IN ('0', '6') THEN '周末'
        ELSE '工作日'
    END as day_type,
    STRFTIME('%H', utc_timestamp) as hour,
    ROUND(AVG(DE_load_actual_entsoe_transparency), 2) as avg_load_mw
FROM power_time_series
WHERE DE_load_actual_entsoe_transparency IS NOT NULL
GROUP BY day_type, hour
ORDER BY 
    CASE day_type 
        WHEN '工作日' THEN 1 
        WHEN '周末' THEN 2 
    END, 
    hour;

-- =============================================
-- 快速验证查询: 查看数据样例
-- =============================================
SELECT * FROM power_time_series LIMIT 5;

-- =============================================
-- 快速验证查询: 查看表结构
-- =============================================
PRAGMA table_info(power_time_series);

-- =============================================
-- 快速验证查询: 按时间排序查看数据
-- =============================================
SELECT utc_timestamp, 
       DE_load_actual_entsoe_transparency,
       DE_solar_generation_actual,
       DE_wind_generation_actual,
       DE_load_forecast_entsoe_transparency
FROM power_time_series 
ORDER BY utc_timestamp 
LIMIT 10;
