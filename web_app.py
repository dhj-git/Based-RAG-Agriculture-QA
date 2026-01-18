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
from rag_engine import RAGEngine
from chat_manager import ChatManager


import uuid

app = FastAPI()
# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 1️⃣ 数据库连接
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INSTANCE_DIR = os.path.join(BASE_DIR, "instance")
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
# print("🚀 初始化AgriChatBot...")
kb = KnowledgeBase()
rag = RAGEngine(kb)
chat_managers = {}

def get_chat_manager(request: Request):
    """
    获取当前用户的 ChatManager。
    FastAPI 没有 Flask session，这里用 request.state 或 header/token 来区分用户。
    简单示例：如果 request 没有 user_id，就生成一个随机 UUID。
    """
    # 从请求中获取 user_id（可以从 cookie、header 或 query 参数）
    user_id = request.cookies.get("user_id")
    if not user_id:
        user_id = str(uuid.uuid4())  # 随机生成
        # 可以在响应里设置 cookie，或者客户端自己传回
        # response.set_cookie(key="user_id", value=user_id)

    # 如果没有对应 ChatManager，则创建
    if user_id not in chat_managers:
        chat_managers[user_id] = ChatManager()

    return chat_managers[user_id]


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

# ===== AI问答API =====
class AskRequest(BaseModel):
    question: str
@app.post("/api/ask")
async def api_ask(request: Request, data: AskRequest):
    """
    问答 API
    """
    try:
        question = data.question.strip()
        if not question:
            raise HTTPException(status_code=400, detail="问题不能为空")
        
        # 获取当前用户的 ChatManager
        user_id = request.cookies.get("user_id")
        if not user_id:
            user_id = str(uuid.uuid4())
            # 如果需要，可在响应中设置 cookie，或前端保存 user_id

        if user_id not in chat_managers:
            chat_managers[user_id] = ChatManager()
        
        chat = chat_managers[user_id]
        chat_history = chat.get_history()

        # 调用 RAG
        answer = rag.query(
            question=question,
            chat_history=chat_history,
            show_sources=False
        )

        chat.add_ai_message(question, answer)

        return JSONResponse({
            "success": True,
            "question": question,
            "answer": answer
        })

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    
@app.post("/api/clear_history")
async def api_clear_history(request: Request):
    """清空对话历史"""
    try:
        chat = get_chat_manager(request)
        chat.clear_history()
        return JSONResponse({"success": True, "message": "对话历史已清空"})
    except Exception as e:
        return HTTPException(status_code=500, detail=str(e))
    
# ===== 作物管理API =====
@app.get("/api/crops")
def api_get_crops(db: Session = Depends(get_db)):
    """
    获取所有作物
    """
    try:
        crops_list = db.query(Crop).order_by(Crop.created_at.desc()).all()
        return {
            "success": True,
            "crops": [c.to_dict() for c in crops_list],
            "total": len(crops_list)
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    
class CropCreate(BaseModel):
    crop_type: str
    field_name: str
    variety: str = ""
    area: float | None = None
    planting_date: str = ""
    status: str = "生长中"
    notes: str = ""
@app.post("/api/crops")
def api_add_crop(crop_data: CropCreate, db: Session = Depends(get_db)):
    """添加作物"""
    try:
        # 生成 crop_id
        existing_count = db.query(Crop).filter(Crop.crop_type == crop_data.crop_type).count()
        crop_id = f"{crop_data.crop_type}_{existing_count + 1:03d}"

        new_crop = Crop(
            crop_id=crop_id,
            crop_type=crop_data.crop_type,
            field_name=crop_data.field_name,
            variety=crop_data.variety,
            area=crop_data.area,
            planting_date=crop_data.planting_date,
            status=crop_data.status,
            notes=crop_data.notes
        )

        db.add(new_crop)
        db.commit()
        db.refresh(new_crop)  # 刷新 ORM 对象，确保 id 等生成值可用

        return {
            "success": True,
            "message": "作物添加成功",
            "crop": new_crop.to_dict()
        }

    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=str(e))
    
