"""The hook stands alone, so it carries its own copy of the port number. It must agree
with the app's, which the installer uses too."""
import os
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
import hubert_hook
import install
from hubert_app import config

assert hubert_hook.PORT == install.PORT == config.PORT, (hubert_hook.PORT, install.PORT, config.PORT)
print("ALL OK")
