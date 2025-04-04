from fastapi import FastAPI
import uvicorn

# 创建一个简单的FastAPI应用
app = FastAPI(title="Test App")

@app.get("/")
async def root():
    return {"message": "Hello World"}

@app.get("/health")
async def health():
    return {"status": "ok"}

if __name__ == "__main__":
    # 启动服务
    uvicorn.run("test_app:app", host="127.0.0.1", port=9000)