@app.get("/api/crops/{crop_id}")
def api_get_crop(crop_id: int, db: Session = Depends(get_db)):
    """
    获取单个作物详情以及对应的所有记录
    """
    try:
        crop = db.query(Crop).filter(Crop.id == crop_id).first()
        if not crop:
            raise HTTPException(status_code=404, detail="作物未找到")
        # 获取该作物的所有记录
        records = (
            db.query(DataRecord)
            .filter(DataRecord.crop_db_id == crop_id)
            .order_by(DataRecord.date.desc())
            .all()
        )

        return {
            "success": True,
            "crop": crop.to_dict(),
            "records": [r.to_dict() for r in records]
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.put("/api/crops/{crop_id}")
async def api_update_crop(crop_id: int, request: Request, db: Session = Depends(get_db)):
    """
    更新作物信息
    """
    try:
        crop = db.query(Crop).filter(Crop.id == crop_id).first()
        if not crop:
            raise HTTPException(status_code=404, detail="作物未找到")

        data = await request.json()

        crop.field_name = data.get('field_name', crop.field_name)
        crop.variety = data.get('variety', crop.variety)
        crop.area = float(data['area']) if data.get('area') else crop.area
        crop.planting_date = data.get('planting_date', crop.planting_date)
        crop.status = data.get('status', crop.status)
        crop.notes = data.get('notes', crop.notes)

        db.commit()
        db.refresh(crop)  # 刷新对象，确保 to_dict() 返回最新数据

        return {
            "success": True,
            "message": "作物更新成功",
            "crop": crop.to_dict()
        }

    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=str(e))
    
@app.delete("/api/crops/{crop_id}")
def api_delete_crop(crop_id: int, db: Session = Depends(get_db)):
    """
    删除作物及其所有关联记录
    """
    try:
        crop = db.query(Crop).filter(Crop.id == crop_id).first()
        if not crop:
            raise HTTPException(status_code=404, detail="作物未找到")

        # 删除作物，cascade 会自动删除关联的 DataRecord
        db.delete(crop)
        db.commit()

        return {
            "success": True,
            "message": f"作物已删除"
        }

    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=str(e))

# ===== 数据记录API =====
app.get("/api/records")
def api_get_records(db: Session = Depends(get_db)):
    """
    获取所有数据记录
    """
    try:
        records = db.query(DataRecord).order_by(DataRecord.date.desc()).all()
        return {
            "success": True,
            "records": [r.to_dict() for r in records],
            "total": len(records)
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    
@app.post("/api/records")
async def api_add_record(request: Request, db: Session = Depends(get_db)):
    """
    添加记录（新版 - 支持作物管理）
    """
    try:
        data = await request.json()

        # 获取 crop_db_id
        crop_db_id = data.get('crop_db_id')
        if not crop_db_id:
            raise HTTPException(status_code=400, detail="请选择作物")

        # 验证作物是否存在
        crop = db.query(Crop).filter(Crop.id == crop_db_id).first()
        if not crop:
            raise HTTPException(status_code=404, detail="作物不存在")

        new_record = DataRecord(
            crop_db_id=crop_db_id,
            crop_name=crop.crop_type,  # 冗余字段
            date=data['date'],
            record_type=data.get('record_type', '环境'),
            temperature=float(data['temperature']) if data.get('temperature') else None,
            humidity=float(data['humidity']) if data.get('humidity') else None,
            notes=data.get('notes', '')
        )

        db.add(new_record)
        db.commit()
        db.refresh(new_record)  # 刷新对象，保证 to_dict() 返回最新数据

        return {
            "success": True,
            "message": "记录添加成功",
            "record": new_record.to_dict()
        }

    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=str(e))
    
@app.delete("/api/records/{record_id}")
def api_delete_record(record_id: int, db: Session = Depends(get_db)):
    """
    删除记录
    """
    try:
        record = db.query(DataRecord).filter(DataRecord.id == record_id).first()
        if not record:
            raise HTTPException(status_code=404, detail=f"记录 {record_id} 未找到")

        db.delete(record)
        db.commit()

        return {
            "success": True,
            "message": f"记录 {record_id} 已删除"
        }

    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=str(e))
    
