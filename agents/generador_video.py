"""
GeneradorVideo — sexto agente del pipeline.

Combina, escena por escena, la imagen fija (Visual) con su audio completo
(Narracion) en un MP4 individual, y después concatena todos esos MP4 en un
único video_final.mp4. Usa exclusivamente FFmpeg vía subprocess — no
MoviePy, no OpenCV, no imageio, no PyAV.

Este Sprint (6.0) SOLO ensambla: sin zoom, sin Ken Burns, sin paneos, sin
transiciones, sin subtítulos, sin overlays, sin música. La imagen
permanece estática durante toda la duración del audio.

Diferencia deliberada con los agentes anteriores (Narrador, GeneradorVisual):
esos agentes trabajan 100% en memoria porque hablan con APIs que devuelven
bytes. Este agente NO puede hacer lo mismo: el método "oficial" de FFmpeg
para concatenar sin recomprimir (concat demuxer + `-c copy`) exige que los
.mp4 de entrada ya existan como archivos reales en disco — no hay forma
honesta de lograrlo con bytes en memoria. Por eso este agente recibe rutas
explícitas (carpeta_imagenes, carpeta_audio, carpeta_video) en vez de
bytes. La convención de nombres de esas carpetas sigue siendo decisión
exclusiva de quien orquesta el pipeline (main.py, vía utils/video_utils.py)
— el agente solo usa las rutas que le pasan, nunca las inventa.

Atomicidad: si CUALQUIER escena falla (ffmpeg explota, o la duración
medida del mp4 resultante no coincide con la duración real de su audio de
origen), o si falla la concatenación final, se eliminan todos los .mp4 que
ya se hubieran creado en esta corrida y se lanza VideoGeneratorError —
nunca queda un video parcial en disco.

CORRECCION (post Sprint 6.0): la duración de referencia de cada escena
para sincronizar y validar el video se mide con ffprobe DIRECTAMENTE sobre
el archivo de audio, en el momento de generar el video — nunca se confía
en `escena_audio.duracion_real_segundos` (el valor que trae Narracion).
Motivo: ese valor lo calculó el Narrador con `mutagen`, que para MP3s sin
un header Xing/VBRI confiable (frecuente en audio generado por streaming,
como Edge TTS) puede estimar mal la duración a partir del bitrate
declarado y el tamaño del archivo, en vez de leer los frames reales. Eso
puede producir diferencias de más de un segundo entre lo que Narracion
"cree" que dura el audio y lo que realmente dura. `ffprobe` sí lee el
archivo real, así que es la única fuente de verdad que usa este agente
para decidir cuánto debe durar cada escena — el campo de Narracion se
sigue usando para identificar el archivo de cada escena, pero no para
ninguna decisión de duración.

SPRINT 6.1 — movimiento cinematográfico: cuando VIDEO_MOTION_ENABLED=true,
la imagen deja de ser estática y se anima con un filtro `zoompan` de
FFmpeg (zoom in/out, paneo horizontal), eligiendo el movimiento de forma
determinística por escena (nunca aleatoria). Esto NO toca la lógica de
sincronización del Sprint 6.0: la duración del video sigue viniendo
exclusivamente del audio real medido con ffprobe — el movimiento se anima
para que dure EXACTAMENTE esa cantidad de frames, ni un frame más. Con
VIDEO_MOTION_ENABLED=false (default si no está seteada), el comportamiento
es idéntico byte a byte al Sprint 6.0: imagen estática + audio.
"""

import logging
import os
import subprocess
from pathlib import Path

from pydantic import ValidationError

from models.narracion import Narracion
from models.visual import Visual
from models.video import Video

logger = logging.getLogger(__name__)

NOMBRE_ARCHIVO_ESCENA = "escena_{:02d}.mp4"
NOMBRE_ARCHIVO_FINAL = "video_final.mp4"
NOMBRE_LISTA_CONCAT = "_concat_list.txt"

# Tolerancia entre la duracion del audio de origen y la duracion medida del
# mp4 resultante -- FFmpeg redondea al frame mas cercano, no a 0.000s.
TOLERANCIA_DURACION_SEGUNDOS = 0.3

# Ciclo determinístico de movimientos (Sprint 6.1): NO es aleatorio a
# proposito, para que la misma corrida sea reproducible. Sigue exactamente
# el patron pedido: escena 1 -> zoom_in, 2 -> pan_right, 3 -> zoom_out,
# 4 -> pan_left, y se repite si hay mas escenas (escena 5 -> zoom_in, ...).
CICLO_MOVIMIENTOS = ["zoom_in", "pan_right", "zoom_out", "pan_left"]

