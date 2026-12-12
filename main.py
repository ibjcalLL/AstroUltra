"""Buildozer entry point for AstroUltra."""
import os
import runpy

if os.getenv("ASTROTRINITY_SERVER", "").strip().lower() in ("1", "true", "yes"):
    runpy.run_module("astrotrinity", run_name="__main__")
else:
    from astrotrinity import run_host_app
    run_host_app()