# ===== 智能分析API =====

@app.post("/api/analysis/summary")
async def api_analysis_summary(request: Request, db: Session = Depends(get_db)):
    """
    AI分析数据记录并给出建议
    """
    try:
        data = await request.json()
        crop_name = data.get('crop_name', None)
        days = data.get('days', 7)

        # 查询记录
        query = db.query(DataRecord)
        if crop_name:
            query = query.filter(DataRecord.crop_name == crop_name)
        records = query.order_by(DataRecord.date.desc()).limit(days).all()

        if not records:
            raise HTTPException(status_code=404, detail="没有找到相关记录")

        # 将记录转换为文本
        records_text = "\n\n".join([f"记录{i+1}:\n{r.to_text()}" for i, r in enumerate(records)])

        # 构建分析 Prompt
        analysis_prompt = f"""
你是农宝🌾，一位专业的农业数据分析师。

以下是用户最近{days}天记录的{crop_name if crop_name else '作物'}数据：

{records_text}

请分析这些数据并提供：
1. **数据总结**：温度、湿度的变化趋势
2. **潜在问题**：根据数据发现可能的问题（如温度异常、湿度不适等）
3. **专业建议**：针对性的管理建议（施肥、灌溉、病虫害预防等）
4. **风险提示**：需要注意的风险点

要求：
- 语言通俗易懂
- 结构清晰，分点说明
- 300-500字
- 适当使用emoji

请开始分析：
"""

        # 调用 AI 生成分析
        chat = get_chat_manager(request)
        response = rag.llm.invoke(analysis_prompt)
        analysis_result = response.content

        return {
            "success": True,
            "crop_name": crop_name,
            "days": days,
            "records_count": len(records),
            "analysis": analysis_result
        }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    
@app.post("/api/analysis/ask_about_records")
async def api_ask_about_records(request: Request, db: Session = Depends(get_db)):
    """
    基于记录数据回答问题
    """
    try:
        data = await request.json()
        question = data.get('question', '').strip()
        crop_name = data.get('crop_name', None)

        if not question:
            raise HTTPException(status_code=400, detail="问题不能为空")

        # 获取相关记录
        query = db.query(DataRecord)
        if crop_name:
            query = query.filter(DataRecord.crop_name == crop_name)
        records = query.order_by(DataRecord.date.desc()).limit(10).all()

        if not records:
            # 如果没有记录，用普通 RAG 回答
            chat = get_chat_manager(request)
            answer = rag.query(question, chat_history=chat.get_history())
        else:
            # 有记录，基于记录回答
            records_text = "\n\n".join([f"记录{i+1}:\n{r.to_text()}" for i, r in enumerate(records)])
            
            prompt = f"""
你是农宝🌾，用户想基于他的记录数据问你问题。

【用户的记录数据】
{records_text}

【用户问题】
{question}

【回答要求】
1. 优先基于记录数据回答
2. 如果记录数据不够，可以补充你的专业知识，但要说明
3. 语言通俗易懂，200-300字

请回答：
"""
            response = rag.llm.invoke(prompt)
            answer = response.content

        return {
            "success": True,
            "question": question,
            "answer": answer,
            "records_used": len(records) if records else 0
        }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    

# ===== 知识库管理API =====

