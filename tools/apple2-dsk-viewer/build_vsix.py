#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Empaquete l'extension Apple II DSK Viewer en fichier .vsix sans dependance npm."""

import json
import os
import zipfile

ROOT = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(ROOT, "package.json"), "r", encoding="utf-8") as f:
    pkg = json.load(f)

NAME = pkg["name"]
PUBLISHER = pkg["publisher"]
VERSION = pkg["version"]
DISPLAY_NAME = pkg["displayName"]
DESCRIPTION = pkg["description"]
ENGINE = pkg["engines"]["vscode"]

OUT_VSIX = os.path.join(ROOT, f"{NAME}-{VERSION}.vsix")

CONTENT_TYPES = """<?xml version="1.0" encoding="utf-8"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Default Extension=".vsixmanifest" ContentType="text/xml"/>
  <Default Extension=".json" ContentType="application/json"/>
  <Default Extension=".js" ContentType="application/javascript"/>
  <Default Extension=".css" ContentType="text/css"/>
  <Default Extension=".py" ContentType="text/x-python"/>
  <Default Extension=".md" ContentType="text/markdown"/>
</Types>
"""

MANIFEST = f"""<?xml version="1.0" encoding="utf-8"?>
<PackageManifest Version="2.0.0" xmlns="http://schemas.microsoft.com/developer/vsx-schema/2011">
  <Metadata>
    <Identity Language="en-US" Id="{NAME}" Version="{VERSION}" Publisher="{PUBLISHER}"/>
    <DisplayName>{DISPLAY_NAME}</DisplayName>
    <Description xml:space="preserve">{DESCRIPTION}</Description>
    <Categories>Visualization,Other</Categories>
    <Properties>
      <Property Id="Microsoft.VisualStudio.Code.Engine" Value="{ENGINE}"/>
    </Properties>
  </Metadata>
  <Installation>
    <InstallationTarget Id="Microsoft.VisualStudio.Code"/>
  </Installation>
  <Dependencies/>
  <Assets>
    <Asset Type="Microsoft.VisualStudio.Code.Manifest" Path="extension/package.json" Addressable="true"/>
  </Assets>
</PackageManifest>
"""

INCLUDE_FILES = [
    "package.json",
    "extension.js",
    "README.md",
    os.path.join("media", "webview.css"),
    os.path.join("media", "webview.js"),
    os.path.join("scripts", "dsk_bridge.py"),
    os.path.join("scripts", "disk_forensics.py"),
    os.path.join("scripts", "list_cat.py"),
]


def main():
    with zipfile.ZipFile(OUT_VSIX, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", CONTENT_TYPES)
        zf.writestr("extension.vsixmanifest", MANIFEST)
        for rel in INCLUDE_FILES:
            src = os.path.join(ROOT, rel)
            arc = "extension/" + rel.replace("\\", "/")
            zf.write(src, arc)
    print(f"VSIX cree : {OUT_VSIX} ({os.path.getsize(OUT_VSIX)} octets)")


if __name__ == "__main__":
    main()
