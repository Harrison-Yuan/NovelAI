#!/usr/bin/env node

const { exec, spawn } = require('child_process');
const util = require('util');
const execPromise = util.promisify(exec);

// 开发态**不再**给用户数据目录兜一个仓库内的固定值：`pnpm dev` 曾经把它钉在
// `.tmp/dev-data`，而 `dev:frontend` + `dev:backend`、打包后的应用都读
// `app/core/settings.py` 的系统默认目录（macOS/Linux 是 `~/.novelai`）。
// 同一个作者于是看到两个作品库：一边有之前创建的作品与配好的 key，另一边是空白的
// —— "每次启动都找不到之前的作品"就是这么来的。数据目录只有一个产地（后端 settings），
// 需要隔离数据时在环境里显式给 `AINOVEL_USER_DATA_DIR`，其余情况一律共用。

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
        // 数据目录不再在这里指定：交给后端的 `app/core/settings.py`（唯一产地）。
        // 作者 shell 里显式设了 AINOVEL_USER_DATA_DIR 的，会随 `...process.env` 原样传下去。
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
