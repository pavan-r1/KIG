import json, sys, pathlib

p = pathlib.Path("services/api/app/main.py").resolve()
sys.path.insert(0, str(p.parent.parent))

app_mod = __import__("app.main", fromlist=["app"])
spec = app_mod.app.openapi()
pathlib.Path("routes.txt").write_text(json.dumps(spec, indent=2), encoding="utf-8")

for path, ops in spec.get("paths", {}).items():
    for method, details in ops.items():
        if method in ("get", "post", "put", "patch", "delete"):
            label = details.get("summary") or details.get("operationId")
            print(f"{method.upper():6} {path} -> {label}")
