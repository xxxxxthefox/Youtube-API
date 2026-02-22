import os
import re
import uuid
import shutil
import yt_dlp
import uvicorn
from fastapi import FastAPI, BackgroundTasks, HTTPException, Query, Body
from fastapi.responses import FileResponse
from fastapi.middleware.cors import CORSMiddleware
from typing import Dict, Optional

# --- إعداد المحرك (Engine Setup) ---

app = FastAPI(title="Universal Downloader API")

# سماح لكل شيء (CORS) للاتصال من أي مكان
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

STORAGE_DIR = "api_storage"
os.makedirs(STORAGE_DIR, exist_ok=True)

# --- الوظائف الأساسية (Core Logic) ---

def extract_youtube_url(text: str):
    """استخراج الرابط من النص كما في كودك الأصلي"""
    if not text: return None
    urls = re.findall(r"(https?://[^\s]+)", text)
    for url in urls:
        if any(x in url for x in ["youtu.be", "youtube.com", "m.youtube.com", "music.youtube.com"]):
            return url
    return None

def cleanup_job(file_path: str):
    """حذف الملفات والمجلدات فور انتهاء الرفع لضمان عدم انفجار السيرفر"""
    try:
        if os.path.exists(file_path):
            dir_path = os.path.dirname(file_path)
            os.remove(file_path)
            shutil.rmtree(dir_path, ignore_errors=True)
    except Exception as e:
        print(f"Cleanup Failed: {e}")

# --- نقطة الاتصال الموحدة (The Universal Endpoint) ---

@app.api_route("/download", methods=["GET", "POST"])
async def universal_downloader(
    background_tasks: BackgroundTasks,
    text: Optional[str] = Query(None),
    data: Optional[Dict] = Body(None)
):
    # دمج منطق الحصول على النص من GET أو POST
    input_text = text or (data.get("text") if data else None)
    
    if not input_text:
        raise HTTPException(status_code=400, detail="Text or URL is required")

    # استخراج الرابط وتجهيز المعرفات
    target_url = extract_youtube_url(input_text)
    if not target_url:
        raise HTTPException(status_code=400, detail="No valid YouTube URL found in text")

    job_id = str(uuid.uuid4())
    job_dir = os.path.join(STORAGE_DIR, job_id)
    os.makedirs(job_dir, exist_ok=True)
    
    # إعدادات التحميل (تدمج خياراتك الأصلية مع إعدادات الأداء)
    file_template = os.path.join(job_dir, "video.%(ext)s")
    ydl_opts = {
        "outtmpl": file_template,
        "format": "best[ext=mp4]/best",
        "noplaylist": True,
        "quiet": True,
        "retries": 5,
        "nocheckcertificate": True,
        "extractor_args": {
            "youtube": {
                "player_client": ["android"] # لتجاوز قيود يوتيوب
            }
        }
    }

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(target_url, download=True)
            file_path = ydl.prepare_filename(info)
            clean_title = re.sub(r'[^\w\s-]', '', info.get('title', 'video')).strip()

            # إرسال الملف (Stream) وحذفه تلقائياً بعد الانتهاء
            return FileResponse(
                path=file_path,
                filename=f"{clean_title}.mp4",
                media_type='video/mp4',
                background=background_tasks.add_task(cleanup_job, file_path)
            )

    except Exception as e:
        shutil.rmtree(job_dir, ignore_errors=True)
        raise HTTPException(status_code=500, detail=str(e))

if __name__ == "__main__":
    # التشغيل على كل الـ IPs المتاحة بالمنفذ 8000
    uvicorn.run(app, host="0.0.0.0", port=8000)
