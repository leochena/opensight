"""统一测试入口：python run_tests.py

为什么不用 `python -m unittest discover`：
discover 从 backend/ 起步时会把 app/ 当作包递归进去，先导入
app.notifiers → app.models → app.database → app.config，此时还没有任何
测试模块设置 OPENSIGHT_CONFIG，整个进程就落到真实 config.yaml
（insightface / pet-onnx 引擎），导致 test_pets 里"零依赖 mock 引擎"
的断言失败。所以这里显式列出模块，保证每个测试文件自己设置的环境生效。
"""
from __future__ import annotations

import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ.setdefault("OPENSIGHT_CONFIG", os.path.join(HERE, "test_config.yaml"))
# 绝不把测试里的假摄像头推进正在运行的 go2rtc（它会把流持久化回 config/go2rtc.yaml）
os.environ["OPENSIGHT_GO2RTC_PUSH"] = "0"

MODULES = [
    "test_go2rtc_sync",
    "test_notifiers",
    "test_onvif",
    "test_pets",
    "test_recording",
    "test_scan",
]


def main() -> int:
    loader = unittest.TestLoader()
    suite = unittest.TestSuite(loader.loadTestsFromNames(MODULES))
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
