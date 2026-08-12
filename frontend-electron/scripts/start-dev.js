#!/usr/bin/env node

const { exec, spawn } = require('child_process');
const util = require('util');
const execPromise = util.promisify(exec);

const PORT = 5888;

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

async function startDev() {
  try {
    // 清理端口
    await killPort(PORT);
    
    // 启动开发服务器
    log('🚀 启动开发服务器...', 'green');
    
    const child = spawn('npm', ['run', 'dev:unsafe'], {
      stdio: 'inherit',
      shell: true,
      cwd: process.cwd()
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