# Factor de sobre-escalado antes de aplicar zoompan: le da al filtro
# resolucion de sobra para hacer zoom/paneo suaves sin pixelar, sin
# disparar el costo de CPU como haria un escalado fijo enorme (ej. 8000px,
# receta comun en tutoriales, pero innecesaria para un zoom maximo de 1.1-1.2x).
FACTOR_SOBRE_ESCALADO = 2


class VideoGeneratorError(Exception):
    """Error propio del agente. Se lanza ante la primera escena que falle,
    o si falla la concatenación final — y garantiza que ningún .mp4
    parcial de esta corrida quede en disco."""


def _leer_config_movimiento() -> dict:
    """Lee la configuracion de movimiento del entorno UNA vez por corrida.
    VIDEO_MOTION_ENABLED=false (o ausente) reproduce exactamente el
    comportamiento del Sprint 6.0 -- imagen estatica, sin ningun filtro
    nuevo en el comando de FFmpeg."""
    return {
        "activado": os.getenv("VIDEO_MOTION_ENABLED", "false").strip().lower() == "true",
        "estilo": os.getenv("VIDEO_MOTION_STYLE", "auto").strip().lower(),
        "zoom_max": float(os.getenv("VIDEO_MOTION_ZOOM_MAX", "1.15")),
        "fps": int(os.getenv("VIDEO_MOTION_FPS", "30")),
    }


def _elegir_movimiento(numero: int, estilo: str) -> str:
    """Selecciona el movimiento de la escena de forma determinística.

    Si `estilo` es uno de los movimientos del ciclo (ej. "zoom_in"), se usa
    ESE movimiento fijo para todas las escenas. Si es "auto" (default) o
    cualquier otro valor no reconocido, se recorre CICLO_MOVIMIENTOS segun
    el numero de escena, repitiendo el patron cuando hay mas escenas que
    movimientos. Nunca hay aleatoriedad."""
    if estilo in CICLO_MOVIMIENTOS:
        return estilo
    return CICLO_MOVIMIENTOS[(numero - 1) % len(CICLO_MOVIMIENTOS)]


def _correr_ffmpeg(args: list[str]) -> None:
    """Ejecuta un comando de ffmpeg. Lanza RuntimeError con el stderr si
    el proceso termina con codigo distinto de 0 — fail fast, sin dejar
    pasar un video corrupto o incompleto."""
    resultado = subprocess.run(args, capture_output=True, text=True)
    if resultado.returncode != 0:
        raise RuntimeError(resultado.stderr.strip() or "ffmpeg fallo sin mensaje de error")


def _medir_duracion_segundos(path_video: Path) -> float:
    """Mide la duracion REAL del mp4 ya generado, via ffprobe. Nunca se
    asume que coincide con la del audio de origen: se verifica."""
    resultado = subprocess.run(
        [
            "ffprobe", "-v", "error",
            "-show_entries", "format=duration",
            "-of", "csv=p=0",
            str(path_video),
        ],
        capture_output=True,
        text=True,
    )
    if resultado.returncode != 0:
        raise RuntimeError(resultado.stderr.strip() or "ffprobe fallo al medir la duracion")
    return float(resultado.stdout.strip())


