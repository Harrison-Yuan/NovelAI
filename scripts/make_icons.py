#!/usr/bin/env python3
"""从 logo 矢量复刻生成桌面端应用图标（icns / ico / png）。

**为什么是个脚本而不是一次性手工导出**：图标迟早会换（现在是按参考图复刻的近似形状），
换的时候必须能一条命令重出全套尺寸；手工导出的结果是一份"来源不明的二进制"，
下次没人知道它怎么来的，也就没人敢改。

**为什么不放在 `frontend-electron/build/`**：`build/` 被两层 .gitignore 忽略
（`frontend-electron/.gitignore:36` 与根 `.gitignore:16,207`），图标放进去等于
永远不会进版本库——实测 `git check-ignore` 命中。源资产不该住在名字被当作构建产物的目录里，
所以落 `resources/`。

**依赖**：只用 Pillow + macOS 自带的 `iconutil`（出 icns 的唯一正路）。
没有 rsvg / imagemagick，所以形状用代码画而不是栅格化 SVG —— 换来的是"改一行重跑一次"。

用法：
    backend/.venv/bin/python scripts/make_icons.py            # 出全套
    backend/.venv/bin/python scripts/make_icons.py --preview  # 只出预览 PNG，人眼过一遍
"""

import argparse
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw

REPO = Path(__file__).resolve().parent.parent
OUT_DIR = REPO / "frontend-electron" / "resources"

#: 真正的品牌图放这里（透明底 PNG，边长 ≥ 1024）。有它就一律用它，脚本只做缩放与出格式；
#: 没有它才退回下面代码画的**占位 V**。占位形状不是品牌资产，别拿它去发布。
SOURCE_ARTWORK = OUT_DIR / "logo-source.png"

#: 预览图落这里：它们是"给人看一眼对不对"的产物，随时可重生成，不该进版本库
#: （交付物只有 `icon.icns` / `icon.ico` 两个，被 `package.json` 的 build 段引用）。
PREVIEW_DIR = OUT_DIR / "previews"

#: 画布边长。macOS 图标规范是 1024 的方形画布，其余尺寸由它降采样。
CANVAS = 1024

#: 图形占画布的比例。铺满的图标在 Dock 里比系统图标大一圈，很难看。
GLYPH_FILL = 0.62

#: 描边粗细相对画布的比例（参考图是粗笔画的 V 形标记）。
STROKE = 0.135


def _glyph_points(scale: float) -> list[tuple[float, float]]:
    """标记的五个顶点，全部落在 0..1 归一坐标上（调用处再缩放居中）。

    参考图的识别点是**两臂顶端都不平**：左臂顶端往右拐出一个短钩，右臂顶端往内下方
    收出一个尖口。这两处都用"折线上多一个顶点"表达——同一条笔画、同一个宽度，
    所以端点天然连续，不会出现补线/挖洞叠出来的裂缝与悬空块。
    """
    return [
        (0.298 * scale, 0.196 * scale),  # 左钩的外端（往右上翘）
        (0.168 * scale, 0.318 * scale),  # 左臂顶角
        (0.500 * scale, 0.858 * scale),  # V 的底
        (0.858 * scale, 0.222 * scale),  # 右臂顶角
        (0.735 * scale, 0.298 * scale),  # 右臂尖口的内端（往内下收）
    ]


