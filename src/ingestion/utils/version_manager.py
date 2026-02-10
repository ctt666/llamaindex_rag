"""版本管理工具，处理多版本文档的版本标识"""

import asyncio
from datetime import datetime
from typing import Dict, Optional


class VersionManager:
    """版本管理工具，处理多版本文档的版本标识"""

    def __init__(self, storage_backend=None):
        # storage_backend可以是数据库或内存缓存
        # 如果为None，使用内存字典作为临时存储
        self.storage = storage_backend or {}
        self.lock = asyncio.Lock()

    async def check_and_update_latest(
        self,
        doc_id: str,
        version_id: str
    ) -> bool:
        """
        检查并更新最新版本标识
        
        Args:
            doc_id: 文档唯一标识
            version_id: 版本标识
            
        Returns:
            bool: 是否为最新版本
        """
        async with self.lock:
            key = f"{doc_id}:latest_version"
            current_latest = self.storage.get(key)
            
            if current_latest is None:
                # 第一个版本，标记为最新
                self.storage[key] = version_id
                return True
            
            # 比较版本（这里简化处理，实际需要根据版本号格式比较）
            # 假设version_id是时间戳或版本号字符串
            if self._compare_versions(version_id, current_latest) > 0:
                self.storage[key] = version_id
                return True

            return False

    def _compare_versions(self, v1: str, v2: str) -> int:
        """
        比较版本号，返回1表示v1更新，-1表示v2更新，0表示相同
        
        Args:
            v1: 版本号1
            v2: 版本号2
            
        Returns:
            int: 比较结果
        """
        try:
            # 尝试作为时间戳比较（ISO格式或Unix时间戳）
            if 'T' in v1 or 'T' in v2:
                # ISO格式时间戳
                t1 = datetime.fromisoformat(v1.replace('Z', '+00:00')).timestamp()
                t2 = datetime.fromisoformat(v2.replace('Z', '+00:00')).timestamp()
            else:
                # 尝试作为数字时间戳
                t1 = float(v1) if '.' in v1 else int(v1)
                t2 = float(v2) if '.' in v2 else int(v2)
            
            if t1 > t2:
                return 1
            elif t1 < t2:
                return -1
            return 0
        except (ValueError, TypeError):
            # 字符串比较（语义化版本号，如 v1.0.0）
            # 移除 'v' 前缀进行比较
            v1_clean = v1.lstrip('vV')
            v2_clean = v2.lstrip('vV')
            
            # 尝试按点分割比较
            try:
                parts1 = [int(x) for x in v1_clean.split('.')]
                parts2 = [int(x) for x in v2_clean.split('.')]
                
                # 补齐长度
                max_len = max(len(parts1), len(parts2))
                parts1.extend([0] * (max_len - len(parts1)))
                parts2.extend([0] * (max_len - len(parts2)))
                
                for p1, p2 in zip(parts1, parts2):
                    if p1 > p2:
                        return 1
                    elif p1 < p2:
                        return -1
                
                return 0
            except ValueError:
                # 纯字符串比较
                if v1 > v2:
                    return 1
                elif v1 < v2:
                    return -1
                return 0
    
    def get_latest_version(self, doc_id: str) -> Optional[str]:
        """获取文档的最新版本号"""
        key = f"{doc_id}:latest_version"
        return self.storage.get(key)

