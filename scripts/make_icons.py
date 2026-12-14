#!/usr/bin/env python3
"""从一行代码生成桌面端应用图标（icns / ico / png），外加一份动效预览。

**为什么是个脚本而不是一次性手工导出**：图标迟早会换，换的时候必须能一条命令重出全套尺寸；
手工导出的结果是一份"来源不明的二进制"，下次没人知道它怎么来的，也就没人敢改。

**设计（v5.1）**：一个圆角方形底板 + 品牌渐变 + 居中的产品首字母 **N**。
- 底板按 Apple 应用图标的网格比例留白（四周各 8%），圆角半径取底板边长的 22.4%，
  超采样后再降采样，边缘不会出现阶梯；
- 渐变是 indigo-600 → violet-600 → purple-500 的对角线性渐变（与官网 logo 同族），
  左上方压一层很淡的径向白光，让它看起来像一块玻璃而不是一张色卡；
- 底板外再衬一圈很淡的紫色外发光（参考 Cuttlebook 的 mark-glow），深浅背景上都像自身在发光；
- 字母贴在底板正中（按**字面墨迹**而不是行高居中），带一层极轻的投影；
- 圆角之外全部透明 —— 深色 Dock / 任务栏上不会多出一块方底。

**"动态"落在哪**：icns / ico / png 都只能是静态位图，动效没法进安装包。
所以动效做成预览：`resources/previews/icon-anim.gif`（一道高光斜扫过底板），
给人眼过一遍用；发布物仍是静态图。

**官网那一枚也在这里出**：`frontend-web/src/assets/logo.png`（512px）是同一块底板的降采样。
官网自己手绘一份 SVG 就是第二个产地——产品图标换了、官网还挂着上一版，两边都不会报错。

**为什么放 `resources/`**：`build/` 被两层 .gitignore 忽略（`frontend-electron/.gitignore:36`
与根 `.gitignore:16,207`），图标放进去等于永远不会进版本库——实测 `git check-ignore` 命中。
源资产不该住在名字被当作构建产物的目录里。

**依赖**：只用 Pillow + macOS 自带的 `iconutil`（出 icns 的唯一正路）。
没有 rsvg / imagemagick，所以形状用代码画而不是栅格化 SVG —— 换来的是"改一行重跑一次"。

用法：
    backend/.venv/bin/python scripts/make_icons.py            # 出全套
    backend/.venv/bin/python scripts/make_icons.py --preview  # 只出预览（含 GIF），人眼过一遍
"""

import argparse
import shutil
import subprocess
import sys
import tempfile
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

REPO = Path(__file__).resolve().parent.parent
OUT_DIR = REPO / "frontend-electron" / "resources"

#: 真正的品牌图放这里（透明底 PNG，边长 ≥ 1024）。有它就把它居中铺在渐变底板上，
#: 顶替首字母；没有它就画字母 N。两种出法共用同一块底板与同一套尺寸管线。
SOURCE_ARTWORK = OUT_DIR / "logo-source.png"

#: 预览图落这里：它们是"给人看一眼对不对"的产物，随时可重生成，不该进版本库。
#: 交付物是 `icon.icns` / `icon.ico` / `icon.png` 三个，被 `package.json` 的 build 段引用。
PREVIEW_DIR = OUT_DIR / "previews"

#: 官网（frontend-web）导航栏与 favicon 用的同一枚标记。放这里而不是让前端手绘一份 SVG：
#: 两份图形一旦分开维护，产品图标换了、官网还挂着上一版，而两边都不会报错。
WEB_ASSET = REPO / "frontend-web" / "src" / "assets" / "logo.png"

#: 画布边长。macOS 图标规范是 1024 的方形画布，其余尺寸由它降采样。
CANVAS = 1024

#: 底板四周留白占画布的比例（Apple 应用图标网格的量级：不要让图形铺满画布）。
TILE_INSET = 0.08

#: 圆角半径占底板边长的比例（圆角方形大盘的近似值）。
CORNER_RATIO = 0.224

#: 首字母与字面高度占底板边长的比例。单字母图标按字面居中，比按行高居中更稳。
LETTER = "N"
LETTER_HEIGHT = 0.40

#: 品牌图（`logo-source.png`）占底板边长的比例。字母与图形二选一，不会叠加。
ARTWORK_FILL = 0.56

#: 底板投影：透明度 / 下移像素 / 模糊半径（都相对 1024 画布，调用处按比例缩放）。
SHADOW_ALPHA = 46
SHADOW_OFFSET = 10
SHADOW_BLUR = 26

