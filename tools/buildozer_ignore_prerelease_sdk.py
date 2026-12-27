"""Prevent Buildozer from selecting prerelease Android build-tools."""

from pathlib import Path

from buildozer.targets import android


source = Path(android.__file__)
text = source.read_text()

old = '            build_tools_versions.append(parse(version))\n'
new = (
    '            if any(marker in version.lower() for marker in (\n'
    '                    "alpha", "beta", "rc", "preview")):\n'
    '                continue\n'
    '            build_tools_versions.append(parse(version))\n'
)

if old not in text:
    raise RuntimeError("Buildozer build-tools parsing code was not found")

source.write_text(text.replace(old, new, 1))
print(f"Patched {source} to ignore prerelease Android build-tools")
