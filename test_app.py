import os
os.environ["HF_ENDPOINT"] = "https://hf-mirror.com"
from fastapi import FastAPI,Request,Depends, HTTPException,Query
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import create_engine,func
from sqlalchemy.orm import sessionmaker, declarative_base,Session
from fastapi.templating import Jinja2Templates
from fastapi.responses import HTMLResponse,JSONResponse
from database import  DataRecord,Crop
from pydantic import BaseModel

import uvicorn

from knowledge_base import KnowledgeBase
# from rag_engine import RAGEngine
# from chat_manager import ChatManager


import uuid

app = FastAPI()
# CORS
# 跨域配置
origins = ['*']
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 1️⃣ 数据库连接
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
print(BASE_DIR)
INSTANCE_DIR = os.path.join(BASE_DIR, "instance")
print(INSTANCE_DIR)
os.makedirs(INSTANCE_DIR, exist_ok=True)
DB_PATH = os.path.join(INSTANCE_DIR, "agri_data.db")

SQLALCHEMY_DATABASE_URL = f"sqlite:///{DB_PATH}"
engine = create_engine(
    SQLALCHEMY_DATABASE_URL,
    connect_args={"check_same_thread": False}  # SQLite 专用
)
# 2️⃣ ORM Base
Base = declarative_base()
# 3️⃣ Session
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
# 4️⃣ 依赖注入（FastAPI）
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

# ===== 初始化Bot =====
print("🚀 初始化AgriChatBot...")
kb = KnowledgeBase()
# rag = RAGEngine(kb)
# chat_managers = {}

# def get_chat_manager(request: Request):
#     """
#     获取当前用户的 ChatManager。
#     FastAPI 没有 Flask session，这里用 request.state 或 header/token 来区分用户。
#     简单示例：如果 request 没有 user_id，就生成一个随机 UUID。
#     """
#     # 从请求中获取 user_id（可以从 cookie、header 或 query 参数）
#     user_id = request.cookies.get("user_id")
#     if not user_id:
#         user_id = str(uuid.uuid4())  # 随机生成
#         # 可以在响应里设置 cookie，或者客户端自己传回
#         # response.set_cookie(key="user_id", value=user_id)

#     # 如果没有对应 ChatManager，则创建
#     if user_id not in chat_managers:
#         chat_managers[user_id] = ChatManager()

#     return chat_managers[user_id]


templates = Jinja2Templates(directory="templates")
# ===== 页面路由 =====
@app.get("/", response_class=HTMLResponse)
def home(request: Request):
    """首页 - 欢迎页"""
    return templates.TemplateResponse("home.html", {"request": request})

@app.get("/chat", response_class=HTMLResponse)
def chat(request: Request):
    """AI问答页面"""
    return templates.TemplateResponse("chat.html", {"request": request})

@app.get("/crops", response_class=HTMLResponse)
def crops(request: Request):
    """作物管理页面"""
    return templates.TemplateResponse("crops.html", {"request": request})

@app.get("/records", response_class=HTMLResponse)
def records(request: Request):
    """数据记录页面"""
    return templates.TemplateResponse("records.html", {"request": request})

@app.get("/analysis", response_class=HTMLResponse)
def analysis(request: Request):
    """智能分析页面"""
    return templates.TemplateResponse("analysis.html", {"request": request})

@app.get("/knowledge", response_class=HTMLResponse)
def knowledge(request: Request):
    """知识库管理页面"""
    return templates.TemplateResponse("knowledge.html", {"request": request})

if __name__ == '__main__':

    Base.metadata.create_all(bind=engine)
    print("✅ 数据库表已创建")

    # # 加载示例数据
    # if kb.collection.count() == 0:
    #     print("📚 加载示例数据...")
    #     sample_docs = [
    #         {
    #             "content": "小麦的播种时间一般在10月下旬到11月上旬。北方地区可适当提前到10月中旬，南方地区可延迟到11月中旬。播种深度控制在3-5厘米。",
    #             "crop": "小麦",
    #             "topic": "播种",
    #             "source": "农业技术手册"
    #         },
    #         {
    #             "content": "小麦的施肥分为基肥和追肥。基肥在播种前施入，每亩施用有机肥2000-3000公斤，配合氮磷钾复合肥30-40公斤。追肥在返青期施用，每亩追施尿素10-15公斤。",
    #             "crop": "小麦",
    #             "topic": "施肥",
    #             "source": "农业技术手册"
    #         },
    #         {
    #             "content": "小麦赤霉病主要在抽穗扬花期发生，是小麦的主要病害之一。防治方法：在始花期和盛花期各喷药一次，可用50%多菌灵可湿性粉剂或25%戊唑醇乳油。注意用药安全。",
    #             "crop": "小麦",
    #             "topic": "病害",
    #             "source": "病虫害防治指南"
    #         },
    #         {
    #             "content": "水稻的种植分为三个阶段：育秧、插秧和田间管理。育秧期约30-35天，插秧时秧龄不宜超过40天。插秧深度2-3厘米，行株距30×15厘米。",
    #             "crop": "水稻",
    #             "topic": "种植",
    #             "source": "水稻栽培技术"
    #         },
    #         {
    #             "content": "水稻病虫害主要包括稻瘟病、纹枯病和稻飞虱。稻瘟病在分蘖期和孕穗期易发，可用三环唑或稻瘟灵防治。稻飞虱可用吡虫啉或噻嗪酮防治。",
    #             "crop": "水稻",
    #             "topic": "病害",
    #             "source": "病虫害防治指南"
    #         },
    #     ]
    #     kb.add_documents_batch(sample_docs)
        # print(f"✅ 已加载 {len(sample_docs)} 个示例文档")
    
    print("\n" + "="*60)
    print("🌾 农业智能管理系统已启动")
    print("📍 访问地址：http://localhost:5000")
    print("="*60 + "\n")

    uvicorn.run(app, host="0.0.0.0", port=8000)