#: 外发光（参考 Cuttlebook mark-glow 的风格）：颜色 / 模糊半径比例 / 峰值透明度。
#: 让图标在深浅背景上都像自身在发光，而不是贴着一块色卡。模糊半径压在底板留白之内，
#: 光晕到画布边缘时已接近全透明，不会被方形画布裁出一道硬边。
GLOW_RGB = (139, 92, 246)
GLOW_BLUR_RATIO = 0.04
GLOW_ALPHA = 150

#: 动效里那道高光带的半宽（占画布对角的比例）。`_sheen` 与 `write_animation` 的行程
#: 都读它——两处各写一个 0.16 就是第二产地，改一处另一处会不声不响地跑偏。
SHEEN_SPAN = 0.16

#: 对角线性渐变的三个停靠点：indigo-600 → violet-600 → purple-500。
GRADIENT_STOPS = ((79, 70, 229), (124, 58, 237), (168, 85, 247))

#: 首字母字体候选：(路径, TTC 内索引)。Avenir Next 是几何无衬线，做单字母图标最稳。
#: 逐个试，选到第一个"是粗/中等字重"的才用 —— 换台机器落在 Ultra Light 上会很难看。
FONT_CANDIDATES = (
    ("/System/Library/Fonts/Avenir Next.ttc", 2),  # Avenir Next Demi Bold
    ("/System/Library/Fonts/Avenir Next.ttc", 0),  # Avenir Next Bold
    ("/System/Library/Fonts/HelveticaNeue.ttc", 1),  # Helvetica Neue Bold
    ("/System/Library/Fonts/Supplemental/Arial Bold.ttf", 0),
    ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 0),  # Linux
    ("C:/Windows/Fonts/segoeuib.ttf", 0),  # Windows
)


def _lerp(a: tuple, b: tuple, t: float) -> tuple:
    return tuple(round(a[i] + (b[i] - a[i]) * t) for i in range(3))


def _gradient(size: int) -> Image.Image:
    """左上 → 右下的三停靠线性渐变（按 `x + y` 取色）。"""
    img = Image.new("RGB", (size, size))
    draw = ImageDraw.Draw(img)
    for i in range(2 * size):
        t = i / (2 * size - 1)
        if t <= 0.5:
            color = _lerp(GRADIENT_STOPS[0], GRADIENT_STOPS[1], t * 2)
        else:
            color = _lerp(GRADIENT_STOPS[1], GRADIENT_STOPS[2], (t - 0.5) * 2)
        draw.line([(i - size, 0), (i, size)], fill=color, width=2)
    return img


def _highlight(size: int) -> Image.Image:
    """左上角的柔光：一块发散的白斑，让渐变不显得平。返回的是 alpha 掩膜。"""
    layer = Image.new("L", (size, size), 0)
    radius = size * 0.78
    ImageDraw.Draw(layer).ellipse(
        [-size * 0.42, -size * 0.55, radius, radius], fill=52
    )
    return layer.filter(ImageFilter.GaussianBlur(size * 0.12))


def _tile_mask(size: int, supersample: int = 4) -> Image.Image:
    """圆角方形掩膜。先在 `supersample` 倍画布上画，再降采样，边缘才不起阶梯。"""
    big = size * supersample
    inset = round(big * TILE_INSET)
    radius = round((big - 2 * inset) * CORNER_RATIO)
    mask = Image.new("L", (big, big), 0)
    ImageDraw.Draw(mask).rounded_rectangle(
        [inset, inset, big - inset - 1, big - inset - 1], radius=radius, fill=255
    )
    return mask.resize((size, size), Image.LANCZOS)


@lru_cache(maxsize=None)
def _font(font_size: int) -> ImageFont.FreeTypeFont:
    """按字号取一个够粗的无衬线字体；全都找不到才退到 Pillow 内置字体。"""
    for path, index in FONT_CANDIDATES:
        if not Path(path).exists():
            continue
        try:
            font = ImageFont.truetype(path, font_size, index=index)
        except OSError:
            continue
        style = font.getname()[1].lower()
        if any(word in style for word in ("demi", "bold", "heavy", "medium", "regular")):
            return font
    try:
        return ImageFont.load_default(font_size)
    except TypeError:  # Pillow < 10.1 的内置字体没有字号参数
        return ImageFont.load_default()


def _ink_metrics(font: ImageFont.FreeTypeFont, text: str) -> tuple[int, int, int, int]:
    """字面墨迹的宽、高与左上偏移（按墨迹居中，比按行高居中更稳）。"""
    left, top, right, bottom = font.getbbox(text)
    return right - left, bottom - top, left, top


