/**
 * 后端管理器
 * 
 * 负责启动和管理 FastAPI 后端服务（子进程）
 * 参考 Cursor 的架构：在 Electron 中启动本地服务
 */

const { spawn, spawnSync } = require('child_process');
const path = require('path');
const os = require('os');
const { isPackaged } = require('./runtime');

/**
 * 结束整棵进程树。
 *
 * 开发态用 `uv run uvicorn --reload`：uv 会再拉起 uvicorn 的 reloader 与 worker。
 * Windows 上 `proc.kill()` 只结束 uv 自己，子进程会继续占着 18888，下一次启动
 * 表现成"端口被占用"而找不到占用者。`taskkill /T` 才是那条通路上的正确动作。
 */
function killProcessTree(proc) {
  if (!proc) return;

  // pid 存在才谈得上"进程树"；没有 pid 的对象（测试夹具、已经脱离的句柄）
  // 退回普通 kill，别让退出路径静默地什么都不做。
  if (process.platform === 'win32' && proc.pid) {
    try {
      spawnSync('taskkill', ['/PID', String(proc.pid), '/T', '/F'], { stdio: 'ignore' });
    } catch (error) {
      // 进程可能已经退出：退出路径上不值得再抛一次
    }
    return;
  }

  try {
    proc.kill('SIGTERM');
  } catch (error) {
    // 同上
  }
}

// 计算线程限制（使用物理核心的一半，避免过多占用）
const totalCores = os.cpus().length;
const threadLimit = Math.max(1, Math.floor(totalCores / 2));
const threadsEnv = {
  OMP_NUM_THREADS: threadLimit.toString(),
  MKL_NUM_THREADS: threadLimit.toString(),
  OPENBLAS_NUM_THREADS: threadLimit.toString()
};

class BackendManager {
  constructor() {
    this.process = null;
    this.port = Number(process.env.AINOVEL_PORT || 18888);
    this.isReady = false;
  }

