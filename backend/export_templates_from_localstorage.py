"""
导出前端 localStorage 中的模板数据
运行此脚本后，将输出的 JavaScript 代码复制到浏览器控制台执行
"""

print("""
请在浏览器开发者工具的 Console 中执行以下代码：

// 1. 导出 localStorage 中的模板数据
const data = JSON.parse(localStorage.getItem('novel-storage'))
const templates = data?.state?.importedTemplates || []

console.log('找到模板数量:', templates.length)

// 2. 转换为 JSON 格式
const jsonData = JSON.stringify(templates, null, 2)

// 3. 下载为文件
const blob = new Blob([jsonData], { type: 'application/json' })
const url = URL.createObjectURL(blob)
const a = document.createElement('a')
a.href = url
a.download = 'outline_templates_export.json'
a.click()
URL.revokeObjectURL(url)

console.log('✅ 模板数据已导出到 outline_templates_export.json')

// 4. 同时在控制台输出（以便复制）
console.log('模板数据:', jsonData)

执行完成后，将下载的 JSON 文件放到 backend 目录下，然后运行导入脚本。
""")
