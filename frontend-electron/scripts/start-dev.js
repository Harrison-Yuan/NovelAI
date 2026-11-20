#!/usr/bin/env node

const { exec, spawn } = require('child_process');
const path = require('path');
const util = require('util');
const execPromise = util.promisify(exec);

// 开发态固定数据目录（仓库内、已被 .gitignore 忽略）。
// 为什么必须固定：后端的作品库由 `AINOVEL_USER_DATA_DIR` 决定，不设就走系统默认目录。
// 于是"这次带环境变量启动、下次不带"会读到两个库 —— 用户看到的是"昨天的作品不见了"。
// 显式给了 `AINOVEL_USER_DATA_DIR` 的仍以它为准（需要隔离数据时照旧覆盖）。
const DEV_DATA_DIR = path.join(__dirname, '..', '..', '.tmp', 'dev-data');

const PORT = 5888;
// 后端端口与 electron/backend-manager.js 同源：AINOVEL_PORT > 18888
const BACKEND_PORT = Number(process.env.AINOVEL_PORT || 18888);
// --no-backend：只起前端，后端由使用者自己管（对应根目录 pnpm dev:frontend）
const NO_BACKEND = process.argv.includes('--no-backend');
// --no-sandbox：受限环境（虚拟机/远程桌面/容器）里 Chromium sandbox 起不来时用
const NO_SANDBOX = process.argv.includes('--no-sandbox');

// 颜色定义
const colors = {
  green: '\x1b[32m',
  yellow: '\x1b[33m',
  red: '\x1b[31m',
  reset: '\x1b[0m'
};

function log(message, color = 'reset') {
  console.log(`${colors[color]}${message}${colors.reset}`);
}

async function killPort(port) {
  try {
    log(`🔍 检查端口 ${port} 占用情况...`, 'yellow');
    
    // macOS/Linux
    if (process.platform !== 'win32') {
      const { stdout } = await execPromise(`lsof -ti:${port}`);
      if (stdout.trim()) {
        log(`⚠️  端口 ${port} 被占用，正在清理...`, 'yellow');
        await execPromise(`lsof -ti:${port} | xargs kill -9`);
        // 等待端口释放
        await new Promise(resolve => setTimeout(resolve, 1000));
        log(`✅ 端口 ${port} 已清理`, 'green');
      } else {
        log(`✅ 端口 ${port} 可用`, 'green');
      }
    } 
    // Windows
    else {
      const { stdout } = await execPromise(`netstat -ano | findstr :${port}`);
      if (stdout.trim()) {
        log(`⚠️  端口 ${port} 被占用，正在清理...`, 'yellow');
        const lines = stdout.trim().split('\n');
        const pids = new Set();
        lines.forEach(line => {
          const parts = line.trim().split(/\s+/);
          const pid = parts[parts.length - 1];
          if (pid && !isNaN(pid)) {
            pids.add(pid);
          }
        });
        for (const pid of pids) {
          try {
            await execPromise(`taskkill /PID ${pid} /F`);
          } catch (e) {
            // 忽略错误
          }
        }
        await new Promise(resolve => setTimeout(resolve, 1000));
        log(`✅ 端口 ${port} 已清理`, 'green');
      } else {
        log(`✅ 端口 ${port} 可用`, 'green');
      }
    }
  } catch (error) {
    // 端口未被占用或其他错误
    log(`✅ 端口 ${port} 可用`, 'green');
  }
}

async function checkUv() {
  try {
    const { stdout } = await execPromise('uv --version');
    log(`✅ ${stdout.trim()}`, 'green');
    return true;
  } catch (error) {
    log('❌ 找不到 uv，后端无法启动。', 'red');
    log('   安装：https://docs.astral.sh/uv/getting-started/installation/', 'yellow');
    log('   或只起前端：pnpm dev:frontend', 'yellow');
    return false;
  }
}

async function startDev() {
  try {
    // 清理端口
    await killPort(PORT);

    if (!NO_BACKEND) {
      // 自动启动后端时，才需要 uv 与后端端口；只起前端时这两件事都不碰
      log('🔍 检查后端启动条件...', 'yellow');
      if (!(await checkUv())) {
        process.exit(1);
      }
      await killPort(BACKEND_PORT);
    }

    // 启动开发服务器
    log('🚀 启动开发服务器...', 'green');

    // 项目包管理器是 pnpm：用 npm run 会在有 pnpm 特定配置时绕开锁与 workspace 语义
    const unsafeScript = NO_SANDBOX ? 'dev:unsafe:nosandbox' : 'dev:unsafe';
    const child = spawn('pnpm', ['run', unsafeScript], {
      stdio: 'inherit',
      shell: true,
      cwd: process.cwd(),
      env: {
        ...process.env,
        // 开发态的作品库固定在这一处（见文件头 DEV_DATA_DIR 的注释）
        AINOVEL_USER_DATA_DIR: process.env.AINOVEL_USER_DATA_DIR || DEV_DATA_DIR,
        // 默认由 Electron 拉起后端；--no-backend 时显式关闭
        ENABLE_AUTO_BACKEND: NO_BACKEND ? 'false' : 'true'
      }
    });
    
    child.on('error', (error) => {
      log(`❌ 启动失败: ${error.message}`, 'red');
      process.exit(1);
    });
    
    child.on('exit', (code) => {
      process.exit(code || 0);
    });
    
    // 处理 Ctrl+C
    process.on('SIGINT', () => {
      log('\n👋 正在关闭开发服务器...', 'yellow');
      child.kill('SIGINT');
    });
    
  } catch (error) {
    log(`❌ 错误: ${error.message}`, 'red');
    process.exit(1);
  }
}

startDev();
