"""
ETL脚本：从Open Power System Data下载、处理并入库欧洲电力数据
"""
import yaml
import pandas as pd
import sqlite3
import logging
from pathlib import Path

# 配置日志 - 题目要求必须保留日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(),  # 输出到控制台
        logging.FileHandler('etl.log', encoding='utf-8')  # 输出到文件
    ]
)
logger = logging.getLogger(__name__)


def load_config(config_path='config.yaml'):
    """加载配置文件"""
    logger.info(f"加载配置文件: {config_path}")
    with open(config_path, 'r', encoding='utf-8') as f:
        config = yaml.safe_load(f)
    logger.info(f"配置加载成功，时间范围: {config['start_date']} 至 {config['end_date']}")
    return config


def download_data(url):
    """
    从URL下载CSV数据
    
    Args:
        url: 数据源URL
    
    Returns:
        DataFrame: 原始数据
    """
    logger.info(f"开始下载数据: {url}")
    try:
        df = pd.read_csv(url, parse_dates=['utc_timestamp', 'cet_cest_timestamp'])
        logger.info(f"数据下载成功，形状: {df.shape}")
        logger.info(f"数据时间范围: {df['utc_timestamp'].min()} 至 {df['utc_timestamp'].max()}")
        return df
    except Exception as e:
        logger.error(f"数据下载失败: {e}")
        raise


def transform_data(df, config):
    """
    数据转换：时间范围过滤 + 数据质量检查
    
    Args:
        df: 原始数据
        config: 配置信息
    
    Returns:
        DataFrame: 转换后的宽表数据
        dict: 数据质量报告
    """
    logger.info("开始数据转换...")
    
    # 初始化数据质量报告
    quality_report = {
        'total_rows_after_filter': 0,
        'duplicate_timestamps': 0,
        'empty_columns': [],
        'null_summary': {},
        'empty_rows_dropped': 0,
        'warnings': []
    }
    
    # 1. 时间范围过滤
    start_date = config['start_date']
    end_date = config['end_date']
    logger.info(f"过滤时间范围: {start_date} 至 {end_date}")
    
    mask = (df['utc_timestamp'] >= start_date) & (df['utc_timestamp'] <= end_date)
    df_transformed = df[mask].copy()
    quality_report['total_rows_after_filter'] = len(df_transformed)
    logger.info(f"时间过滤后记录数: {len(df_transformed)}")
    
    if len(df_transformed) == 0:
        logger.error("过滤后无数据，请检查时间范围配置")
        raise ValueError("过滤后无数据")
    
    # 2. 处理重复时间戳（保留最后一条）
    dup_count = df_transformed['utc_timestamp'].duplicated().sum()
    quality_report['duplicate_timestamps'] = dup_count
    if dup_count > 0:
        warning_msg = f"发现 {dup_count} 个重复时间戳，已保留最后一条并去重"
        quality_report['warnings'].append(warning_msg)
        logger.warning(warning_msg)
        df_transformed = df_transformed.drop_duplicates(
            subset=['utc_timestamp'],
            keep='last'
        )
        logger.info(f"去重后记录数: {len(df_transformed)}")
    
    # 3. 检查并删除100%空白列
    empty_cols = []
    for col in df_transformed.columns:
        if df_transformed[col].isna().all():
            empty_cols.append(col)
    
    quality_report['empty_columns'] = empty_cols
    if empty_cols:
        warning_msg = f"发现 {len(empty_cols)} 个100%空白列: {empty_cols}，已删除"
        quality_report['warnings'].append(warning_msg)
        logger.warning(warning_msg)
        df_transformed = df_transformed.drop(columns=empty_cols)
        logger.info(f"删除空白列后列数: {len(df_transformed.columns)}")
    
    # 4. 统计每列空值
    for col in df_transformed.columns:
        null_count = df_transformed[col].isna().sum()
        null_pct = null_count / len(df_transformed) * 100 if len(df_transformed) > 0 else 0
        quality_report['null_summary'][col] = {
            'count': int(null_count),
            'percentage': round(null_pct, 2)
        }
    
    # 5. 删除全空行（部分列空值是正常的，表示数据缺失）
    original_count = len(df_transformed)
    df_transformed = df_transformed.dropna(how='all')
    dropped_count = original_count - len(df_transformed)
    quality_report['empty_rows_dropped'] = dropped_count
    if dropped_count > 0:
        logger.warning(f"删除全空行: {dropped_count} 条")
    
    # 6. 最终统计
    logger.info(f"转换完成，最终记录数: {len(df_transformed)}")
    logger.info(f"最终列数: {len(df_transformed.columns)}")
    logger.info(f"数据质量报告: {quality_report}")
    
    return df_transformed, quality_report