@app.get("/api/documents")
def api_get_documents(limit: int = Query(50, ge=1)):
    """
    获取文档列表
    """
    try:
        docs = kb.list_documents(limit=limit)
        return {
            "success": True,
            "documents": docs,
            "total": kb.collection.count()
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/documents")
async def api_add_document(request: Request):
    """
    添加文档
    """
    try:
        data = await request.json()
        content = data.get('content', '').strip()
        crop = data.get('crop', '未分类')
        topic = data.get('topic', '未分类')
        source = data.get('source', 'Web添加')

        if not content:
            raise HTTPException(status_code=400, detail="文档内容不能为空")

        doc_id = kb.add_document(content, crop, topic, source)

        return {
            "success": True,
            "message": "文档添加成功",
            "doc_id": doc_id
        }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    
@app.delete("/api/documents/{doc_id}")
def api_delete_document(doc_id: str):
    """
    删除文档
    """
    try:
        kb.delete_document(doc_id)
        return {
            "success": True,
            "message": f"文档 {doc_id} 已删除"
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/documents/stats")
def api_documents_stats():
    """
    获取知识库统计信息
    """
    try:
        stats = kb.get_stats()
        return {
            "success": True,
            "total": stats['total'],
            "crops": stats['crops'],
            "topics": stats['topics']
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    
@app.post("/api/search")
async def api_search(request: Request):
    """
    搜索文档
    """
    try:
        data = await request.json()
        query = data.get('query', '').strip()
        n_results = data.get('n_results', 20)

        if not query:
            raise HTTPException(status_code=400, detail="搜索关键词不能为空")

        results = kb.search(query, n_results=n_results)

        return {
            "success": True,
            "results": results
        }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    
# ===== 综合统计API =====

@app.get("/api/stats")
def api_stats(request: Request, db: Session = Depends(get_db)):
    """
    获取系统统计信息
    """
    try:
        # 知识库统计
        kb_stats = kb.get_stats()

        # ChatManager 统计
        chat = get_chat_manager(request)
        chat_summary = chat.get_summary()

        # 数据记录统计
        total_records = db.query(DataRecord).count()
        crops_query = db.query(
            DataRecord.crop_name,
            func.count(DataRecord.id)
        ).group_by(DataRecord.crop_name).all()

        return {
            "success": True,
            "knowledge_base": {
                "total": kb_stats['total'],
                "crops": kb_stats['crops'],
                "topics": kb_stats['topics']
            },
            "chat": chat_summary,
            "records": {
                "total": total_records,
                "by_crop": {crop: count for crop, count in crops_query}
            }
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# ===== 主程序 =====

if __name__ == '__main__':

    Base.metadata.create_all(bind=engine)
    print("✅ 数据库表已创建")

    # 加载示例数据
    if kb.collection.count() == 0:
        print("📚 加载示例数据...")
        sample_docs = [
            {
                "content": "小麦的播种时间一般在10月下旬到11月上旬。北方地区可适当提前到10月中旬，南方地区可延迟到11月中旬。播种深度控制在3-5厘米。",
                "crop": "小麦",
                "topic": "播种",
                "source": "农业技术手册"
            },
            {
                "content": "小麦的施肥分为基肥和追肥。基肥在播种前施入，每亩施用有机肥2000-3000公斤，配合氮磷钾复合肥30-40公斤。追肥在返青期施用，每亩追施尿素10-15公斤。",
                "crop": "小麦",
                "topic": "施肥",
                "source": "农业技术手册"
            },
            {
                "content": "小麦赤霉病主要在抽穗扬花期发生，是小麦的主要病害之一。防治方法：在始花期和盛花期各喷药一次，可用50%多菌灵可湿性粉剂或25%戊唑醇乳油。注意用药安全。",
                "crop": "小麦",
                "topic": "病害",
                "source": "病虫害防治指南"
            },
            {
                "content": "水稻的种植分为三个阶段：育秧、插秧和田间管理。育秧期约30-35天，插秧时秧龄不宜超过40天。插秧深度2-3厘米，行株距30×15厘米。",
                "crop": "水稻",
                "topic": "种植",
                "source": "水稻栽培技术"
            },
            {
                "content": "水稻病虫害主要包括稻瘟病、纹枯病和稻飞虱。稻瘟病在分蘖期和孕穗期易发，可用三环唑或稻瘟灵防治。稻飞虱可用吡虫啉或噻嗪酮防治。",
                "crop": "水稻",
                "topic": "病害",
                "source": "病虫害防治指南"
            },
        ]
        kb.add_documents_batch(sample_docs)
        print(f"✅ 已加载 {len(sample_docs)} 个示例文档")
    
    print("\n" + "="*60)
    print("🌾 农业智能管理系统已启动")
    print("📍 访问地址：http://localhost:5000")
    print("="*60 + "\n")

    uvicorn.run("web_app:app", host="0.0.0.0", port=5000, reload=True)

