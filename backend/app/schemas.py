"""Pydantic schemas."""
from __future__ import annotations

from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel


class GalleryCreate(BaseModel):
    name: str
    description: str = ""
    kind: str = "face"  # face | pet


class GalleryOut(BaseModel):
    id: int
    name: str
    description: str = ""
    kind: str = "face"
    created_at: Optional[datetime] = None
    person_count: int = 0

    model_config = {"from_attributes": True}


class PersonOut(BaseModel):
    id: int
    gallery_id: int
    name: str
    note: str = ""
    species: str = ""
    created_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


class CameraCreate(BaseModel):
    name: str
    source: str
    kind: str = "rtsp"
    # ONVIF 凭据（RTSP/USB 留空即可，凭据直接写在 URL 里）
    username: str = ""
    password: str = ""
    onvif_port: int = 80
    zone: Optional[List[float]] = None
    gallery_ids: List[int] = []


class CameraOut(BaseModel):
    id: int
    name: str
    source: str
    kind: str
    enabled: bool
    username: str = ""
    onvif_port: int = 80
    zone: Optional[List[float]] = None
    gallery_ids: List[int] = []

    model_config = {"from_attributes": True}


class EventOut(BaseModel):
    id: int
    camera_id: int
    camera_name: str = ""
    person_id: int = 0
    person_name: str = ""
    gallery_id: int = 0
    subject_kind: str = "face"
    similarity: float = 0.0
    snapshot_url: str = ""
    video_url: str = ""
    status: str = "candidate"
    note: str = ""
    created_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


class EventUpdate(BaseModel):
    # 仅允许三种复核状态，防止任意字符串写入数据库
    status: str = "acknowledged"
    note: str = ""


class OnvifDeviceOut(BaseModel):
    address: str
    port: int
    manufacturer: str = ""
    model: str = ""
    rtsp_url: str = ""


# ---------- 局域网扫描 ----------
class ScanRequest(BaseModel):
    target: str = ""              # CIDR / IP 范围 / 单 IP；空=自动识别本机网段
    username: str = ""
    password: str = ""
    port: int = 80                # ONVIF 端口提示（扫描仍会覆盖常见端口）
    timeout: float = 1.0
    concurrency: int = 64
    protocols: List[str] = ["onvif", "rtsp"]


class ScanDeviceOut(BaseModel):
    address: str
    port: int
    protocol: str
    manufacturer: str = ""
    model: str = ""
    rtsp_url: str = ""
    source: str = ""
    needs_auth: bool = False
    name: str = ""                # 建议名称，供批量添加预填


class ScanResult(BaseModel):
    subnet: str                   # 实际扫描的网段/目标
    scanned: int
    devices: List[ScanDeviceOut] = []
    elapsed: float = 0.0


class BulkCameraItem(BaseModel):
    name: str
    source: str
    kind: str
    username: str = ""
    password: str = ""
    onvif_port: int = 80


class BulkCameraRequest(BaseModel):
    cameras: List[BulkCameraItem]
    gallery_ids: List[int] = []