def _construir_filtro_movimiento(
    movimiento: str, ancho: int, alto: int, fps: int, duracion: float, zoom_max: float
) -> str:
    """Arma el filtro `zoompan` de FFmpeg para el movimiento pedido.

    Principio general (evita bordes negros/deformacion): la imagen se
    escala hacia arriba (FACTOR_SOBRE_ESCALADO) MANTENIENDO su relacion de
    aspecto, y zoompan recorta una ventana de exactamente `ancho x alto`
    dentro de esa imagen agrandada. Como la ventana de recorte nunca sale
    de los limites de la imagen agrandada (las formulas de x/y estan
    acotadas entre 0 y el margen disponible segun el zoom), no hay forma
    de que aparezcan bordes negros ni se deforme la imagen.

    `d` (duracion del efecto en frames) se calcula a partir de la duracion
    REAL del audio y el fps configurado -- el movimiento dura exactamente
    lo mismo que la escena, ni un frame de mas ni de menos.
    """
    d = max(1, round(fps * duracion))
    ancho_escalado = ancho * FACTOR_SOBRE_ESCALADO
    alto_escalado = alto * FACTOR_SOBRE_ESCALADO

    # Paso de zoom calculado para que el zoom llegue a zoom_max EXACTAMENTE
    # en el ultimo frame del efecto, sin importar cuanto dure la escena --
    # asi todas las escenas tienen la MISMA cantidad de zoom percibido,
    # sean cortas o largas (un paso fijo haria que escenas largas se
    # queden "planas" al final, o que escenas cortas salten demasiado rapido).
    paso_zoom = (zoom_max - 1) / d
    centro_x = "iw/2-(iw/zoom/2)"
    centro_y = "ih/2-(ih/zoom/2)"

    if movimiento == "zoom_in":
        z = f"min(zoom+{paso_zoom:.8f},{zoom_max})"
        x, y = centro_x, centro_y
    elif movimiento == "zoom_out":
        # Arranca en zoom_max (on==1, primer frame del efecto) y baja
        # hasta 1.0 -- si no se fuerza el valor inicial, zoompan empieza
        # siempre en zoom=1 y "zoom_out" se veria igual que no hacer nada.
        z = f"if(eq(on,1),{zoom_max},max(zoom-{paso_zoom:.8f},1.0))"
        x, y = centro_x, centro_y
    elif movimiento == "pan_right":
        z = f"{zoom_max}"
        x = f"(iw-iw/zoom)*(on-1)/{max(d - 1, 1)}"
        y = centro_y
    elif movimiento == "pan_left":
        z = f"{zoom_max}"
        x = f"(iw-iw/zoom)*(1-(on-1)/{max(d - 1, 1)})"
        y = centro_y
    else:
        raise ValueError(f"Movimiento de camara desconocido: '{movimiento}'")

    return (
        f"scale={ancho_escalado}:{alto_escalado},"
        f"zoompan=z='{z}':x='{x}':y='{y}':d={d}:s={ancho}x{alto}:fps={fps}"
    )


def _limpiar_archivos(paths: list[Path]) -> None:
    """Elimina archivos ya escritos ante un fallo, para no dejar un video
    parcial en disco (atomicidad real a nivel de filesystem, no solo de
    objetos en memoria)."""
    for path in paths:
        try:
            if path.exists():
                path.unlink()
        except OSError as exc:
            logger.warning("No se pudo limpiar el archivo %s tras un fallo: %s", path, exc)


