"""The hook, the installer and the app each stand alone, so each carries the port number.
They must agree."""
import os
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
import hubert_hook
import install
from hubert_app import config

assert hubert_hook.PORT == install.PORT == config.PORT, (hubert_hook.PORT, install.PORT, config.PORT)
print("ALL OK")
