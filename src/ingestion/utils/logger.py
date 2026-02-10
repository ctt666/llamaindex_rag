"""结构化日志记录器"""

import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, Optional


class IngestionLogger:
    """结构化日志记录器"""

    def __init__(self, log_file: Optional[str] = None, log_level: int = logging.INFO):
        self.logger = logging.getLogger("ingestion_pipeline")
        self.logger.setLevel(log_level)
        
        # 避免重复添加handler
        if not self.logger.handlers:
            # 控制台处理器
            console_handler = logging.StreamHandler()
            console_handler.setLevel(log_level)
            console_handler.setFormatter(
                logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')
            )
            self.logger.addHandler(console_handler)
            
            # 文件处理器（如果指定）
            if log_file:
                log_path = Path(log_file)
                log_path.parent.mkdir(parents=True, exist_ok=True)
                file_handler = logging.FileHandler(log_file)
                file_handler.setLevel(log_level)
                file_handler.setFormatter(
                    logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')
                )
                self.logger.addHandler(file_handler)

    def _format_log_data(self, message: str, extra: Optional[Dict[str, Any]] = None) -> str:
        """格式化日志数据为JSON字符串"""
        log_data = {
            "timestamp": datetime.utcnow().isoformat(),
            "message": message,
            **(extra or {})
        }
        try:
            return json.dumps(log_data, ensure_ascii=False)
        except (TypeError, ValueError):
            # 如果无法序列化，返回简单格式
            return f"{message} | {extra}"

    def info(self, message: str, extra: Optional[Dict[str, Any]] = None):
        """记录信息日志"""
        log_data = self._format_log_data(message, extra)
        self.logger.info(log_data)

    def warn(self, message: str, extra: Optional[Dict[str, Any]] = None):
        """记录警告日志"""
        log_data = self._format_log_data(message, extra)
        self.logger.warning(log_data)

    def error(self, message: str, exc_info: Optional[Exception] = None, extra: Optional[Dict[str, Any]] = None):
        """记录错误日志"""
        log_data = self._format_log_data(message, extra)
        if exc_info:
            self.logger.error(log_data, exc_info=exc_info)
        else:
            self.logger.error(log_data)

    def debug(self, message: str, extra: Optional[Dict[str, Any]] = None):
        """记录调试日志"""
        log_data = self._format_log_data(message, extra)
        self.logger.debug(log_data)

