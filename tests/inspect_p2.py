"""Inspect P2ImMessageReceiveV1 object structure."""
import os, json

# Find the lark_oapi package
import lark_oapi
pkg_path = os.path.dirname(lark_oapi.__file__)
print(f"lark_oapi path: {pkg_path}")

# Walk to find the P2ImMessageReceiveV1 class
for root, dirs, files in os.walk(pkg_path):
    for f in files:
        if f.endswith('.py') and 'message' in f.lower():
            full = os.path.join(root, f)
            with open(full) as fh:
                content = fh.read()
                if 'P2ImMessageReceiveV1' in content:
                    print(f"\nFound in: {full}")
                    print(content[:2000])
