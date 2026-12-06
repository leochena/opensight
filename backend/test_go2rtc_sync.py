"""go2rtc 流配置同步单测（零依赖，临时文件 + 假 session）。"""
import os
import sys
import tempfile
import unittest

import yaml

# 必须在导入 app.* 之前固定配置：否则 unittest discover 按模块名加载时，
# 本文件先被导入就会让整个进程用上真实 config.yaml（insightface 引擎），
# 污染后面 test_pets 对 mock 引擎的断言。
os.environ["OPENSIGHT_CONFIG"] = os.path.join(os.path.dirname(os.path.abspath(__file__)), "test_config.yaml")
os.environ.setdefault("OPENSIGHT_DATA_DIR", tempfile.mkdtemp(prefix="opensight_go2rtc_"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.main import sync_go2rtc  # noqa: E402


class FakeQuery:
    def __init__(self, rows):
        self._rows = rows

    def filter(self, *args, **kwargs):
        # 兼容 sync_go2rtc 里的 enabled == 1 过滤条件
        return FakeQuery([r for r in self._rows if getattr(r, "enabled", 1) == 1])

    def all(self):
        return self._rows


class FakeDB:
    def __init__(self, rows):
        self._rows = rows

    def query(self, _model):
        return FakeQuery(self._rows)


class Cam:
    def __init__(self, cid, source, enabled=1):
        self.id = cid
        self.source = source
        self.enabled = enabled


class SyncGo2rtcTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.NamedTemporaryFile("w", suffix=".yaml", delete=False)
        self.path = self.tmp.name
        self.tmp.close()
        self._old = os.environ.get("OPENSIGHT_GO2RTC_CONFIG")
        os.environ["OPENSIGHT_GO2RTC_CONFIG"] = self.path

    def tearDown(self):
        if self._old is None:
            os.environ.pop("OPENSIGHT_GO2RTC_CONFIG", None)
        else:
            os.environ["OPENSIGHT_GO2RTC_CONFIG"] = self._old
        if os.path.exists(self.path):
            os.remove(self.path)

    def test_streams_null_is_fixed(self):
        # 复现真实 bug：streams: 键存在但值为 None（只有注释）
        with open(self.path, "w", encoding="utf-8") as f:
            f.write("# header\nstreams:\n\nwebrtc:\n  listen: ':8555'\n")
        db = FakeDB([Cam(1, "rtsp://u:p@ip/s1"), Cam(2, "onvif://admin:pw@ip:80")])
        sync_go2rtc(db, push=False)  # 不应抛 'NoneType' has no attribute 'clear'
        with open(self.path, "r", encoding="utf-8") as f:
            cfg = yaml.safe_load(f)
        self.assertEqual(cfg["streams"]["cam_1"], "rtsp://u:p@ip/s1")
        self.assertEqual(cfg["streams"]["cam_2"], "onvif://admin:pw@ip:80")
        # 其他顶层配置段保留
        self.assertEqual(cfg["webrtc"]["listen"], ":8555")

    def test_streams_missing_key(self):
        with open(self.path, "w", encoding="utf-8") as f:
            f.write("api:\n  listen: ':1984'\n")
        sync_go2rtc(FakeDB([Cam(3, "0")]), push=False)
        with open(self.path, "r", encoding="utf-8") as f:
            cfg = yaml.safe_load(f)
        self.assertEqual(cfg["streams"]["cam_3"], "0")
        self.assertEqual(cfg["api"]["listen"], ":1984")

    def test_streams_cleared_on_delete(self):
        with open(self.path, "w", encoding="utf-8") as f:
            yaml.safe_dump({"streams": {"cam_1": "x", "cam_9": "stale"}}, f)
        sync_go2rtc(FakeDB([Cam(1, "new")]), push=False)
        with open(self.path, "r", encoding="utf-8") as f:
            cfg = yaml.safe_load(f)
        self.assertEqual(cfg["streams"], {"cam_1": "new"})

    def test_paused_camera_not_synced(self):
        """暂停的摄像头不应继续占用 go2rtc 流（修复前 toggle 不同步且全部写入）。"""
        with open(self.path, "w", encoding="utf-8") as f:
            yaml.safe_dump({"streams": {"cam_2": "stale"}}, f)
        sync_go2rtc(FakeDB([Cam(1, "on", enabled=1), Cam(2, "off", enabled=0)]), push=False)
        with open(self.path, "r", encoding="utf-8") as f:
            cfg = yaml.safe_load(f)
        self.assertEqual(cfg["streams"], {"cam_1": "on"})

    def test_resumed_camera_synced_back(self):
        sync_go2rtc(FakeDB([Cam(1, "on", enabled=1)]), push=False)
        with open(self.path, "r", encoding="utf-8") as f:
            cfg = yaml.safe_load(f)
        self.assertEqual(cfg["streams"], {"cam_1": "on"})


if __name__ == "__main__":
    unittest.main(verbosity=2)
