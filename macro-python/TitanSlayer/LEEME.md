# TitanSlayer 5.15

## Compilar el `.exe` en Windows 10/11
1. Instalá Python 3.10 o superior desde python.org y marcá “Add to PATH”.
2. Extraé toda la carpeta y ejecutá `compilar_exe.bat`. La compilación instala sus dependencias desde Internet.
3. El resultado es `TitanSlayer_Owner.exe` en esta carpeta. El nombre del ejecutable se conserva por compatibilidad; la aplicación requiere licencia online para habilitar el macro.

Para ejecutar desde Python: `pip install -r requirements.txt` y `python TitanSlayer_Owner.py`.

## Licencia
Al iniciar se requiere conexión y una key aceptada por TitanFlow. La verificación usa `POST https://titanflow-license.titanflow-license-260.workers.dev/api/license/verify` con key, HWID, nombre y versión de la aplicación. Solo `status: "valid"` habilita el acceso; no se aceptan sesiones locales como sustituto. El botón **Obtener Key** abre `https://titanflow-site.titanflow-license-260.workers.dev/get-key`.

## Recursos y rutas
Al ejecutar el `.py`, `config.json`, `spawns/`, `contadores/` e `indicadores/` se usan desde la carpeta del proyecto. En el ejecutable PyInstaller, los recursos incluidos se leen desde `_MEIPASS`; al primer inicio se copian la configuración y las carpetas de datos a `%LOCALAPPDATA%\TitanSlayer`, que es la ubicación escribible. `assets/` (incluido el icono) se carga desde los recursos empaquetados. Si ya tenías datos junto al `.exe`, se priorizan al inicializar la carpeta de usuario.

## Atajos y detección
- **F6** registra en el log la mejor coincidencia de spawn (%) y graba una ruta nueva para el spawn seleccionado. El monitor de F6 solo detecta la pantalla de carga para mostrar **CARGANDO MAPA**; **F8** finaliza la grabación.
- **F7** ejecuta el macro y, en modo multi-spawn, busca el spawn, muestra el nombre/porcentaje y controla Retry. El banner muestra **DETECTANDO RETRY** y luego **RETRY LOCALIZADO** cuando corresponde.
- `indicadores/loading_outskirts.png` permite reconocer `LOADING` en la franja inferior central y mostrar **CARGANDO MAPA** durante F6/F7.

Antes de usarlo, revisá las rutas grabadas, confirmá Retry y probá que las plantillas de resultado y contadores correspondan a tu interfaz de juego.
