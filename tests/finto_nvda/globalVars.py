import os, types
appDir = os.environ.get("FINTO_APPDIR", "/tmp/fintoNVDA")
appArgs = types.SimpleNamespace(secure=False, configPath=os.environ.get("FINTO_CONFIG", "/tmp/fintoConfig"))
