/**
 * 后端管理器
 * 
 * 负责启动和管理 FastAPI 后端服务（子进程）
 * 参考 Cursor 的架构：在 Electron 中启动本地服务
 */

const { spawn } = require('child_process');
const path = require('path');
const { app } = require('electron');
const os = require('os');

class BackendManager {
  constructor() {
    this.process = null;
    this.port = 8888;
    this.isReady = false;
  }

  /**
   * 启动后端服务
   */
  start() {
    return new Promise((resolve, reject) => {
      console.log('🚀 启动后端服务...');

      // 获取 Python 路径
      const pythonPath = this.getPythonPath();
      
      // 后端代码路径
      const backendPath = this.getBackendPath();
      
      // 用户数据目录
      const userDataDir = this.getUserDataDir();
      
      console.log(`   Python: ${pythonPath}`);
      console.log(`   后端路径: ${backendPath}`);
      console.log(`   数据目录: ${userDataDir}`);

      // 启动 FastAPI
      this.process = spawn(pythonPath, [
        '-m', 'uvicorn',
        'app.main:app',
        '--host', '127.0.0.1',
        '--port', this.port.toString(),
        '--log-level', 'info'
      ], {
        cwd: backendPath,
        env: {
          ...process.env,
          PYTHONUNBUFFERED: '1',
          USER_DATA_DIR: userDataDir,
          AINOVEL_DATABASE_TYPE: 'sqlite'
        }
      });

      // 监听输出
      this.process.stdout.on('data', (data) => {
        const output = data.toString();
        console.log(`[Backend] ${output}`);
        
        // 检测服务是否启动成功
        if (output.includes('Application startup complete') || 
            output.includes('Uvicorn running')) {
          if (!this.isReady) {
            this.isReady = true;
            console.log(`✅ 后端服务已启动: http://127.0.0.1:${this.port}`);
            resolve();
          }
        }
      });

      this.process.stderr.on('data', (data) => {
        console.error(`[Backend Error] ${data}`);
      });

      this.process.on('error', (error) => {
        console.error(`❌ 后端启动失败: ${error.message}`);
        reject(error);
      });

      this.process.on('exit', (code) => {
        console.log(`⚠️  后端进程退出，代码: ${code}`);
        this.isReady = false;
      });

      // 超时检测
      setTimeout(() => {
        if (!this.isReady) {
          console.warn('⚠️  后端启动超时，但可能仍在启动中...');
          resolve(); // 仍然 resolve，让应用继续
        }
      }, 10000); // 10秒超时
    });
  }

  /**
   * 停止后端服务
   */
  stop() {
    if (this.process) {
      console.log('🛑 停止后端服务...');
      this.process.kill();
      this.process = null;
      this.isReady = false;
      console.log('✅ 后端服务已停止');
    }
  }

  /**
   * 获取 Python 路径
   */
  getPythonPath() {
    // 开发环境：使用系统 Python
    if (process.env.NODE_ENV === 'development' || !app.isPackaged) {
      return 'python3';
    }

    // 生产环境：使用打包的 Python
    const platform = process.platform;
    if (platform === 'win32') {
      return path.join(process.resourcesPath, 'backend', 'python', 'python.exe');
    } else if (platform === 'darwin') {
      return path.join(process.resourcesPath, 'backend', 'python', 'bin', 'python3');
    } else {
      return path.join(process.resourcesPath, 'backend', 'python', 'bin', 'python3');
    }
  }

  /**
   * 获取后端代码路径
   */
  getBackendPath() {
    // 开发环境
    if (process.env.NODE_ENV === 'development' || !app.isPackaged) {
      // 假设后端在 ../backend
      return path.join(__dirname, '..', '..', 'backend');
    }

    // 生产环境
    return path.join(process.resourcesPath, 'backend');
  }

  /**
   * 获取用户数据目录
   */
  getUserDataDir() {
    // 使用 Electron 的 userData 路径
    const userDataPath = app.getPath('userData');
    
    // 或者使用自定义路径
    const platform = process.platform;
    if (platform === 'win32') {
      return path.join(process.env.APPDATA || os.homedir(), '.novelai');
    } else if (platform === 'darwin') {
      return path.join(os.homedir(), '.novelai');
    } else {
      return path.join(os.homedir(), '.novelai');
    }
  }

  /**
   * 检查服务是否就绪
   */
  async waitForReady(timeout = 30000) {
    const startTime = Date.now();
    
    while (!this.isReady) {
      if (Date.now() - startTime > timeout) {
        throw new Error('后端服务启动超时');
      }
      
      // 尝试连接
      try {
        const response = await fetch(`http://127.0.0.1:${this.port}/api/health`);
        if (response.ok) {
          this.isReady = true;
          return true;
        }
      } catch (e) {
        // 继续等待
      }
      
      await new Promise(resolve => setTimeout(resolve, 500));
    }
    
    return true;
  }
}

module.exports = BackendManager;
