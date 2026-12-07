"""互照 API —— 全部数据本地，无外部调用。"""
from __future__ import annotations

import json
import logging
import os
import shutil
import time
import uuid
from datetime import datetime
from typing import List

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import Session

from . import gallery, models, schemas
from .config import settings
from .database import SessionLocal, init_db
from .events import cleanup as cleanup_events
from .notifiers import CHANNEL_FIELDS, dispatch_test, notifier_names, public_cfg, update_cfg
from .notifiers.feishu import FeishuNotifier
from .notifiers.telegram import TelegramNotifier
from .onvif import build_source_for_camera
from .recognition import engine, pet_engine
from .scan import hit_to_source, local_subnet, scan_network

logging.basicConfig(level=settings.log_level)
log = logging.getLogger("mutuallight.api")

init_db()

app = FastAPI(title="互照 API", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def _sync_streams_on_startup() -> None:
    """启动时把已启用的摄像头写回 go2rtc。

    go2rtc.yaml 是挂载文件，容器重建或配置被重置后会变回空模板，
    此时实时预览会一直黑屏（go2rtc 里没有 cam_N 流）。启动时补一次同步即可自愈。
    """
    db = SessionLocal()
    try:
        sync_go2rtc(db)
    except Exception as e:  # 同步失败不应阻止 API 启动
        log.warning("启动时同步 go2rtc 失败: %s", e)
    finally:
        db.close()


def audit(db: Session, action: str, detail: str = "") -> None:
    db.add(models.AuditLog(action=action, detail=detail))


@app.get("/api/health")
def health():
    return {"status": "ok", "engine": engine.name, "time": datetime.utcnow().isoformat()}


@app.get("/api/version")
def get_version():
    """当前运行的镜像版本，供界面显示与核对自动更新是否生效。

    version 由镜像构建期注入（OPENSIGHT_VERSION）；本地直接 build 时为 dev。
    """
    return {"version": settings.version, "build": settings.build}


@app.get("/api/config")
def get_config():
    return {
        "name": settings["general"]["name"],
        "notice_text": settings.get("notice_text", ""),
        "overlay_notice": settings["general"].get("overlay_notice", True),
        "threshold": settings["recognition"]["threshold"],
        "engine": engine.name,
        "pet_engine": pet_engine.name,
        # 只返回通道名，不返回 token / URL 等敏感配置
        "notifiers": notifier_names(),
    }


# ---------- 比对库 ----------
@app.get("/api/galleries", response_model=List[schemas.GalleryOut])
def list_galleries():
    db = SessionLocal()
    try:
        rows = db.query(models.Gallery).all()
        out = []
        for g in rows:
            cnt = db.query(models.Person).filter(models.Person.gallery_id == g.id).count()
            out.append(schemas.GalleryOut(
                id=g.id, name=g.name, description=g.description,
                kind=getattr(g, "kind", "face") or "face",
                created_at=g.created_at, person_count=cnt,
            ))
        return out
    finally:
        db.close()


@app.post("/api/galleries", response_model=schemas.GalleryOut)
def create_gallery(payload: schemas.GalleryCreate):
    db = SessionLocal()
    try:
        kind = payload.kind if payload.kind in ("face", "pet") else "face"
        g = models.Gallery(name=payload.name, description=payload.description, kind=kind)
        db.add(g)
        db.commit()
        db.refresh(g)
        audit(db, "gallery.create", f"{payload.name} [{kind}]")
        db.commit()
        return schemas.GalleryOut(id=g.id, name=g.name, description=g.description, kind=kind, created_at=g.created_at)
    finally:
        db.close()


@app.delete("/api/galleries/{gid}")
def delete_gallery(gid: int):
    db = SessionLocal()
    try:
        persons = db.query(models.Person).filter(models.Person.gallery_id == gid).all()
        for p in persons:
            gallery.delete_person(db, p.id)
        g = db.query(models.Gallery).filter(models.Gallery.id == gid).first()
        if not g:
            raise HTTPException(404, "库不存在")
        db.delete(g)
        audit(db, "gallery.delete", str(gid))
        db.commit()
        return {"ok": True}
    finally:
        db.close()


@app.get("/api/galleries/{gid}/persons", response_model=List[schemas.PersonOut])
def list_persons(gid: int):
    db = SessionLocal()
    try:
        return db.query(models.Person).filter(models.Person.gallery_id == gid).all()
    finally:
        db.close()


@app.post("/api/galleries/{gid}/persons", response_model=schemas.PersonOut)
async def add_person(gid: int, name: str, note: str = "", species: str = "", risk_ack: bool = False, file: UploadFile = File(...)):
    db = SessionLocal()
    try:
        if not db.query(models.Gallery).filter(models.Gallery.id == gid).first():
            raise HTTPException(404, "库不存在")
        ext = os.path.splitext(file.filename or "")[1].lower() or ".jpg"
        tmp = os.path.join(settings.gallery_dir, f"tmp_{uuid.uuid4().hex}{ext}")
        with open(tmp, "wb") as f:
            shutil.copyfileobj(file.file, f)
        try:
            p = gallery.add_person(db, gid, name, note, tmp, species=species)
            # 记录用户是否确认了导入风险警示，作为合规审计依据
            audit(db, "person.add", f"{gid}:{name} [risk_ack={'1' if risk_ack else '0'}]")
            db.commit()
            return schemas.PersonOut(
                id=p.id, gallery_id=p.gallery_id, name=p.name, note=p.note,
                species=getattr(p, "species", "") or "", created_at=p.created_at,
            )
        except ValueError as e:
            raise HTTPException(400, str(e))
        finally:
            if os.path.exists(tmp):
                os.remove(tmp)
    finally:
        db.close()


@app.delete("/api/persons/{pid}")
def delete_person(pid: int):
    db = SessionLocal()
    try:
        ok = gallery.delete_person(db, pid)
        if not ok:
            raise HTTPException(404, "人员不存在")
        audit(db, "person.delete", str(pid))
        db.commit()
        return {"ok": True}
    finally:
        db.close()


@app.get("/api/persons/{pid}/image")
def person_image(pid: int):
    db = SessionLocal()
    try:
        p = db.query(models.Person).filter(models.Person.id == pid).first()
        if not p or not p.image_path or not os.path.exists(p.image_path):
            raise HTTPException(404)
        return FileResponse(p.image_path)
    finally:
        db.close()


# ---------- 摄像头 ----------
@app.get("/api/cameras", response_model=List[schemas.CameraOut])
def list_cameras():
    db = SessionLocal()
    try:
        rows = db.query(models.Camera).all()
        out = []
        for c in rows:
            zone = json.loads(c.zone) if c.zone else None
            gids = [int(x) for x in (c.gallery_ids or "").split(",") if x.strip()]
            out.append(schemas.CameraOut(
                id=c.id, name=c.name, source=c.source, kind=c.kind,
                enabled=bool(c.enabled), username=c.username or "",
                onvif_port=c.onvif_port or 80, zone=zone, gallery_ids=gids,
            ))
        return out
    finally:
        db.close()


@app.post("/api/cameras", response_model=schemas.CameraOut)
def create_camera(payload: schemas.CameraCreate):
    db = SessionLocal()
    try:
        # ONVIF：把设备地址 + 凭据组装成 go2rtc 可识别的源；
        # RTSP/USB：凭据直接写在 URL 里，source 原样保存。
        final_source = build_source_for_camera(
            payload.source, payload.kind,
            payload.username, payload.password, payload.onvif_port,
        )
        c = models.Camera(
            name=payload.name,
            source=final_source,
            kind=payload.kind,
            username=payload.username,
            password=payload.password,
            onvif_port=payload.onvif_port,
            zone=json.dumps(payload.zone) if payload.zone else "",
            gallery_ids=",".join(str(x) for x in payload.gallery_ids),
            enabled=1,
        )
        db.add(c)
        db.commit()
        db.refresh(c)
        # 写入 go2rtc 配置
        sync_go2rtc(db)
        audit(db, "camera.add", payload.name)
        db.commit()
        return schemas.CameraOut(
            id=c.id, name=c.name, source=c.source, kind=c.kind,
            enabled=True, username=c.username, onvif_port=c.onvif_port,
            zone=payload.zone, gallery_ids=payload.gallery_ids,
        )
    finally:
        db.close()


@app.delete("/api/cameras/{cid}")
def delete_camera(cid: int):
    db = SessionLocal()
    try:
        c = db.query(models.Camera).filter(models.Camera.id == cid).first()
        if not c:
            raise HTTPException(404)
        db.delete(c)
        db.commit()
        sync_go2rtc(db)
        audit(db, "camera.delete", str(cid))
        db.commit()
        return {"ok": True}
    finally:
        db.close()


@app.post("/api/cameras/{cid}/toggle")
def toggle_camera(cid: int):
    db = SessionLocal()
    try:
        c = db.query(models.Camera).filter(models.Camera.id == cid).first()
        if not c:
            raise HTTPException(404)
        c.enabled = 0 if c.enabled else 1
        db.commit()
        # 暂停的摄像头不应继续占用 go2rtc 流；恢复时重新挂上
        sync_go2rtc(db)
        audit(db, "camera.toggle", f"{c.name} -> {'enabled' if c.enabled else 'paused'}")
        db.commit()
        return {"enabled": bool(c.enabled)}
    finally:
        db.close()


def sync_go2rtc(db: Session, push: bool = True) -> None:
    """把摄像头写入 go2rtc 的 streams 配置（本地挂载文件），并立即推给运行中的 go2rtc。

    只同步已启用的摄像头：暂停的摄像头不写入，避免继续占用流资源。

    注意：go2rtc 不会热加载挂载的配置文件，光写文件必须重启 go2rtc 才生效，
    容器重建后实时预览会一直黑屏。所以写完文件再走一次 go2rtc 的 HTTP API
    （增/删流），让改动立即生效；API 不可用时只写文件，不影响其他功能。

    push=False 时只写文件、不碰运行中的 go2rtc——单测必须用它，
    否则测试里的假摄像头会被推进真实的 go2rtc 并被其持久化回配置文件。
    """
    path = os.getenv("OPENSIGHT_GO2RTC_CONFIG", "/config/go2rtc.yaml")
    if not os.path.exists(os.path.dirname(path)):
        return
    wanted: dict[str, str] = {}
    try:
        import yaml
        cfg = {}
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8") as f:
                cfg = yaml.safe_load(f) or {}
        # 注意：yaml 里 `streams:` 只有注释时 safe_load 得到 None，
        # setdefault 会返回 None 而不是新建 dict，必须显式判空。
        streams = cfg.get("streams")
        if not isinstance(streams, dict):
            streams = {}
            cfg["streams"] = streams
        streams.clear()
        for c in db.query(models.Camera).filter(models.Camera.enabled == 1).all():
            key = f"cam_{c.id}"
            streams[key] = c.source
            wanted[key] = c.source
        with open(path, "w", encoding="utf-8") as f:
            yaml.safe_dump(cfg, f, allow_unicode=True)
    except Exception as e:
        log.warning("同步 go2rtc 配置失败（只读挂载时可忽略）: %s", e)
        return
    if push and os.getenv("OPENSIGHT_GO2RTC_PUSH", "1") != "0":
        _push_streams_to_go2rtc(wanted)


def _push_streams_to_go2rtc(wanted: dict[str, str]) -> None:
    """让运行中的 go2rtc 立即与期望的流列表一致（尽力而为，失败只记日志）。"""
    base = settings.go2rtc_api.rstrip("/")
    try:
        import httpx

        with httpx.Client(timeout=5) as client:
            live: dict = {}
            # go2rtc 可能还没起来（容器编排顺序），重试几次再放弃
            for attempt in range(5):
                try:
                    current = client.get(f"{base}/api/streams")
                    if current.status_code == 200:
                        live = current.json() or {}
                        break
                except Exception:
                    pass
                time.sleep(1.5 * (attempt + 1))
            else:
                log.warning("go2rtc 暂不可达（%s），流配置已写入文件，重启 go2rtc 后生效", base)
                return
            for name in live:
                if name not in wanted:
                    client.delete(f"{base}/api/streams", params={"src": name})
            for name, src in wanted.items():
                cur = (live.get(name) or {}).get("producers") or []
                if any(p.get("url") == src for p in cur):
                    continue
                if name in live:
                    client.delete(f"{base}/api/streams", params={"src": name})
                # 实测 go2rtc 用 name 指定流名；dst 参数会被忽略，流会被命名为 src 本身
                client.put(f"{base}/api/streams", params={"src": src, "name": name})
    except Exception as e:
        log.warning("推送流到 go2rtc 失败（重启 go2rtc 后生效）: %s", e)


@app.get("/api/onvif/discover", response_model=List[schemas.OnvifDeviceOut])
def discover_onvif(
    username: str = "",
    password: str = "",
    port: int = 80,
    timeout: int = 3,
):
    """局域网 ONVIF 设备发现（需 onvif-zeep）。

    携带凭据：多数设备在 GetDeviceInfo / GetStreamUri 时需要 WS-UsernameToken 认证，
    因此把前端填的账号密码透传给 ONVIFCamera。仍发现不了时建议改用 go2rtc WebUI
    的 ONVIF 自动发现（需 host 网络），或直接用 RTSP 地址添加。
    """
    out = []
    try:
        from onvif import ONVIFCamera  # type: ignore
        import socket
        local = socket.gethostbyname(socket.gethostname())
        prefix = ".".join(local.split(".")[:3])
        for last in range(2, 60):
            addr = f"{prefix}.{last}"
            try:
                cam = ONVIFCamera(
                    addr, port, username or "", password or "",
                    no_cache=True, timeout=max(1, min(timeout, 5)),
                )
                info = cam.get_device_info()
                media = cam.create_media_service()
                profiles = media.GetProfiles()
                stream = media.GetStreamUri({
                    "StreamSetup": {"Stream": "RTP-Unicast", "Transport": "UDP"},
                    "ProfileToken": profiles[0].token,
                })
                out.append(schemas.OnvifDeviceOut(
                    address=addr, port=port,
                    manufacturer=getattr(info, "Manufacturer", ""),
                    model=getattr(info, "Model", ""),
                    rtsp_url=stream.Uri if stream else "",
                ))
            except Exception:
                continue
    except ImportError:
        log.warning("onvif-zeep 未安装，ONVIF 发现不可用")
    return out


# ---------- 局域网扫描（自动识别网段 / 指定 IP 段） ----------
@app.get("/api/scan/subnet")
def scan_subnet():
    """返回自动推断的本机网段，供前端预填扫描目标。"""
    return {"subnet": local_subnet()}


@app.post("/api/scan", response_model=schemas.ScanResult)
def scan_cameras(payload: schemas.ScanRequest):
    """并发扫描网段，探测 ONVIF / RTSP 摄像头。

    只读探测，不会添加任何摄像头；结果供前端勾选后调用批量添加。
    """
    started = time.time()
    try:
        hits, scanned = scan_network(
            payload.target, payload.username, payload.password,
            timeout=payload.timeout, concurrency=payload.concurrency,
            protocols=payload.protocols,
        )
    except ValueError as e:
        raise HTTPException(400, str(e))
    except Exception as e:
        log.exception("扫描失败")
        raise HTTPException(500, f"扫描失败: {e}")

    devices = []
    for h in hits:
        label = " ".join(x for x in (h.manufacturer, h.model) if x).strip()
        devices.append(schemas.ScanDeviceOut(
            address=h.address, port=h.port, protocol=h.protocol,
            manufacturer=h.manufacturer, model=h.model,
            rtsp_url=h.rtsp_url,
            source=hit_to_source(h, payload.username, payload.password),
            needs_auth=h.needs_auth,
            name=label or f"{h.protocol.upper()} {h.address}",
        ))
    return schemas.ScanResult(
        subnet=payload.target.strip() or local_subnet(),
        scanned=scanned, devices=devices, elapsed=round(time.time() - started, 2),
    )


@app.post("/api/cameras/bulk", response_model=List[schemas.CameraOut])
def bulk_create_cameras(payload: schemas.BulkCameraRequest):
    """批量添加摄像头（扫描结果一键导入）。单条失败不影响其他条目。"""
    db = SessionLocal()
    created: list[schemas.CameraOut] = []
    try:
        for item in payload.cameras:
            try:
                final_source = build_source_for_camera(
                    item.source, item.kind, item.username, item.password, item.onvif_port,
                )
                c = models.Camera(
                    name=item.name or f"{item.kind.upper()} {item.source}",
                    source=final_source, kind=item.kind,
                    username=item.username, password=item.password,
                    onvif_port=item.onvif_port,
                    gallery_ids=",".join(str(x) for x in payload.gallery_ids),
                    enabled=1,
                )
                db.add(c)
                db.commit()
                db.refresh(c)
                audit(db, "camera.add", f"{c.name} [bulk scan]")
                db.commit()
                created.append(schemas.CameraOut(
                    id=c.id, name=c.name, source=c.source, kind=c.kind,
                    enabled=True, username=c.username, onvif_port=c.onvif_port,
                    zone=None, gallery_ids=payload.gallery_ids,
                ))
            except Exception as e:
                log.warning("批量添加摄像头 %s 失败: %s", item.name, e)
                db.rollback()
        if created:
            sync_go2rtc(db)
        return created
    finally:
        db.close()


# ---------- 事件 ----------
@app.get("/api/events", response_model=List[schemas.EventOut])
def list_events(limit: int = 100, status: str = ""):
    db = SessionLocal()
    try:
        q = db.query(models.Event)
        if status:
            q = q.filter(models.Event.status == status)
        rows = q.order_by(models.Event.created_at.desc()).limit(limit).all()
        out = []
        for e in rows:
            url = ""
            if e.snapshot_path and os.path.exists(e.snapshot_path):
                url = "/api/snapshots/" + os.path.basename(e.snapshot_path)
            video_url = ""
            if getattr(e, "video_path", "") and os.path.exists(e.video_path):
                video_url = "/api/videos/" + os.path.basename(e.video_path)
            out.append(schemas.EventOut(
                id=e.id, camera_id=e.camera_id, camera_name=e.camera_name,
                person_id=e.person_id, person_name=e.person_name,
                gallery_id=e.gallery_id,
                subject_kind=getattr(e, "subject_kind", "face") or "face",
                similarity=e.similarity,
                snapshot_url=url, video_url=video_url, status=e.status, note=e.note,
                created_at=e.created_at,
            ))
        return out
    finally:
        db.close()


@app.post("/api/events/{eid}/status")
def update_event_status(eid: int, payload: schemas.EventUpdate):
    if payload.status not in ("candidate", "acknowledged", "dismissed"):
        raise HTTPException(400, "status 仅支持 candidate / acknowledged / dismissed")
    db = SessionLocal()
    try:
        e = db.query(models.Event).filter(models.Event.id == eid).first()
        if not e:
            raise HTTPException(404)
        e.status = payload.status
        e.note = payload.note
        audit(db, "event.status", f"{eid} -> {payload.status}")
        db.commit()
        return {"ok": True, "status": e.status}
    finally:
        db.close()


@app.post("/api/notifications/test")
def test_notifications(channel: str = ""):
    """发送一条测试消息，用于验证配置。

    channel 为空时测试所有已启用通道；指定通道名时只测该通道。
    返回 {channel: "ok" | "error: ..."}，未启用时为空对象。
    """
    if channel and channel not in CHANNEL_FIELDS:
        raise HTTPException(400, f"未知通道: {channel}")
    return dispatch_test(only=channel)


@app.get("/api/notifications")
def get_notifications():
    """返回各告警通道配置（敏感字段脱敏）与字段定义，供界面渲染表单。"""
    return {
        "channels": public_cfg(),
        "fields": CHANNEL_FIELDS,
        "active": notifier_names(),
    }


@app.post("/api/notifications/telegram/discover")
def telegram_discover(payload: dict):
    """列出最近给该 Telegram 机器人发过消息的会话，供界面一键选 chat_id。

    用界面上填的 token 立即查询，无需先保存；全程本机出站，不需要域名。
    """
    token = str((payload or {}).get("bot_token", "") or "").strip()
    if not token:
        raise HTTPException(400, "请先填写 Bot Token")
    # 用户可能直接粘贴了带空格的整段文本，提取出 token
    if " " in token:
        token = token.split()[-1].strip()
    n = TelegramNotifier({"bot_token": token})
    try:
        chats = n.discover_chats()
    except Exception as e:
        raise HTTPException(400, f"获取失败：{n.redact(str(e))}")
    bot: dict = {}
    try:
        bot = n.get_me()
    except Exception as e:
        log.warning("Telegram getMe 失败: %s", n.redact(str(e)))
    # 没有会话不算错误：把机器人身份一并返回，界面据此给出可点击的对话入口
    return {"chats": chats, "bot": bot}


@app.post("/api/notifications/feishu/discover")
def feishu_discover(payload: dict):
    """列出该飞书自建应用机器人所在的群，供界面一键选 chat_id。

    用界面上填的 App ID / App Secret 立即查询，无需先保存；全程本机出站。
    前提：应用已开启机器人能力、已开通 im:chat（或 im:chat:readonly）权限并发布版本，
    且机器人已被拉进至少一个群（官方接口不返回单聊）。
    """
    app_id = str((payload or {}).get("app_id", "") or "").strip()
    app_secret = str((payload or {}).get("app_secret", "") or "").strip()
    if not app_id or not app_secret:
        raise HTTPException(400, "请先填写 App ID 和 App Secret")
    n = FeishuNotifier({"app_id": app_id, "app_secret": app_secret})
    try:
        chats = n.discover_chats()
    except Exception as e:
        raise HTTPException(400, f"获取失败：{n.redact(str(e))}")
    return {"chats": chats}


@app.put("/api/notifications")
def put_notifications(payload: dict):
    """保存界面提交的告警通道配置（写入本地数据库，立即生效）。

    payload 形如 {"telegram": {"enabled": true, "bot_token": "...", "chat_id": "..."}}
    敏感字段传空串或掩码表示"不修改原值"。
    """
    if not isinstance(payload, dict):
        raise HTTPException(400, "请求体应为各通道配置对象")
    unknown = [k for k in payload if k not in CHANNEL_FIELDS]
    if unknown:
        raise HTTPException(400, f"未知通道: {', '.join(unknown)}")
    update_cfg(payload)
    db = SessionLocal()
    try:
        audit(db, "notifications.update", ", ".join(sorted(payload.keys())))
        db.commit()
    finally:
        db.close()
    return {
        "ok": True,
        "channels": public_cfg(),
        "active": notifier_names(),
    }


@app.post("/api/events/cleanup")
def cleanup_events_now():
    db = SessionLocal()
    try:
        n = cleanup_events(db)
        return {"removed": n}
    finally:
        db.close()


os.makedirs(settings.snapshot_dir, exist_ok=True)
app.mount("/api/snapshots", StaticFiles(directory=settings.snapshot_dir), name="snapshots")
app.mount("/api/videos", StaticFiles(directory=settings.video_dir), name="videos")


# ---------- 数据治理 ----------
@app.get("/api/audit")
def audit_logs(limit: int = 100):
    db = SessionLocal()
    try:
        rows = db.query(models.AuditLog).order_by(models.AuditLog.created_at.desc()).limit(limit).all()
        return [{"action": r.action, "detail": r.detail, "time": r.created_at.isoformat()} for r in rows]
    finally:
        db.close()


@app.post("/api/privacy/purge-all")
def purge_all(confirm: str = ""):
    """一键清除所有比对库、快照与事件（需 confirm=DELETE）。"""
    if confirm != "DELETE":
        raise HTTPException(400, "需提供 confirm=DELETE 以确认")
    db = SessionLocal()
    try:
        for p in db.query(models.Person).all():
            gallery.delete_person(db, p.id)
        db.query(models.Event).delete()
        db.query(models.Gallery).delete()
        audit(db, "privacy.purge", "all data purged")
        db.commit()
        for d in (settings.snapshot_dir, settings.video_dir):
            for f in os.listdir(d):
                try:
                    os.remove(os.path.join(d, f))
                except OSError:
                    pass
        return {"ok": True}
    finally:
        db.close()


# 静态前端（若由同源提供）
web_dist = os.getenv("OPENSIGHT_WEB_DIST", "")
if web_dist and os.path.exists(web_dist):
    app.mount("/", StaticFiles(directory=web_dist, html=True), name="web")
