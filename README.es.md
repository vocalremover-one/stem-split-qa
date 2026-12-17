# stem-split-qa

[English](./README.md) | Español

CLI ligero en **Python + FFmpeg (sin dependencias externas)** para auditar la calidad de separación en **4 stems** (`vocals`, `drums`, `bass`, `other`) antes de llevar las pistas a tu DAW o mesa DJ, y para exportar mezclas personalizadas en WAV de 16 bits sin clipping.

La mayoría de los fallos tras separar una canción en stems no se notan hasta que ya estás ensayando o mezclando:
- Haces una prueba de fase (`original - suma(4 stems)`) sobre archivos MP3 y te sale un SNR negativo (`-2.5 dB`), cuando en realidad el culpable es el **retardo de 25 ms del codificador LAME MP3**, no el modelo de separación.
- Escuchas el stem de voz en auriculares y parece limpio, pero al sonar en un subwoofer de club aparece un zumbido por debajo de `120 Hz` (`-27 dBFS`).
- Silencias el bajo para practicar, subes la batería `+2.5 dB` para recuperar el golpe del bombo y la suma directa en PCM recorta casi dos mil muestras en el estribillo.

`stem-split-qa` detecta estos problemas usando únicamente Python 3.9+ y `ffmpeg`/`ffprobe`.

> **¿Aún no tienes los 4 stems separados?** Esta herramienta audita y mezcla pistas ya separadas (con Demucs, HTDemucs, BS-RoFormer, UVR o cualquier separador online). Si necesitas dividir primero una canción en `Vocals`, `Drums`, `Bass` y `Other` directamente en el navegador con vista previa de 60 segundos, puedes usar [VocalRemover.one Stem Splitter](https://vocalremover.one/stem-splitter) y pasar los stems resultantes por este CLI.

## Instalación

Requiere **Python 3.9+** y **`ffmpeg` / `ffprobe`** en tu `PATH`.

```bash
git clone https://github.com/vocalremover-one/stem-split-qa.git stem-split-qa
cd stem-split-qa
pip install -e .
```

## Comandos principales

### 1. Inspección previa de la canción original (`inspect`)
Mide frecuencia de muestreo, bitrate, picos, factor de cresta, porcentaje de clipping, correlación estéreo L/R, relación Mid/Side y energía en 4 bandas espectrales:

```bash
stem-split-qa inspect original.mp3
```

### 2. Auditoría de los 4 stems y prueba de reconstrucción (`audit`)
Analiza cada stem (`vocals`, `drums`, `bass`, `other`), detecta residuos típicos (`<120 Hz` en voces, `>6 kHz` en `other`, `>1 kHz` en bajo) y alinea automáticamente el retardo del códec MP3 (por ejemplo `+1105 samples` / `25.06 ms`) antes de calcular el residuo de reconstrucción:

```bash
stem-split-qa audit \
  --original original.mp3 \
  --vocals vocals.mp3 \
  --drums drums.mp3 \
  --bass bass.mp3 \
  --other other.mp3
```

![Alineación automática del retardo MP3 en la prueba nula](assets/01-null-test-mp3-delay.png)

![Huella espectral y anchura estéreo Mid/Side por stem](assets/02-four-stem-energy-stereo-map.png)

### 3. Mezcla personalizada en WAV con protección contra clipping (`mix`)
Combina los 4 stems en coma flotante de 32 bits, comprueba el pico real de toda la canción y aplica atenuación uniforme solo si supera el techo configurado (por defecto `-1.0 dBFS`):

```bash
stem-split-qa mix \
  --vocals vocals.mp3 --drums drums.mp3 --bass bass.mp3 --other other.mp3 \
  --preset drumless \
  -o drumless-playalong.wav
```

![Protección de headroom frente a suma directa con clipping](assets/03-headroom-guard-comparison.png)

Presets incluidos: `full`, `instrumental`, `acapella`, `drumless`, `bassless`, `harmony-guide`, `rhythm-section`. Todos aceptan ajustes manuales con `--vocals-gain`, `--drums-gain`, `--bass-gain`, `--other-gain` y salida `--json`.

## Tests

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

## Herramienta online relacionada

Separación de audio en 4 stems (`Vocals`, `Drums`, `Bass`, `Other`) en el navegador con vista previa gratuita de 60 segundos y exportación WAV personalizada: <https://vocalremover.one/stem-splitter>

## Licencia

MIT
