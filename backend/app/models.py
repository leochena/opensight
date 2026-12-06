"""数据模型。"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import Column, DateTime, Float, Integer, String, Text

from .database import Base


class Gallery(Base):
    __tablename__ = "galleries"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(200), nullable=False)
    description = Column(Text, default="")
    # 比对库类型：face（人脸）| pet（宠物），默认 face 以兼容老数据
    kind = Column(String(20), default="face", index=True)
    created_at = Column(DateTime, default=datetime.utcnow)


class Person(Base):
    __tablename__ = "persons"
    id = Column(Integer, primary_key=True, index=True)
    gallery_id = Column(Integer, nullable=False, index=True)
    name = Column(String(200), nullable=False)
    note = Column(Text, default="")
    # 宠物专属：物种/品种（如"金毛""橘猫"），人脸库留空
    species = Column(String(100), default="")
    image_path = Column(String(500), default="")
    # 特征向量以 .npy 文件存储，此处记录相对路径
    embedding_path = Column(String(500), default="")
    created_at = Column(DateTime, default=datetime.utcnow)


class Camera(Base):
    __tablename__ = "cameras"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(200), nullable=False)
    source = Column(String(500), nullable=False)  # rtsp url / go2rtc stream name / device path
    kind = Column(String(50), default="rtsp")  # rtsp | onvif | usb
    # ONVIF 认证凭据：保存原始输入，组装时生成 onvif://user:pass@host:port
    username = Column(String(200), default="")
    password = Column(String(200), default="")
    onvif_port = Column(Integer, default=80)
    enabled = Column(Integer, default=1)
    zone = Column(Text, default="")  # JSON string [x1,y1,x2,y2]
    gallery_ids = Column(Text, default="")  # comma separated
    created_at = Column(DateTime, default=datetime.utcnow)


class Event(Base):
    __tablename__ = "events"
    id = Column(Integer, primary_key=True, index=True)
    camera_id = Column(Integer, nullable=False, index=True)
    camera_name = Column(String(200), default="")
    person_id = Column(Integer, default=0)
    person_name = Column(String(200), default="")
    gallery_id = Column(Integer, default=0)
    # 主体类型：face | pet，用于前端区分展示
    subject_kind = Column(String(20), default="face")
    similarity = Column(Float, default=0.0)
    snapshot_path = Column(String(500), default="")
    # 告警视频片段（命中前后若干秒 MP4）
    video_path = Column(String(500), default="")
    # candidate | acknowledged | dismissed
    status = Column(String(50), default="candidate")
    note = Column(Text, default="")
    created_at = Column(DateTime, default=datetime.utcnow, index=True)


class AuditLog(Base):
    __tablename__ = "audit_logs"
    id = Column(Integer, primary_key=True, index=True)
    action = Column(String(100), nullable=False)
    detail = Column(Text, default="")
    created_at = Column(DateTime, default=datetime.utcnow, index=True)


class AppSetting(Base):
    """运行期可改的配置项（键值对，值为 JSON 文本）。

    目前用于告警通道配置：容器内 config.yaml 是只读挂载，无法从界面写回，
    因此以 config.yaml 作为初始值，界面保存后覆盖存到此处。
    """

    __tablename__ = "app_settings"
    id = Column(Integer, primary_key=True, index=True)
    key = Column(String(100), nullable=False, unique=True, index=True)
    value = Column(Text, default="")
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
