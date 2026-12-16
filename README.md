# ZampoTAB v1.01 🎶
**Editor libre de tablaturas y partituras multipista para Siku y tropas andinas.**

*«Aprende, crea y comparte»*  
Diseñado por **Josué Morales (Joshuamalmsteen)** — Cajamarca, Perú.  
Programado con asistencia de Inteligencia Artificial (Google Gemini) bajo licencia **GNU GPL v3.0**.

## ✨ Características principales
- **Tablatura (Arka / Ira) + Pentagrama sincronizado:** Escribe con teclado (`1..8`) o haciendo clic/arrastrando notas en el pentagrama.
- **Cortes completos de tropa:** **Chili (Chuli)**, **Siku (Malta)**, **Zanka (Basto)** y **Toyo** con transposición de octava real y claves correspondientes.
- **Afinaciones y Reafinación:** Sol Mayor / Mi Menor, Fa Mayor / Re Menor y Mib Mayor / Do Menor, más **reafinación individual por caña** con alteraciones accidentales (`♯`, `♭`, `♮`) en el pentagrama.
- **Articulaciones y métrica:** Tresillos (`T` / `3`) agrupados de 3 en 3, Ligaduras (`L`), Barridos de tubos (`G`), Cortes de respiración (`R`) y cambios de compás (`4/4`, `2/4`, `3/4`, `6/8`, `5/4`).
- **Trenzado de dos músicos (`Arka / Ira`):** Separa automáticamente una melodía en dos pistas independientes paneadas a izquierda y derecha para ensayar el trenzado silenciando una voz.
- **Modo Tropa (DAW):** Vista horizontal apilada con controles de Mute, Solo, Volumen, Paneo, Metrónomo y Cuenta atrás.
- **Exportación profesional a PDF (A4):** Individual, todas las pistas por separado, Tablatura compacta o Partitura General de Tropa.

## 📥 Descarga e Instalación (Windows, macOS y Linux)
Puedes descargar los instaladores listos para usar desde la sección **Releases** de este repositorio:

- **Windows (`ZampoTAB-Windows-x64.zip`):**
  1. Descomprime el archivo `.zip` en cualquier carpeta y ejecuta **`ZampoTAB.exe`**.
  2. *Nota de primera ejecución:* Como el proyecto es software libre sin certificado comercial de pago, si Windows SmartScreen muestra *"Windows protegió su PC"*, haz clic en **Más información** -> **Ejecutar de todas formas**.

- **macOS (`ZampoTAB-macOS-AppleSilicon.zip` y `ZampoTAB-macOS-Intel.zip`):**
  1. Descarga la versión correspondiente a tu Mac (**Apple Silicon** para M1/M2/M3/M4 o **Intel** para Macs con procesador Intel).
  2. Descomprime el archivo y mueve **`ZampoTAB.app`** a tu carpeta *Aplicaciones*.
  3. *Nota de primera ejecución (Gatekeeper):* Al no contar con firma de pago de Apple Developer, haz **clic derecho sobre ZampoTAB.app -> Abrir** (o ve a *Ajustes del Sistema -> Privacidad y seguridad* y pulsa **Abrir de todos modos**).

- **Linux (`ZampoTAB-1.0.1-amd64.deb` y `ZampoTAB-1.0.1-x86_64.AppImage`):**
  - **Ubuntu / Debian (`.deb`):** `sudo apt install ./ZampoTAB-1.0.1-amd64.deb`
  - **Portable universal (`.AppImage`):** `chmod +x ZampoTAB-1.0.1-x86_64.AppImage && ./ZampoTAB-1.0.1-x86_64.AppImage`

## 💻 Requisitos del Sistema y Compatibilidad de Procesadores

ZampoTAB es una aplicación ligera; sin embargo, los paquetes precompilados oficiales usan binarios modernos de Qt6 (`PySide6`), los cuales requieren instrucciones de CPU **SSE4.2**. En equipos más antiguos (64 bits con **SSE2**), el programa funciona perfectamente ejecutándolo desde el código fuente con los paquetes nativos de la distribución.

| Plataforma / Modo de uso | Sistema Operativo mínimo | Procesador más antiguo compatible | RAM / Espacio |
| :--- | :--- | :--- | :--- |
| **Instaladores oficiales** (`.exe`, `.deb`, `.AppImage`) | Windows 10/11 (64-bit) o Linux x86_64 (glibc ≥ 2.31) | **Intel:** Core i3/i5/i7 1.ª Gen (*Nehalem*, 2008+)<br>**AMD:** Serie FX (*Bulldozer*, 2011+) o Jaguar/Puma (2013+) | 2 GB RAM / 180 MB |
| **macOS (Apple Silicon / Intel)** | macOS 11 Big Sur o superior | Mac con chip **Apple M1** (2020+) o **Intel Core** (2013+) | 4 GB RAM / 200 MB |
| **Código fuente en Linux** *(PCs y Macs antiguos)* | Manjaro / Arch, Debian, Ubuntu, Fedora (64-bit) | **Intel:** Pentium 4 (64-bit) / **Core 2 Duo** (2004–2006+)<br>**AMD:** **Athlon 64 / Turion 64** (2003–2005+) | 1 GB RAM / 80 MB |

## 🛠️ Ejecución y Compilación desde Código Fuente

Si deseas colaborar en el desarrollo, empaquetar tu propio binario o usar ZampoTAB en una computadora antigua (como un **Core 2 Duo** o **Athlon 64** donde los instaladores oficiales arrojan `Illegal instruction`), sigue los pasos según tu sistema:

### 1. En Linux antiguos (Manjaro / Arch Linux) — *Usa Qt6 nativo compatible con Core 2 Duo y otros procesadores antiguos*
```bash
sudo pacman -S --needed git python pyside6 fluidsynth soundfont-fluid python-pip
git clone https://github.com/joshuamalmsteen/ZampoTAB ~/ZampoTab
pip install --user --break-system-packages pyfluidsynth
python3 ~/ZampoTab/main.py
```

### 2. En Ubuntu / Debian (Desarrollo general)
```bash
sudo apt update && sudo apt install -y git python3 python3-venv python3-pip libfluidsynth3 fluid-soundfont-gm
git clone https://github.com/joshuamalmsteen/ZampoTAB ~/ZampoTab
cd ~/ZampoTab
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
python3 main.py
```

### 3. Generar un ejecutable independiente con PyInstaller (Opcional)
Con el entorno virtual activo (o Python configurado en Windows/macOS/Linux):
```bash
pip install pyinstaller pillow
pyinstaller --noconfirm --windowed --name ZampoTAB --add-data "assets:assets" --add-data "LICENSE:." main.py
```
*(En Windows cambia el separador `--add-data "assets;assets" --add-data "LICENSE;."` e instala FluidSynth para incluir sus `.dll`).*

## 💬 Soporte, Reporte de Fallos y Sugerencias
Si encuentras algún error o tienes ideas para mejorar **ZampoTAB**, puedes abrir un reporte en la pestaña **Issues** de este repositorio indicando tu sistema operativo (Windows, macOS o Linux) y los pasos para reproducir el problema.
