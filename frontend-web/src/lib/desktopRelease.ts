/**
 * 最新一版的安装包清单（官网下载页用）。
 *
 * 为什么不在页面里写死资产文件名：包名里带版本号（`NovelAI-1.2.0-mac-arm64.dmg`），
 * 一换版本就 404。⇒ 这里按「平台 + 架构」从清单里挑，直链由清单给，永远跟最新一发对齐。
 *
 * 2026-11-25 换的是介质：产物不再挂在 GitHub 仓的 Release 上（那个额度到了上限），
 * 而是传到一个匿名可读的下载源。清单由 CI 的 `scripts/ci-r2-publish.mjs` 从**真产物**生成
 * （文件名、大小、sha256、签名读数都是那一次产出的读数），所以这里读的是数据，
 * 不是一套需要有人记得改的文案。
 *
 * ⚠️ 地址的产地只有一个：`frontend-electron/package.json` 的 `build.publish.url`
 *   （electron-builder 把它烤进每个安装包的更新源）。官网这一格是它在另一侧的镜像，
 *   两处必须逐字相同——判据钉着（`test_windows_delivery.py::test_the_download_page_and_the_installer_point_at_the_same_feed`）。
 *
 * 失败一律返回 `null`：页面据此把按钮收成「暂时读不到」，绝不给出一个点下去 404 的按钮。
 * 缓存 10 分钟这一条沿用旧形状，但**换了 key**：旧的 `*-v1` 里躺着的是 GitHub 那份形状，
 * 拿它当这次的清单会读出一堆挑不到的文件名。
 */
import { RELEASE_STATUS } from "@/legal/siteLegal";

export interface ReleaseFile {
  name: string;
  url: string;
  size: number;
  sha256: string;
  /** 这份文件为什么在源上：更新索引点名 / 手动下载 / 索引本身。清单里由 CI 写，页面只用不判 */
  reason: string;
}

export interface DesktopRelease {
  version: string;
  tag: string;
  files: ReleaseFile[];
}

const CACHE_KEY = "desktop-release-manifest-v2";
const CACHE_TTL_MS = 10 * 60 * 1000;

interface CachedManifest {
  at: number;
  release: DesktopRelease;
}

function readCache(): DesktopRelease | null {
  try {
    const raw = localStorage.getItem(CACHE_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as CachedManifest;
    if (!parsed || Date.now() - Number(parsed.at || 0) > CACHE_TTL_MS) return null;
    if (!isManifest(parsed.release)) return null;
    return parsed.release;
  } catch {
    return null;
  }
}

function writeCache(release: DesktopRelease): void {
  try {
    localStorage.setItem(CACHE_KEY, JSON.stringify({ at: Date.now(), release }));
  } catch {
    /* 隐私模式/配额满：不缓存不影响这次展示 */
  }
}

function isManifest(value: unknown): value is DesktopRelease {
  if (!value || typeof value !== "object") return false;
  const body = value as { version?: unknown; files?: unknown };
  return typeof body.version === "string" && Array.isArray(body.files);
}

interface ManifestFile {
  name?: unknown;
  url?: unknown;
  size?: unknown;
  sha256?: unknown;
  reason?: unknown;
}

/**
 * 清单里少一个字段就当读不到，而不是拼一个"大概是它"的链接。
 * 症状对得上本仓那条律：点下去 404 的按钮比"暂时读不到"这句话坏得多。
 */
function parseManifest(payload: unknown): DesktopRelease | null {
  if (!payload || typeof payload !== "object") return null;
  const body = payload as { version?: unknown; tag?: unknown; files?: unknown };
  if (typeof body.version !== "string" || !Array.isArray(body.files)) return null;

  const files: ReleaseFile[] = [];
  for (const item of body.files as ManifestFile[]) {
    if (typeof item?.name !== "string" || typeof item.url !== "string") continue;
    files.push({
      name: item.name,
      url: item.url,
      size: typeof item.size === "number" ? item.size : 0,
      sha256: typeof item.sha256 === "string" ? item.sha256 : "",
      reason: typeof item.reason === "string" ? item.reason : "",
    });
  }
  return files.length
    ? { version: body.version, tag: typeof body.tag === "string" ? body.tag : "", files }
    : null;
}

let inflight: Promise<DesktopRelease | null> | null = null;

/** 拉最新一版的清单；同一页面内并发调用共用一次请求。 */
export function fetchDesktopRelease(): Promise<DesktopRelease | null> {
  const cached = readCache();
  if (cached) return Promise.resolve(cached);
  if (inflight) return inflight;
  inflight = (async () => {
    try {
      const response = await fetch(RELEASE_STATUS.manifestUrl, { cache: "no-store" });
      if (!response.ok) return null;
      const release = parseManifest(await response.json());
      if (release) writeCache(release);
      return release;
    } catch {
      return null;
    } finally {
      inflight = null;
    }
  })();
  return inflight;
}

// 文件名模板的产地是 `frontend-electron/package.json` 的 `build.*.artifactName`，
// 这里只按「平台 + 架构 + 扩展名」挑，不抄完整文件名（抄一份必然随版本号漂开）。
const MAC_APPLE_SILICON = /mac-arm64\.dmg$/i;
const MAC_INTEL = /mac-x64\.dmg$/i;
const WINDOWS_SETUP = /Setup-.*win-x64\.exe$/i;
const WINDOWS_PORTABLE = /win-x64\.exe$/i;

function firstMatch(release: DesktopRelease | null, pattern: RegExp): ReleaseFile | null {
  return release?.files.find((file) => pattern.test(file.name)) ?? null;
}

/** macOS · Apple 芯片（dmg；`.zip` 是自动更新用的，不给人手装） */
export function pickMacAppleSilicon(release: DesktopRelease | null): ReleaseFile | null {
  return firstMatch(release, MAC_APPLE_SILICON);
}

/** macOS · Intel 芯片（dmg） */
export function pickMacIntel(release: DesktopRelease | null): ReleaseFile | null {
  return firstMatch(release, MAC_INTEL);
}

/** Windows · 安装包（优先 NSIS Setup，退回 portable） */
export function pickWindowsInstaller(release: DesktopRelease | null): ReleaseFile | null {
  return firstMatch(release, WINDOWS_SETUP) ?? firstMatch(release, WINDOWS_PORTABLE);
}

/** 字节数 → `123.4 MB`（下载按钮上给个体量感；读不到就不显示） */
export function formatAssetSize(file: ReleaseFile): string {
  if (!file.size || file.size <= 0) return "";
  const mb = file.size / 1024 / 1024;
  return mb >= 1024 ? `${(mb / 1024).toFixed(1)} GB` : `${mb.toFixed(1)} MB`;
}
