# Preparar un ZIP con avisos revisados

El flujo de diagnóstico puede generar un candidato técnico interno, pero no una descarga pública. Antes de preparar un ZIP redistribuible, usa el ZIP **interno** (no su contenedor exterior de GitHub Actions) que salió de la compilación, aún sin el MIT/NOTICE ni el manifiesto definitivo:

```powershell
python tools/stage_play_notices.py PS2Studio-Play-internal.zip --qt-sdk `$env:QT_ROOT_DIR --draft-review play-review.json
```

El borrador contiene hashes y campos pendientes; no es una aprobación y no prepara un ZIP. No editar hashes para admitir un candidato que haya cambiado: rehacer el borrador y la revisión para el archivo exacto. Los hashes de binarios empotrados corresponden al formato almacenado en el CArchive de PyInstaller. La revisión fija la versión del SDK usado, incluida la versión PE por archivo Microsoft. Si cambian las dependencias, se debe preparar el texto original correspondiente y actualizar la lista de componentes; el programa rechaza nombres no reconocidos, hashes distintos y cambios de cadena.

## Evidencia para completar la revisión

- `source_commit`: commit exacto indicado en la descarga y el registro de compilación.
- `toolchain`: comparar con el registro del build (Qt 5.15.2, CPython 3.12.10 y PyInstaller 6.22.3). No dejar constancia de una versión que solo aparezca en el borrador.
- `qt_source_build_match` y `qt_replacement_verified`: evidencia del SDK, fuentes y configuración correspondiente, y prueba de cargar una compilación Qt compatible con las DLL/plugins sustituidos. `qt_source_delivery_base` indica la ubicación HTTPS donde se dará acceso equivalente a los fuentes correspondientes. Las tres copias locales deben coincidir exactamente con el [lock de Qt](../licenses/qt-corresponding-source-5.15.2.json). Si se modifica Qt, este procedimiento y lock deben actualizarse para cubrir los fuentes reales, no los originales.
- `play_linker_inventory`: evidencia del enlace y atribuciones estáticas de Play! (no solo el listado de DLLs). Los avisos adicionales revisados se indican en `additional_play_notices` y deben estar ya en `licenses/`.
- `frozen_runtime_inventory`: evidencia de las versiones y avisos de lo empotrado en el frontend. Para otros avisos revisados, usar `additional_python_notices` con archivos realmente añadidos a `licenses/`.
- `microsoft_redist_rights`: evidencia de la instalación y términos de redistribución aplicables a las DLLs firmadas. `vc_redist_version` es la versión de la carpeta oficial; `vc_redist_file_versions` fija el FILEVERSION PE de cada DLL, que puede tener otra revisión respecto de la carpeta. El programa comprueba que coincidan las cuatro DLL, registro de compilación y huellas.
- `microsoft_frozen_runtime_origin` y `frozen_crt_version`: evidencia y versión del runtime dentro del EXE de Python, por separado del runtime del motor.

Cada campo de evidencia requiere una referencia real a un registro o explicación verificable. El programa no puede certificar derechos de redistribución ni verificar por sí solo que el futuro sitio sirva los archivos; conserva ese juicio para la revisión. Para preparar el ZIP tras completarla:

```powershell
python tools/stage_play_notices.py PS2Studio-Play-internal.zip --qt-sdk `$env:QT_ROOT_DIR --qt-source-dir qt-source --review play-review.json --out PS2Studio-Play-candidate.zip
python tools/audit_play_package.py PS2Studio-Play-candidate.zip --qt-root `$env:QT_ROOT_DIR --expected-qt 5.15.2.0 --expected-python 312
```

El script no pisa archivos existentes. Conserva los bytes de los binarios, incorpora los avisos y verifica el manifiesto del ZIP nuevo. La aprobación técnica y la publicación son pasos separados: usar [puertas de aceptación](PLAY_RELEASE_ACCEPTANCE.md), y comprobar el acceso a los archivos fuente junto a la descarga antes de anunciarla.