def _draw_letter(canvas: Image.Image, size: int, mask: Image.Image) -> None:
    """把首字母按字面墨迹贴在底板正中，带一层很轻的投影。"""
    inner = round(size * (1 - 2 * TILE_INSET))
    probe = _font(inner)
    _, probe_height, _, _ = _ink_metrics(probe, LETTER)

    font_size = max(1, round(inner * (inner * LETTER_HEIGHT) / max(1, probe_height)))
    font = _font(font_size)
    ink_w, ink_h, ink_left, ink_top = _ink_metrics(font, LETTER)
    x = (size - ink_w) // 2 - ink_left
    y = (size - ink_h) // 2 - ink_top

    # 投影：先画在透明层上再模糊，最后用底板掩膜裁掉溢出圆角的部分
    shadow = Image.new("L", (size, size), 0)
    ImageDraw.Draw(shadow).text(
        (x, y + round(SHADOW_OFFSET * size / CANVAS)), LETTER, font=font, fill=38
    )
    blur = max(1, round(SHADOW_BLUR * size / CANVAS * 0.6))
    shadow = shadow.filter(ImageFilter.GaussianBlur(blur))
    shadow_layer = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    shadow_layer.putalpha(ImageChops.multiply(shadow, mask))
    canvas.alpha_composite(shadow_layer)

    # 字母本体：白字，抗锯齿来自 L 掩膜
    ink = Image.new("L", (size, size), 0)
    ImageDraw.Draw(ink).text((x, y), LETTER, font=font, fill=255)
    glyph = Image.new("RGBA", (size, size), (255, 255, 255, 255))
    glyph.putalpha(ink)
    canvas.alpha_composite(glyph)


