from collections import defaultdict

from app.tools.loader import auto_load_tools
from app.tools.registry import get_tool_registry

auto_load_tools()
by_cat = defaultdict(list)
for t in get_tool_registry().list_tools():
    by_cat[str(getattr(t, "category", "?")).split(".")[-1]].append(t.name)
for cat, names in sorted(by_cat.items()):
    print(f"{cat} ({len(names)}):", " ".join(sorted(names)))