  /**
   * 启动后端服务
   */
  start() {
    return new Promise((resolve, reject) => {
      console.log('🚀 启动后端服务...');

      // 用户数据目录的唯一事实源是后端的 app/core/settings.py。这里只透传显式覆盖，
      // 不再复制一份 `%APPDATA%/.novelai` 的拼路径规则 —— Windows 的 Roaming 可能被
      // 域策略/安全软件设成只读，在 Electron 侧拼死路径等于把那个坑固化进来。
      const userDataDir = this.getUserDataDir();
      console.log(userDataDir
        ? `   数据目录（覆盖）: ${userDataDir}`
        : '   数据目录: 由后端按 app/core/settings.py 的规则决定');
      const userDataEnv = userDataDir ? { USER_DATA_DIR: userDataDir } : {};

      // 启动后端服务
      // 生产环境：直接运行打包后的可执行文件
      // 开发环境：使用 Python + uvicorn
      if (isPackaged) {
        // 生产环境：运行打包后的可执行文件
        // 可执行文件已经包含了所有依赖和 Python 运行时
        const backendExecutable = this.getBackendExecutable();
        console.log(`   后端可执行文件: ${backendExecutable}`);
        this.process = spawn(backendExecutable, [
          '--host', '127.0.0.1',
          '--port', this.port.toString(),
        ], {
          env: {
            ...process.env,
            ...threadsEnv,
            ...userDataEnv,
            PYTHONUNBUFFERED: '1',
            AINOVEL_DATABASE_TYPE: 'sqlite',
            ENV: 'dev'  // Disable Cognee telemetry
          }
        });
      } else {
        // 开发环境：使用 uv run 来确保使用项目的虚拟环境
        const backendPath = this.getBackendPath();

        console.log(`   后端路径: ${backendPath}`);
        console.log(`   使用 uv run 启动（确保使用项目虚拟环境）`);

        // 检查是否有 uv 命令
        const uvPath = this.getUvPath();

        // 构建环境变量，确保包含必要的配置
        const env = {
          ...process.env,
          ...userDataEnv,
          PYTHONUNBUFFERED: '1',
          AINOVEL_DATABASE_TYPE: 'sqlite',
          ...threadsEnv,
          ENV: 'dev'  // 本地模式（宽松鉴权） + Disable Cognee telemetry
        };

        this.process = spawn(uvPath, [
          'run', 'uvicorn',
          'app.main:app',
          '--host', '127.0.0.1',
          '--port', this.port.toString(),
          '--log-level', 'info',
          // 开发态热重载：只盯 app/ 目录（避开 .venv 的扫描；也不依赖 shell 通配符）。
          // 退出时由 killProcessTree 清整棵树。
          '--reload',
          '--reload-dir', 'app'
        ], {
          cwd: backendPath,
          env: env
        });
      }

      // 监听输出
      // ⚠️ uvicorn 把 "Uvicorn running" / "Application startup complete" 写在 **stderr**，
      // 只盯 stdout 会让启动判定永远等 10 秒超时（开发态表现为每次先弹一句"启动超时"）。
      // ⚠️ 这两个字只代表"进程起来了"，不代表端口已经在 accept：`--reload` 下先打印它们的是
      // reloader 父进程。真正的就绪仍由 `waitForReady()` 的健康检查判定。
      const markStarted = (output) => {
        if (output.includes('Application startup complete') ||
          output.includes('Uvicorn running')) {
          resolve();
        }
      };

      this.process.stdout.on('data', (data) => {
        const output = data.toString();
        console.log(`[Backend] ${output}`);
        markStarted(output);
      });

      this.process.stderr.on('data', (data) => {
        const output = data.toString();
        console.error(`[Backend Error] ${output}`);
        markStarted(output);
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
      try {
        console.log('🛑 停止后端服务...');

        // 移除所有监听器，防止 EPIPE 错误
        this.process.stdout.removeAllListeners();
        this.process.stderr.removeAllListeners();
        this.process.removeAllListeners();

        // 结束整棵进程树（Windows 上是 uv → uvicorn reloader → worker）
        const proc = this.process;
        killProcessTree(proc);

        // 等待一段时间后强制杀死（上面已把 this.process 置空，这里必须抓住局部引用）
        setTimeout(() => {
          if (proc && proc.exitCode === null && proc.signalCode === null) {
            try {
              proc.kill('SIGKILL');
            } catch (error) {
              // 已经退出
            }
          }
        }, 2000).unref();

        this.process = null;
        this.isReady = false;
        console.log('✅ 后端服务已停止');
      } catch (error) {
        // 忽略停止时的错误
        console.log('⚠️  后端停止时出现错误（已忽略）');
      }
    }
  }

  /**
   * 停后端，并且**等到那个进程真的退出**（ updater 装新版之前要的就是这个事实）。
   *
   * 为什么既有 `stop()` 不够：它发完 SIGTERM 就 `this.process = null` 返回，
   * 兜底的 SIGKILL 排在 2 秒后的 setTimeout 里。所以"`await stop()` 成功了"念的是
   * "我们下过命令"，不是"文件已经不被占用"——而 NSIS 安装器只认后者。
   * 半新半旧的安装目录比"没更新上"贵得多：下一次启动可能既跑不了新版也回不去旧版。
   *
   * ⚠️ 监听器必须挂在 `stop()` **之后**：`stop()` 里那句 `removeAllListeners()`
   * 会把先挂上去的 exit 监听吃掉（那是为了防 EPIPE 加的），先挂后 stop = 永远等不到。
   *
   * @returns {Promise<{stopped: boolean, reason: string}>} 超时不抛错，只把读数念出来，
   *   让调用方决定"这一发到底装不装"。
   */
  async stopAndWait(timeoutMs = 5000) {
    const proc = this.process;
    if (!proc) {
      return { stopped: true, reason: '没有后端进程' };
    }

    // ⚠️ 顺序是本函数唯一会错的地方：**先 stop()，再挂 exit 监听**。
    // 反过来写（先挂监听）不会崩、不会报错，只会让 `stop()` 里那句 `removeAllListeners()`
    // 把刚挂上的监听吃掉 ⇒ `exited` 永远不 resolve ⇒ 每次都是超时那一条 ⇒
    // 自动更新**永远**在"后端没退出，所以我不装"这句话上停住，而看起来像是网络或版本问题。
    // 漏掉退出的可能性没有：`stop()` 里只是 `kill('SIGTERM')`，子进程真要退出得等
    // 下一个 event loop 才把 'exit' 派发出来，而这段代码从头到尾没有让出线程。
    this.stop();

    if (proc.exitCode !== null || proc.signalCode !== null) {
      return {
        stopped: true,
        reason: `下命令时它已经退了 code=${proc.exitCode} signal=${proc.signalCode}`,
      };
    }

    const exited = new Promise((resolve) => {
      proc.once('exit', (code, signal) => resolve(`exit code=${code} signal=${signal}`));
      proc.once('error', (error) => resolve(`error=${error.message}`));
    });

    let timer;
    const verdict = await Promise.race([
      exited.then((reason) => ({ stopped: true, reason })),
      new Promise((resolve) => {
        timer = setTimeout(
          () => resolve({ stopped: false, reason: `${timeoutMs}ms 内没等到 exit 事件` }),
          timeoutMs
        );
      }),
    ]);
    if (timer) clearTimeout(timer);
    return verdict;
  }

  /**
   * 获取后端可执行文件路径（生产环境）
   */
  getBackendExecutable() {
    const platform = process.platform;
    const backendDir = path.join(process.resourcesPath, 'backend');

    if (platform === 'win32') {
      return path.join(backendDir, 'novelai-backend.exe');
    } else {
      return path.join(backendDir, 'novelai-backend');
    }
  }

  /**
   * 获取 uv 路径（仅开发环境使用）
   */
  getUvPath() {
    // 开发环境：使用 uv 命令
    // 优先检查是否有 uv 在 PATH 中
    return 'uv';
  }

  /**
   * 获取 Python 路径（仅开发环境使用，已废弃，改用 uv run）
   */
  getPythonPath() {
    // 开发环境：使用系统 Python 或 uv
    if (!isPackaged) {
      // 优先使用 uv run python
      if (process.platform !== 'win32') {
        return 'python3';
      } else {
        return 'python';
      }
    }

    // 生产环境不应该调用这个方法
    throw new Error('生产环境不应使用 Python 路径');
  }

  /**
   * 获取后端代码路径（仅开发环境使用）
   */
  getBackendPath() {
    // 开发环境
    if (!isPackaged) {
      // 假设后端在 ../backend
      return path.join(__dirname, '..', '..', 'backend');
    }

    // 生产环境不应该调用这个方法
    throw new Error('生产环境不应使用后端代码路径');
  }

  /**
   * 用户数据目录的显式覆盖（没有就返回 null，交给后端决定）
   *
   * 默认路径只在 `app/core/settings.py::get_user_data_dir` 里定义一次：
   * macOS/Linux 是 `~/.novelai`，Windows 是 `%LOCALAPPDATA%\.novelai`。
   */
  getUserDataDir() {
    return process.env.AINOVEL_USER_DATA_DIR || process.env.USER_DATA_DIR || null;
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
        // 健康检查端点是 /health，不是 /api/health
        const response = await fetch(`http://127.0.0.1:${this.port}/health`);
        if (response.ok) {
          this.isReady = true;
          console.log(`✅ 后端健康检查通过: http://127.0.0.1:${this.port}`);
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
