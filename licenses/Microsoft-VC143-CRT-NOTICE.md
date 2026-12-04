# Aviso: runtime redistribuible de Microsoft Visual C++ (Windows x64)

En la edición que los incluya, `msvcp140.dll`, `msvcp140_1.dll`,
`vcruntime140.dll` y `vcruntime140_1.dll` son archivos Microsoft, no código de
PS2 Studio ni de Play!, y no están sujetos a la licencia MIT del frontal. El
empaquetado previsto los copia sin cambios de la carpeta oficial
`VC/Redist/MSVC/<versión>/x64/Microsoft.VC143.CRT` del SDK instalado. No usar
DLLs de repositorios ajenos ni de `System32` como fuente de redistribución.

Consulte [archivos de código distribuible de Visual Studio 2022](https://learn.microsoft.com/en-us/visualstudio/releases/2022/redistribution)
y [términos aplicables a su edición de Visual Studio](https://visualstudio.microsoft.com/license-terms/).
La redistribución está sujeta al listado REDIST y a los términos del
producto/licencia utilizados por quien prepara el candidato; este aviso no
concede una licencia independiente. Los archivos incluidos y su versión,
origen y SHA-256 deben corresponder al registro `MSVC-REDIST.json` generado en
la compilación. Conservar evidencia de firma Microsoft y origen del SDK.

Los runtimes MSVC/UCRT empotrados en `PS2Studio.exe` por la cadena oficial de
CPython/PyInstaller son un conjunto distinto de las cuatro DLLs del motor.
Identificarlos en la auditoría recursiva y validar sus orígenes y términos
antes de afirmar que el manifiesto cubre todo el ZIP. Véase
[implementación y redistribución de Universal CRT](https://learn.microsoft.com/cpp/windows/universal-crt-deployment).