def generar_video(
    visual: Visual,
    narracion: Narracion,
    carpeta_imagenes: Path,
    carpeta_audio: Path,
    carpeta_video: Path,
) -> Video:
    """Punto de entrada del agente. Recibe Visual y Narracion ya validados,
    más las rutas donde YA existen las imágenes y los audios de cada
    escena (persistidos previamente por main.py), y la carpeta donde
    escribir los .mp4. Devuelve un Video validado. Lanza
    VideoGeneratorError ante cualquier fallo — nunca deja un resultado
    parcial, ni en disco ni en memoria."""

    imagenes_por_numero = {e.numero: e for e in visual.imagenes_por_escena}
    archivos_creados: list[Path] = []
    escenas_video: list[dict] = []
    config_movimiento = _leer_config_movimiento()

    if config_movimiento["activado"]:
        logger.info(
            "GeneradorVideo: movimiento cinematografico activado (estilo=%s, zoom_max=%s, fps=%s)",
            config_movimiento["estilo"], config_movimiento["zoom_max"], config_movimiento["fps"],
        )

    for escena_audio in narracion.escenas:
        numero = escena_audio.numero
        escena_imagen = imagenes_por_numero.get(numero)

        if escena_imagen is None:
            _limpiar_archivos(archivos_creados)
            raise VideoGeneratorError(
                f"No hay imagen registrada en Visual para la escena "
                f"{numero} del producto '{visual.producto_id}'."
            )

        logger.info("GeneradorVideo: generando video escena %d...", numero)

        path_imagen = carpeta_imagenes / escena_imagen.archivo_imagen
        path_audio = carpeta_audio / escena_audio.archivo_audio
        nombre_video = NOMBRE_ARCHIVO_ESCENA.format(numero)
        path_video = carpeta_video / nombre_video

        try:
            # Fuente de verdad de la duracion: SIEMPRE el audio real, medido
            # aca mismo con ffprobe -- nunca escena_audio.duracion_real_segundos
            # (ese valor lo calculo el Narrador con mutagen, que puede estimar
            # mal la duracion de un mp3 sin header Xing/VBRI confiable).
            duracion_audio_real = _medir_duracion_segundos(path_audio)
        except Exception as exc:
            logger.error("No se pudo medir la duracion del audio de la escena %d: %s", numero, exc)
            _limpiar_archivos(archivos_creados)
            raise VideoGeneratorError(
                f"Fallo al medir la duracion del audio en la escena {numero} "
                f"del producto '{visual.producto_id}': {exc}"
            ) from exc

        # Imagen fija en loop, cortada explicitamente a la duracion REAL del
        # audio (medida arriba, no supuesta). "-shortest" queda como red de
        # seguridad adicional, pero "-t" es quien fija la duracion objetivo
        # de forma explicita y auditable -- ya no dependemos de que
        # "-shortest" adivine bien el corte por si solo.
        if config_movimiento["activado"]:
            movimiento = _elegir_movimiento(numero, config_movimiento["estilo"])
            filtro = _construir_filtro_movimiento(
                movimiento,
                ancho=escena_imagen.ancho,
                alto=escena_imagen.alto,
                fps=config_movimiento["fps"],
                duracion=duracion_audio_real,
                zoom_max=config_movimiento["zoom_max"],
            )
            comando = [
                "ffmpeg", "-y",
                "-loop", "1", "-i", str(path_imagen),
                "-i", str(path_audio),
                "-vf", filtro,
                "-c:v", "libx264",
                "-c:a", "aac", "-b:a", "192k",
                "-pix_fmt", "yuv420p",
                "-t", f"{duracion_audio_real:.3f}",
                "-shortest",
                str(path_video),
            ]
        else:
            movimiento = None
            comando = [
                "ffmpeg", "-y",
                "-loop", "1", "-i", str(path_imagen),
                "-i", str(path_audio),
                "-c:v", "libx264", "-tune", "stillimage",
                "-c:a", "aac", "-b:a", "192k",
                "-pix_fmt", "yuv420p",
                "-t", f"{duracion_audio_real:.3f}",
                "-shortest",
                str(path_video),
            ]

        try:
            _correr_ffmpeg(comando)
            archivos_creados.append(path_video)

            duracion_medida = _medir_duracion_segundos(path_video)
            diferencia = abs(duracion_medida - duracion_audio_real)
            if diferencia > TOLERANCIA_DURACION_SEGUNDOS:
                raise RuntimeError(
                    f"la duracion del video ({duracion_medida}s) no coincide "
                    f"con la duracion REAL del audio de origen medida con "
                    f"ffprobe ({duracion_audio_real}s)"
                )
        except Exception as exc:
            logger.error("Fallo la generacion de la escena %d: %s", numero, exc)
            _limpiar_archivos(archivos_creados)
            raise VideoGeneratorError(
                f"Fallo la generacion de video en la escena {numero} del "
                f"producto '{visual.producto_id}': {exc}"
            ) from exc

        logger.info("GeneradorVideo: escena %d finalizada", numero)
        escenas_video.append(
            {
                "numero": numero,
                "archivo_video": nombre_video,
                "duracion_segundos": duracion_medida,
                "movimiento": movimiento,
            }
        )

    logger.info("GeneradorVideo: concatenando video final...")

    path_lista = carpeta_video / NOMBRE_LISTA_CONCAT
    path_final = carpeta_video / NOMBRE_ARCHIVO_FINAL

    try:
        with open(path_lista, "w", encoding="utf-8") as f:
            for escena in escenas_video:
                ruta_absoluta = (carpeta_video / escena["archivo_video"]).resolve()
                f.write(f"file '{ruta_absoluta}'\n")
        archivos_creados.append(path_lista)

        # Metodo oficial de FFmpeg para concatenar sin recomprimir: concat
        # demuxer + "-c copy" (stream copy, sin re-encodear, sin perder
        # calidad). Funciona porque todas las escenas se generaron arriba
        # con el mismo codec/parametros exactos.
        _correr_ffmpeg([
            "ffmpeg", "-y",
            "-f", "concat", "-safe", "0",
            "-i", str(path_lista),
            "-c", "copy",
            str(path_final),
        ])
        archivos_creados.append(path_final)
    except Exception as exc:
        logger.error("Fallo la concatenacion del video final: %s", exc)
        _limpiar_archivos(archivos_creados)
        raise VideoGeneratorError(
            f"Fallo la concatenacion del video final del producto "
            f"'{visual.producto_id}': {exc}"
        ) from exc
    finally:
        if path_lista.exists():
            path_lista.unlink()

    datos_video = {
        "producto_id": visual.producto_id,
        "videos_por_escena": escenas_video,
        "archivo_video_final": NOMBRE_ARCHIVO_FINAL,
        "duracion_total_segundos": sum(e["duracion_segundos"] for e in escenas_video),
    }

    try:
        video = Video.model_validate(datos_video)
    except ValidationError as exc:
        logger.error("La metadata del video no paso la validacion de Video: %s", exc)
        _limpiar_archivos(archivos_creados)
        raise VideoGeneratorError(
            f"Validacion fallida para producto '{visual.producto_id}':\n{exc}"
        ) from exc

    logger.info("GeneradorVideo: video final generado correctamente")
    return video
