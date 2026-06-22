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
SELECT 
    DATE(utc_timestamp) as date,
    ROUND(SUM(DE_load_actual_entsoe_transparency), 2) as total_daily_load_mw,
    ROUND(MAX(DE_load_actual_entsoe_transparency), 2) as peak_load_mw,
    (SELECT STRFTIME('%H:00', utc_timestamp)
     FROM power_time_series p2
     WHERE DATE(p2.utc_timestamp) = DATE(p1.utc_timestamp)
     AND p2.DE_load_actual_entsoe_transparency = MAX(p1.DE_load_actual_entsoe_transparency)
     LIMIT 1) as peak_hour
FROM power_time_series p1
WHERE DE_load_actual_entsoe_transparency IS NOT NULL
GROUP BY DATE(utc_timestamp)
ORDER BY date;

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
-- 查询3: 电价最高的10个小时 ✗ (不可用)
-- 说明: 需要 DE_price_day_ahead 列，但该列不存在/全空
-- 使用列: DE_price_day_ahead (缺失)
-- =============================================
-- SELECT 
--     utc_timestamp,
--     DE_load_actual_entsoe_transparency as load_mw,
--     DE_solar_generation_actual as solar_mw,
--     DE_wind_generation_actual as wind_mw,
--     DE_price_day_ahead as price_eur
-- FROM power_time_series
-- WHERE DE_load_actual_entsoe_transparency IS NOT NULL
-- ORDER BY DE_price_day_ahead DESC
-- LIMIT 10;

-- =============================================
-- 查询4: 负荷预测与实际值的偏差分析 ✓ (可用)
-- 说明: 分析预测偏差，偏差越大说明预测越不准
-- 使用列: DE_load_actual, DE_load_forecast_entsoe_transparency (均完整)
-- =============================================
SELECT 
    DATE(utc_timestamp) as date,
    ROUND(DE_load_actual_entsoe_transparency, 2) as actual_load_mw,
    ROUND(DE_load_forecast_entsoe_transparency, 2) as forecast_load_mw,
    ROUND(ABS(DE_load_actual_entsoe_transparency - DE_load_forecast_entsoe_transparency), 2) as abs_deviation_mw,
    ROUND(CASE WHEN DE_load_actual_entsoe_transparency != 0 
        THEN ((DE_load_actual_entsoe_transparency - DE_load_forecast_entsoe_transparency) / DE_load_actual_entsoe_transparency) * 100 
        ELSE 0 END, 2) as deviation_pct
FROM power_time_series
WHERE DE_load_actual_entsoe_transparency IS NOT NULL
AND DE_load_forecast_entsoe_transparency IS NOT NULL
ORDER BY deviation_pct DESC
LIMIT 20;

-- =============================================
-- 查询5: 工作日与周末的平均小时负荷曲线差异 ✓ (可用)
-- 说明: 对比工作日和休息日的负荷曲线模式
-- 使用列: DE_load_actual_entsoe_transparency (完整)
-- =============================================
SELECT 
    CASE 
        WHEN STRFTIME('%w', utc_timestamp) = '0' THEN '周日'
        WHEN STRFTIME('%w', utc_timestamp) = '6' THEN '周六'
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
        WHEN '周六' THEN 2 
        WHEN '周日' THEN 3 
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
