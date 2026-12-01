"""
兼容性重定向模块 — 已迁移到 deep_analysis_tool.py
"""
from .deep_analysis_tool import DeepAnalysisEngine, get_analysis_instance

# 向后兼容别名
DeepSeekR1Analyzer = DeepAnalysisEngine
get_r1_instance = get_analysis_instance

__all__ = ["DeepAnalysisEngine", "get_analysis_instance", "DeepSeekR1Analyzer", "get_r1_instance"]
