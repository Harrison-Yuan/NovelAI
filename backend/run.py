import uvicorn
import logging

# 配置日志
logging.basicConfig(
    level=logging.DEBUG,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

if __name__ == "__main__":
    try:
        logger.info("Starting server...")
        uvicorn.run("app.main:app", host="0.0.0.0", port=8000, reload=True, log_level="debug")
    except Exception as e:
        logger.error(f"Error starting server: {e}") 