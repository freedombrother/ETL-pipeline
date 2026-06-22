"""
数据质量验证脚本
检查入库数据的基本质量指标
"""
import sqlite3
import yaml
import logging

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)


def load_config(config_path='config.yaml'):
    with open(config_path, 'r', encoding='utf-8') as f:
        return yaml.safe_load(f)


def validate_data(db_path, table_name, config):
    """执行数据质量验证"""
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    print("\n" + "=" * 60)
    print("数据质量验证报告")
    print("=" * 60 + "\n")
    
    # 1. 记录数检查
    cursor.execute(f"SELECT COUNT(*) FROM {table_name}")
    total_records = cursor.fetchone()[0]
    print(f"1. 总记录数: {total_records:,}")
    logger.info(f"验证: 总记录数 = {total_records}")
    
    # 2. 时间范围检查
    cursor.execute(f"SELECT MIN(utc_timestamp), MAX(utc_timestamp) FROM {table_name}")
    min_time, max_time = cursor.fetchone()
    print(f"2. 时间范围: {min_time} 至 {max_time}")
    logger.info(f"验证: 时间范围 = {min_time} 至 {max_time}")
    
    # 3. 列信息检查
    cursor.execute(f"PRAGMA table_info({table_name})")
    columns = cursor.fetchall()
    print(f"3. 表结构:")
    print(f"   - 总列数: {len(columns)}")
    logger.info(f"验证: 总列数 = {len(columns)}")
    
    # 4. 国家覆盖检查（通过列名自动识别）
    cursor.execute(f"PRAGMA table_info({table_name})")
    column_names = [col[1] for col in cursor.fetchall()]
    
    # 从列名中提取国家代码
    countries_found = set()
    for col in column_names:
        if col != 'utc_timestamp' and '_' in col:
            country = col.split('_')[0]
            countries_found.add(country)
    
    print(f"\n4. 数据覆盖的国家: {', '.join(sorted(countries_found))}")
    logger.info(f"验证: 发现国家 = {sorted(countries_found)}")
    
    # 5. 实际数据列展示
    print(f"\n5. 数据列总数: {len(column_names)}")
    print(f"   (前10列示例)")
    for col in column_names[:11]:
        print(f"   - {col}")
    
    # 5. 空值检查（抽样检查关键列）
    print(f"\n6. 关键列空值统计:")
    logger.info("验证: 关键列空值统计")
    key_columns = [col for col in column_names if col.endswith('_load_actual_entsoe_transparency')]
    for col in key_columns[:3]:  # 只检查前3个国家的负荷列
        cursor.execute(f"SELECT COUNT(*) - COUNT({col}) FROM {table_name}")
        null_count = cursor.fetchone()[0]
        null_pct = (null_count / total_records * 100) if total_records > 0 else 0
        print(f"   - {col}: {null_count:,} 个空值 ({null_pct:.2f}%)")
        logger.info(f"  - {col}: {null_count} 空值 ({null_pct:.2f}%)")
    
    # 6. 数值范围检查（负荷应为正数）
    print(f"\n7. 负荷数值范围检查:")
    logger.info("验证: 负荷数值范围")
    for col in key_columns[:2]:  # 只检查前2个
        cursor.execute(f"SELECT MIN({col}), MAX({col}), AVG({col}) FROM {table_name}")
        min_val, max_val, avg_val = cursor.fetchone()
        if min_val is not None:
            print(f"   - {col}:")
            print(f"     最小值: {min_val:.2f}, 最大值: {max_val:.2f}, 平均值: {avg_val:.2f}")
            logger.info(f"  - {col}: [{min_val}, {max_val}], avg={avg_val}")
            if min_val < 0:
                print(f"     ⚠️ 警告: 存在负值!")
                logger.warning(f"存在负值: {col}")
    
    # 7. 按配置的时间范围验证
    expected_start = config['start_date']
    expected_end = config['end_date']
    cursor.execute(f"""
        SELECT COUNT(*) FROM {table_name} 
        WHERE date(utc_timestamp) >= '{expected_start}' 
        AND date(utc_timestamp) <= '{expected_end}'
    """)
    in_range_count = cursor.fetchone()[0]
    print(f"\n8. 时间范围验证:")
    print(f"   - 预期范围: {expected_start} 至 {expected_end}")
    print(f"   - 范围内记录数: {in_range_count:,}")
    logger.info(f"验证: 范围内记录 = {in_range_count}")
    
    conn.close()
    
    print("\n" + "=" * 60)
    print("验证完成")
    print("=" * 60 + "\n")
    
    # 返回验证结果摘要
    return {
        'total_records': total_records,
        'columns': len(columns),
        'time_range': (min_time, max_time)
    }


if __name__ == "__main__":
    config = load_config()
    result = validate_data(config['database']['path'], config['database']['table_name'], config)
    
    # 判断数据是否可用
    if result['total_records'] > 0:
        logger.info("数据验证通过，可用于下游分析")
    else:
        logger.warning("数据验证发现问题，请检查")