def load_to_sqlite(df, db_path, table_name):
    """
    加载数据到SQLite数据库
    
    Args:
        df: 转换后的数据
        db_path: 数据库文件路径
        table_name: 表名
    """
    logger.info(f"开始加载数据到SQLite: {db_path}")
    
    # 确保目录存在
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    
    # 将 datetime 列转换为字符串格式（SQLite不支持Timestamp类型）
    df_to_write = df.copy(deep=True)
    
    # 显式转换所有已知的 datetime 列
    datetime_cols = ['utc_timestamp', 'cet_cest_timestamp']
    for col in datetime_cols:
        if col in df_to_write.columns:
            # 使用 astype(str) 确保完全转换为字符串
            df_to_write[col] = df_to_write[col].astype(str)
            logger.info(f"转换 datetime 列: {col}")
    
    conn = sqlite3.connect(db_path)
    
    try:
        # 写入数据
        df_to_write.to_sql(table_name, conn, if_exists='replace', index=False)
        logger.info(f"数据写入表: {table_name}")
        
        # 创建索引以提升查询性能（宽表只需按时间索引）
        cursor = conn.cursor()
        cursor.execute(f"CREATE INDEX IF NOT EXISTS idx_timestamp ON {table_name}(utc_timestamp)")
        conn.commit()
        logger.info("索引创建完成")
        
        # 验证入库
        cursor.execute(f"SELECT COUNT(*) FROM {table_name}")
        count = cursor.fetchone()[0]
        logger.info(f"入库验证成功，总记录数: {count}")
        
    except Exception as e:
        logger.error(f"数据入库失败: {e}")
        conn.rollback()
        raise
    finally:
        conn.close()


def main():
    """主函数"""
    logger.info("=" * 50)
    logger.info("ETL流程开始")
    logger.info("=" * 50)
    
    try:
        # 1. 加载配置
        config = load_config()
        
        # 2. 下载数据
        raw_df = download_data(config['source_url'])
        
        # 3. 数据转换（返回转换后的数据和质量报告）
        transformed_df, quality_report = transform_data(raw_df, config)
        
        # 4. 加载到数据库
        load_to_sqlite(
            transformed_df, 
            config['database']['path'], 
            config['database']['table_name']
        )
        
        # 5. 输出数据质量报告摘要
        logger.info("=" * 50)
        logger.info("数据质量报告摘要:")
        logger.info(f"  - 过滤后记录数: {quality_report['total_rows_after_filter']}")
        logger.info(f"  - 重复时间戳: {quality_report['duplicate_timestamps']}")
        logger.info(f"  - 100%空白列: {len(quality_report['empty_columns'])} 个")
        logger.info(f"  - 删除全空行: {quality_report['empty_rows_dropped']} 条")
        
        # 输出每列空值统计
        logger.info("  - 各列空值统计:")
        for col, stats in quality_report['null_summary'].items():
            null_count = stats['count']
            null_pct = stats['percentage']
            logger.info(f"      {col}: {null_count} 个空值 ({null_pct}%)")
        
        # 输出警告
        if quality_report['warnings']:
            logger.info(f"  - 警告数: {len(quality_report['warnings'])}")
            for warning in quality_report['warnings']:
                logger.info(f"    * {warning}")
        
        logger.info("=" * 50)
        logger.info("ETL流程成功完成")
        logger.info("=" * 50)
        
    except Exception as e:
        logger.error("=" * 50)
        logger.error(f"ETL流程失败: {e}")
        logger.error("=" * 50)
        raise


if __name__ == "__main__":
    main()
