"""
中间件包

这里以前 re-export 过 `resource_ownership`（按 model_class 反射的资源归属校验器）—— 那个校验器
从来没有一个路由用它，随着它服务的那批 SQL 内容表一起删了，死因由 `tests/test_module_imports.py`
那条封条钉住。中间件一律由 `app.main` 按子模块直接 import，不经本包。
""" 