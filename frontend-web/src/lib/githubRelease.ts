/**
 * 最新一版 GitHub Release 的资产清单（官网下载页用）。
 *
 * 为什么不在页面里写死资产文件名：包名里带版本号（`NovelAI-1.1.0-win-x64.exe`），
 * 一换版本就 404；GitHub 的 `releases/latest/download/<name>` 也要求文件名跨版本稳定，
 * 而 electron-builder 按 `artifactName` 把版本写进了名字。⇒ 这里按「平台 + 架构」
 * 从最新 release 的资产里挑，链接由 GitHub 给，永远跟最新 tag 对齐。
 *
 * 失败一律返回 `null`：页面退回「前往发布页」，绝不给出一个点下去 404 的按钮。
 * API 走匿名配额（60 次/小时/IP），所以结果在 localStorage 里缓存 10 分钟。
 */
import { RELEASE_STATUS } from '@/legal/siteLegal';

export interface ReleaseAsset {
  name: string;
  url: string;
  size: number;
}

export interface LatestRelease {
  tag: string;
  assets: ReleaseAsset[];
}

const CACHE_KEY = 'latest-release-cache-v1';
const CACHE_TTL_MS = 10 * 60 * 1000;

interface CachedRelease {
  at: number;
  release: LatestRelease;
}

function readCache(): LatestRelease | null {
  try {
    const raw = localStorage.getItem(CACHE_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as CachedRelease;
    if (!parsed || Date.now() - Number(parsed.at || 0) > CACHE_TTL_MS) return null;
    if (!parsed.release || !Array.isArray(parsed.release.assets)) return null;
    return parsed.release;
  } catch {
    return null;
  }
}

function writeCache(release: LatestRelease): void {
  try {
    localStorage.setItem(CACHE_KEY, JSON.stringify({ at: Date.now(), release }));
  } catch {
    /* 隐私模式/配额满：不缓存不影响这次展示 */
  }
}

interface GithubAsset {
  name?: unknown;
  browser_download_url?: unknown;
  size?: unknown;
}

function parseRelease(payload: unknown): LatestRelease | null {
  if (!payload || typeof payload !== 'object') return null;
  const body = payload as { tag_name?: unknown; assets?: unknown };
  const tag = typeof body.tag_name === 'string' ? body.tag_name : '';
  const rawAssets = Array.isArray(body.assets) ? (body.assets as GithubAsset[]) : [];
  const assets: ReleaseAsset[] = [];
  for (const asset of rawAssets) {
    if (typeof asset?.name !== 'string' || typeof asset?.browser_download_url !== 'string') continue;
    assets.push({
      name: asset.name,
      url: asset.browser_download_url,
      size: typeof asset.size === 'number' ? asset.size : 0,
    });
  }
  return assets.length ? { tag, assets } : null;
}

let inflight: Promise<LatestRelease | null> | null = null;

/** 拉取最新 release；同一页面内并发调用共用一次请求。 */
export function fetchLatestRelease(): Promise<LatestRelease | null> {
  const cached = readCache();
  if (cached) return Promise.resolve(cached);
  if (inflight) return inflight;
  inflight = (async () => {
    try {
      const response = await fetch(
        `https://api.github.com/repos/${RELEASE_STATUS.repo}/releases/latest`,
        { headers: { Accept: 'application/vnd.github+json' } }
      );
      if (!response.ok) return null;
      const release = parseRelease(await response.json());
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

const MAC_APPLE_SILICON = /mac-arm64\.dmg$/i;
const MAC_INTEL = /mac-x64\.dmg$/i;
const WINDOWS_SETUP = /Setup-.*win-x64\.exe$/i;
const WINDOWS_PORTABLE = /win-x64\.exe$/i;

function firstMatch(release: LatestRelease | null, pattern: RegExp): ReleaseAsset | null {
  return release?.assets.find((asset) => pattern.test(asset.name)) ?? null;
}

/** macOS · Apple 芯片（dmg） */
export function pickMacAppleSilicon(release: LatestRelease | null): ReleaseAsset | null {
  return firstMatch(release, MAC_APPLE_SILICON);
}

/** macOS · Intel 芯片（dmg） */
export function pickMacIntel(release: LatestRelease | null): ReleaseAsset | null {
  return firstMatch(release, MAC_INTEL);
}

/** Windows · 安装包（优先 NSIS Setup，退回 portable） */
export function pickWindowsInstaller(release: LatestRelease | null): ReleaseAsset | null {
  return firstMatch(release, WINDOWS_SETUP) ?? firstMatch(release, WINDOWS_PORTABLE);
}

/** 字节数 → `123.4 MB`（下载按钮上给个体量感；读不到就不显示） */
export function formatAssetSize(asset: ReleaseAsset): string {
  if (!asset.size || asset.size <= 0) return '';
  const mb = asset.size / 1024 / 1024;
  return mb >= 1024 ? `${(mb / 1024).toFixed(1)} GB` : `${mb.toFixed(1)} MB`;
}
