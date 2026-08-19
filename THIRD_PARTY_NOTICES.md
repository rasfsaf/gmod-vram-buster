# Third-party notices

## VTFEdit Reloaded / VTFLib

The optimizer downloads the official `VTFEdit_Reloaded_v2.1.10.zip` release from
<https://github.com/Sky-rym/VTFEdit-Reloaded> and verifies this SHA-256 before use:

`9b221a3f3e00502275f5eda79305ec4bcb0032dc7905620cd02d4f74992ba4d7`

VTFEdit Reloaded and VTFLib are distributed under the GNU Lesser General Public
License 2.1. Their binaries are not stored in this repository.

## Microsoft Visual C++ Runtime

Release builds embed the x64 `msvcp140.dll` and `vcruntime140.dll` redistributable
runtime files and install them privately next to VTFCmd. They are used only to
satisfy VTFEdit Reloaded's runtime dependency and are covered by the Microsoft
Visual C++ Redistributable licensing terms. No system-wide runtime installation
or administrator access is performed.

## Garry's Mod tools

The user's installed `gmad.exe` is not redistributed. The optimizer's GMA reader
is an independent implementation used for selective, read-only extraction.
