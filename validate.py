"""
数据质量验证脚本
从数据库读取数据，进行全面质量检查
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
    """从数据库读取数据，执行全面质量验证"""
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
    column_names = [col[1] for col in columns]
    print(f"3. 表结构:")
    print(f"   - 总列数: {len(columns)}")
    logger.info(f"验证: 总列数 = {len(columns)}")
    
    # 4. 空值统计（所有列）
    print(f"\n4. 各列空值统计:")
    logger.info("验证: 各列空值统计")
    for col in column_names:
        cursor.execute(f"SELECT COUNT(*) - COUNT([{col}]) FROM {table_name}")
        null_count = cursor.fetchone()[0]
        null_pct = (null_count / total_records * 100) if total_records > 0 else 0
        print(f"   - {col}: {null_count:,} 个空值 ({null_pct:.2f}%)")
        logger.info(f"  - {col}: {null_count} 空值 ({null_pct:.2f}%)")
    
    # 5. 国家覆盖检查
    countries_found = set()
    for col in column_names:
        if col != 'utc_timestamp' and col != 'cet_cest_timestamp' and '_' in col:
            country = col.split('_')[0]
            countries_found.add(country)
    
    print(f"\n5. 数据覆盖的国家: {', '.join(sorted(countries_found))}")
    print(f"   - 国家总数: {len(countries_found)}")
    logger.info(f"验证: 发现国家 = {sorted(countries_found)}")
    
    # 6. 数值范围检查（负荷列）
    print(f"\n6. 负荷数值范围检查:")
    logger.info("验证: 负荷数值范围")
    key_columns = [col for col in column_names if col.endswith('_load_actual_entsoe_transparency')]
    for col in key_columns[:3]:  # 检查前3个国家的负荷列
        cursor.execute(f"SELECT MIN([{col}]), MAX([{col}]), AVG([{col}]) FROM {table_name}")
        min_val, max_val, avg_val = cursor.fetchone()
        if min_val is not None:
            print(f"   - {col}:")
            print(f"     最小值: {min_val:.2f}, 最大值: {max_val:.2f}, 平均值: {avg_val:.2f}")
            logger.info(f"  - {col}: [{min_val}, {max_val}], avg={avg_val}")
            if min_val < 0:
                print(f"     [WARN] 存在负值!")
                logger.warning(f"存在负值: {col}")
    
    # 7. 索引验证
    print(f"\n7. 索引验证:")
    logger.info("验证: 索引状态")
    try:
        cursor.execute(f"SELECT name FROM sqlite_master WHERE type='index' AND tbl_name='{table_name}'")
        indexes = cursor.fetchall()
        index_names = [idx[0] for idx in indexes]
        
        expected_index = 'idx_timestamp'
        if expected_index in index_names:
            print(f"   - [OK] 索引 '{expected_index}' 存在")
            logger.info(f"索引 '{expected_index}' 存在")
        else:
            print(f"   - [WARN] 索引 '{expected_index}' 不存在")
            logger.warning(f"索引 '{expected_index}' 不存在")
    except Exception as e:
        print(f"   - [WARN] 索引检查失败: {e}")
        logger.warning(f"索引检查失败: {e}")
    
    # 8. 时间范围验证（与配置对比）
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
    print(f"   - 覆盖率: {(in_range_count / total_records * 100):.2f}%")
    logger.info(f"验证: 范围内记录 = {in_range_count}")
    
    # 9. 数据完整性检查（抽样）
    print(f"\n9. 数据完整性抽样检查:")
    logger.info("验证: 数据完整性抽样")
    cursor.execute(f"SELECT * FROM {table_name} ORDER BY utc_timestamp LIMIT 5")
    samples = cursor.fetchall()
    print(f"   - 抽样记录数: {len(samples)}")
    for i, sample in enumerate(samples[:3]):
        print(f"   - 样本{i+1}: 时间={sample[0]}, 负荷={sample[1] if len(sample) > 1 else 'N/A'}")
    
    conn.close()
    
    print("\n" + "=" * 60)
    print("验证完成")
    print("=" * 60 + "\n")
    
    # 返回验证结果摘要
    return {
        'total_records': total_records,
        'columns': len(columns),
        'countries': len(countries_found),
        'time_range': (min_time, max_time),
        'has_index': expected_index in index_names if 'index_names' in dir() else False
    }


if __name__ == "__main__":
    config = load_config()
    result = validate_data(config['database']['path'], config['database']['table_name'], config)
    
    # 判断数据是否可用
    if result['total_records'] > 0 and result['has_index']:
        logger.info("数据验证通过，可用于下游分析")
    else:
        logger.warning("数据验证发现问题，请检查")