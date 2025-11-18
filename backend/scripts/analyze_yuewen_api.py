#!/usr/bin/env python3
"""
分析阅文创作模板页面的 API 调用
使用 Playwright 来模拟浏览器并捕获网络请求
"""
import asyncio
import json
from playwright.async_api import async_playwright

async def analyze_yuewen_template(template_id: str):
    """分析阅文创作模板页面的网络请求"""
    
    api_calls = []
    
    async with async_playwright() as p:
        # 启动浏览器
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context(
            user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"
        )
        page = await context.new_page()
        
        # 监听网络请求
        async def handle_request(request):
            if 'template' in request.url.lower() or 'mindmap' in request.url.lower():
                api_calls.append({
                    'url': request.url,
                    'method': request.method,
                    'headers': dict(request.headers),
                    'post_data': request.post_data
                })
                print(f"📡 请求: {request.method} {request.url}")
        
        # 监听网络响应
        async def handle_response(response):
            if 'template' in response.url.lower() or 'mindmap' in response.url.lower():
                try:
                    body = await response.text()
                    print(f"✅ 响应: {response.url}")
                    print(f"   状态: {response.status}")
                    print(f"   内容长度: {len(body)}")
                    
                    # 尝试解析 JSON
                    try:
                        data = json.loads(body)
                        print(f"   JSON 数据: {json.dumps(data, ensure_ascii=False, indent=2)[:500]}...")
                    except:
                        print(f"   内容预览: {body[:200]}...")
                except Exception as e:
                    print(f"   错误: {e}")
        
        page.on('request', handle_request)
        page.on('response', handle_response)
        
        # 访问页面
        url = f"https://pcwrite.yuewen.com/authorh5/templateshare/{template_id}"
        print(f"\n🌐 访问页面: {url}\n")
        
        await page.goto(url, wait_until='networkidle', timeout=30000)
        
        # 等待页面完全加载
        await asyncio.sleep(5)
        
        # 获取页面内容
        content = await page.content()
        
        # 查找可能包含数据的 script 标签
        scripts = await page.evaluate('''() => {
            const scripts = Array.from(document.querySelectorAll('script'));
            return scripts.map(s => ({
                src: s.src,
                content: s.textContent ? s.textContent.substring(0, 500) : ''
            }));
        }''')
        
        print("\n📜 Script 标签:")
        for i, script in enumerate(scripts):
            if script['content'] and ('template' in script['content'].lower() or 'mindmap' in script['content'].lower()):
                print(f"\nScript {i}:")
                print(f"  Src: {script['src']}")
                print(f"  Content: {script['content'][:200]}...")
        
        await browser.close()
    
    print("\n\n📊 捕获到的 API 调用:")
    for call in api_calls:
        print(f"\n{call['method']} {call['url']}")
        if call['post_data']:
            print(f"  POST Data: {call['post_data']}")
    
    return api_calls

if __name__ == "__main__":
    template_id = "B7ZKTCd7"
    asyncio.run(analyze_yuewen_template(template_id))
