"""Runtime policy: fabricated fixtures are opt-in and never used by the app by default."""
import os

def demo_data_allowed() -> bool:
    return os.getenv('BOLO_ALLOW_DEMO_DATA', '0').lower() in {'1','true','yes'}