def _draw_artwork(canvas: Image.Image, size: int) -> None:
    """用 `logo-source.png` 顶替字母：按 `ARTWORK_FILL` 留边居中铺在底板里。"""
    art = Image.open(SOURCE_ARTWORK).convert("RGBA")
    if art.getchannel("A").getextrema()[0] == 255:
        # 没有透明通道：把接近白色的像素压成透明，免得白底 logo 在深色 Dock 上留一块白方
        art.putalpha(art.convert("L").point(lambda p: 0 if p > 242 else 255))

    inner = round(size * (1 - 2 * TILE_INSET))
    span = round(inner * ARTWORK_FILL)
    ratio = min(span / art.width, span / art.height)
    art = art.resize(
        (max(1, round(art.width * ratio)), max(1, round(art.height * ratio))),
        Image.LANCZOS,
    )
    canvas.alpha_composite(art, ((size - art.width) // 2, (size - art.height) // 2))


def compose(size: int = CANVAS) -> Image.Image:
    """画一枚图标：圆角渐变底板 + 居中的字母（或品牌图），圆角之外透明。"""
    mask = _tile_mask(size)

    # 1. 底板投影（先于底板合成，压在下面）
    plate = Image.new("L", (size, size), 0)
    plate.paste(SHADOW_ALPHA, (0, round(SHADOW_OFFSET * size / CANVAS)), mask)
    plate = plate.filter(ImageFilter.GaussianBlur(round(SHADOW_BLUR * size / CANVAS)))
    shadow = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    shadow.putalpha(plate)

    # 2. 外发光：把圆角掩膜高斯模糊后染成品牌紫，铺在底板之下
    glow_blur = max(1, round(size * GLOW_BLUR_RATIO))
    glow_mask = mask.filter(ImageFilter.GaussianBlur(glow_blur))
    glow = Image.new("RGBA", (size, size), (*GLOW_RGB, 0))
    glow.putalpha(glow_mask.point(lambda p: min(255, int(p * GLOW_ALPHA / 255))))

    # 3. 渐变 + 左上柔光，再按圆角掩膜切出底板
    tile = _gradient(size).convert("RGBA")
    tile.paste((255, 255, 255, 255), (0, 0), _highlight(size))
    tile.putalpha(mask)

    # 4. 一圈极淡的内描边：让底板边缘在深浅背景上都有轮廓
    inset = round(size * TILE_INSET)
    radius = round((size - 2 * inset) * CORNER_RATIO)
    stroke = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    ImageDraw.Draw(stroke).rounded_rectangle(
        [inset, inset, size - inset - 1, size - inset - 1],
        radius=radius,
        outline=(255, 255, 255, 58),
        width=max(1, round(size * 0.0035)),
    )
    stroke.putalpha(ImageChops.multiply(stroke.getchannel("A"), mask))
    tile = Image.alpha_composite(tile, stroke)

    # 4. 底板正中：品牌图优先，其次首字母
    if SOURCE_ARTWORK.exists():
        _draw_artwork(tile, size)
    else:
        _draw_letter(tile, size, mask)

    return Image.alpha_composite(Image.alpha_composite(shadow, glow), tile)


def _sheen(size: int, center: float) -> Image.Image:
    """一道沿对角方向的柔光带（`center` 是它在对角坐标上的位置 0..1）。"""
    layer = Image.new("L", (size, size), 0)
    draw = ImageDraw.Draw(layer)
    span = size * SHEEN_SPAN
    for i in range(2 * size):
        distance = abs(i / (2 * size - 1) - center) * 2 * size
        if distance >= span:
            continue
        alpha = int(96 * (1 - distance / span) ** 2)
        draw.line([(i - size, 0), (i, size)], fill=alpha, width=2)
    return layer.filter(ImageFilter.GaussianBlur(max(1, size * 0.004)))


def write_animation(dest: Path, size: int = 512, frames: int = 42, duration: int = 60) -> None:
    """出 GIF 动效预览：一道高光斜扫过底板，首尾都在画面外，循环时不跳帧。

    行程取底板自身在对角坐标上的跨度（`TILE_INSET` → `1 - TILE_INSET`）：
    高光带半宽 `SHEEN_SPAN` 已足够让它在起止帧只是角上的一抹淡光（实测 alpha ≤ 9），
    而行程若再往两端多写一截（草稿版是 -0.15..1.15），那截全在底板之外、每帧像素一致，
    Pillow 会把它们合并成一段静止——实测 22 帧里 20 帧是合并出来的，首尾各停 0.66 秒，
    扫光看起来像卡住。两端的淡光之间的接缝实测只有相邻帧步长的 1/36，看不出跳帧。
    """
    # 预览放在浅灰底上：GIF 只有 1 位透明，直接放透明底会让圆角出现锯齿黑边
    background = Image.new("RGBA", (size, size), (243, 244, 246, 255))
    base = Image.alpha_composite(background, compose(size))
    mask = _tile_mask(size)

    start = TILE_INSET
    end = 1 - TILE_INSET
    rendered = []
    for frame in range(frames):
        progress = frame / (frames - 1)
        # 缓入缓出：两头慢、中间快，扫光看起来不像匀速跑马灯
        eased = progress * progress * (3 - 2 * progress)
        sheen = ImageChops.multiply(_sheen(size, start + (end - start) * eased), mask)
        glow = Image.new("RGBA", (size, size), (255, 255, 255, 255))
        glow.putalpha(sheen)
        rendered.append(Image.alpha_composite(base, glow))
    gif = [frame.quantize(colors=128, method=Image.FASTOCTREE) for frame in rendered]
    gif[0].save(
        dest,
        save_all=True,
        append_images=gif[1:],
        duration=duration,
        loop=0,
        optimize=True,
        disposal=2,
    )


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
    # (基础边长, 是否需要 @2x 版本)：512@2x 就是 1024，少了这一档 Dock 里会发虚
    spec = [(16, True), (32, True), (128, True), (256, True), (512, True)]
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
    Image.open(png).save(
        dest,
        format="ICO",
        sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
    )


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--preview", action="store_true", help="只写预览（PNG + 动效 GIF），不出 icns/ico")
    args = ap.parse_args()

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    PREVIEW_DIR.mkdir(parents=True, exist_ok=True)
    if SOURCE_ARTWORK.exists():
        print(f"🎨 底板上用品牌图：{SOURCE_ARTWORK.name}")
    else:
        print(f"🔤 底板上用首字母：{LETTER}")

    tile = compose(CANVAS)
    tile.save(PREVIEW_DIR / "icon-tile.png")
    write_animation(PREVIEW_DIR / "icon-anim.gif")
    print(f"✅ 预览：{PREVIEW_DIR / 'icon-tile.png'}、{PREVIEW_DIR / 'icon-anim.gif'}")
    if args.preview:
        return 0

    # 三个交付物同源：Linux 用 png，mac 用 icns，Windows 用 ico
    tile.save(OUT_DIR / "icon.png")
    write_icns(OUT_DIR / "icon.png", OUT_DIR / "icon.icns")
    write_ico(OUT_DIR / "icon.png", OUT_DIR / "icon.ico")
    print(f"✅ 交付物写入 {OUT_DIR}（png / icns / ico；预览在 {PREVIEW_DIR}，不进版本库）")

    # 官网用同一枚标记（512 足够导航栏与 favicon 的 2x 显示）。
    # ⚠️ 2026-12-14 起官网源码不在本仓（`/frontend-web/` 已忽略）：这里**只有**那棵树在盘上时才写，
    # 免得在一份干净 clone 里凭空造出一个被忽略的目录；官网仓要换这一枚，把图标产物拷过去即可。
    if WEB_ASSET.parent.is_dir():
        tile.resize((512, 512), Image.LANCZOS).save(WEB_ASSET)
        print(f"✅ 官网标记写入 {WEB_ASSET}")
    else:
        print(f"ℹ️ 官网源码不在本仓（{WEB_ASSET.parent} 不存在）⇒ 跳过官网标记，{WEB_ASSET.name} 属于官网仓")
    return 0


if __name__ == "__main__":
    sys.exit(main())