def _from_artwork(src: Image.Image, size: int, tile: bool) -> Image.Image:
    """用真实品牌图出图标：按 `GLYPH_FILL` 留边居中，其余交给缩放与格式管线。

    源图带不带 alpha 都收：不带时按"非白即图形"生成一圈软边掩膜——
    白底 logo 直接铺进画布会在深色 Dock 上留一块白方，那是最常见的图标事故。
    """
    canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(canvas)
    if tile:
        pad = int(size * 0.06)
        draw.rounded_rectangle(
            [pad, pad, size - pad, size - pad],
            radius=int(size * 0.225),
            fill=(248, 247, 244, 255),
        )

    art = src.convert("RGBA")
    if art.getchannel("A").getextrema()[0] == 255:
        # 没有透明通道：把接近白色的像素压成透明
        white = art.point(lambda p: 0 if p > 242 else 255, mode="L")
        art.putalpha(white)
    span = int(size * GLYPH_FILL)
    ratio = min(span / art.width, span / art.height)
    art = art.resize((max(1, int(art.width * ratio)), max(1, int(art.height * ratio))), Image.LANCZOS)
    canvas.alpha_composite(art, ((size - art.width) // 2, (size - art.height) // 2))
    return canvas


def render(size: int = CANVAS, tile: bool = False) -> Image.Image:
    """画一枚图标。`tile=True` 时带圆角底板（Dock 里更像应用图标），否则透明底。

    优先用 `logo-source.png`（真实品牌图）；没有它才画**占位 V**。
    占位形状是照参考图手调折线顶点得到的近似，右臂那处尤其不准（参考图是向内凹的
    书签口，这里画成了向上伸的短旗）——**它是占位，不是品牌资产，不许拿它去发布**。
    """
    if SOURCE_ARTWORK.exists():
        return _from_artwork(Image.open(SOURCE_ARTWORK), size, tile)

    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    if tile:
        pad = int(size * 0.06)
        radius = int(size * 0.225)
        draw.rounded_rectangle(
            [pad, pad, size - pad, size - pad], radius=radius, fill=(248, 247, 244, 255)
        )

    pts = _glyph_points(size)
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    # 把图形缩放到 GLYPH_FILL 比例并居中（画完再定位，比手算每个点好读）
    box_w, box_h = max(xs) - min(xs), max(ys) - min(ys)
    fit = min(GLYPH_FILL * size / box_w, GLYPH_FILL * size / box_h)
    off_x = (size - box_w * fit) / 2 - min(xs) * fit
    off_y = (size - box_h * fit) / 2 - min(ys) * fit

    placed = [(x * fit + off_x, y * fit + off_y) for x, y in pts]
    draw.line(
        placed,
        fill=(18, 18, 18, 255),
        width=max(1, int(STROKE * size * fit)),
        joint="curve",
    )
    return img


def write_icns(png: Path, dest: Path) -> None:
    """PNG → iconset → icns（macOS 只认这条路，`sips` 直接转出来的尺寸集不全）。

    `iconutil` 认的是**文件名**而不是像素数，名字必须严格是
    `icon_<基础边长>x<基础边长>[@2x].png`——多出的一张 `icon_64x64.png` 不会被认，
    所以这里按"基础尺寸 + 是否 @2x"成对生成，而不是遍历一串像素数。
    """
    if not shutil.which("iconutil"):
        print("⚠️  没有 iconutil（非 macOS？），跳过 icns", file=sys.stderr)
        return
    base = Image.open(png)
    # (基础边长, 是否需要 @2x 版本)
    spec = [(16, True), (32, True), (128, True), (256, True), (512, False)]
    with tempfile.TemporaryDirectory() as tmp:
        iconset = Path(tmp) / "icon.iconset"
        iconset.mkdir()
        for side, retina in spec:
            base.resize((side, side), Image.LANCZOS).save(
                iconset / f"icon_{side}x{side}.png"
            )
            if retina:
                base.resize((side * 2, side * 2), Image.LANCZOS).save(
                    iconset / f"icon_{side}x{side}@2x.png"
                )
        subprocess.run(
            ["iconutil", "-c", "icns", str(iconset), "-o", str(dest)], check=True
        )


def write_ico(png: Path, dest: Path) -> None:
    """PNG → ico（Windows 安装器与任务栏要；Pillow 自己就能写多尺寸）。"""
    base = Image.open(png)
    base.resize((256, 256), Image.LANCZOS).save(
        dest, format="ICO", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]
    )


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--preview", action="store_true", help="只写预览 PNG，不出 icns/ico")
    args = ap.parse_args()

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    PREVIEW_DIR.mkdir(parents=True, exist_ok=True)
    if SOURCE_ARTWORK.exists():
        print(f"🎨 品牌图：{SOURCE_ARTWORK.name}")
    else:
        # 说响亮一点：占位形状一旦被拿去发布，用户装到的就是一个不像本产品的图标，
        # 而这不会有任何报错——它是那种"一切看起来正常"的错。
        print(
            f"⚠️  缺 {SOURCE_ARTWORK.name}：本次产出的是**代码画的占位 V**，"
            "不是品牌资产，不可用于发布",
            file=sys.stderr,
        )
    plain = PREVIEW_DIR / "icon-source.png"
    render(tile=False).save(plain)
    render(tile=True).save(PREVIEW_DIR / "icon-tile.png")
    print(f"✅ 预览：{plain}")
    if args.preview:
        return 0

    write_icns(plain, OUT_DIR / "icon.icns")
    write_ico(plain, OUT_DIR / "icon.ico")
    print(f"✅ 交付物写入 {OUT_DIR}（icns / ico；预览在 {PREVIEW_DIR}，不进版本库）")
    return 0


if __name__ == "__main__":
    sys.exit(main())