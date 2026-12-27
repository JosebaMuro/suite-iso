#!/usr/bin/env python3
"""Ventana web mínima para las apps web de la suite: WebKitGTK sin pestañas ni barra.

Usa la misma WebKitGTK que ya necesita LangGraph Chat, así que no hace falta otro navegador.

  navegador.py URL [TITULO] [CARPETA_DE_DATOS]

Ctrl+R recarga, Alt+Izquierda vuelve atrás, Ctrl +/-/0 cambia el tamaño, Ctrl+W cierra.
"""
import os
import sys
from pathlib import Path
from urllib.parse import urlsplit

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("WebKit2", "4.1")
from gi.repository import Gdk, GLib, Gtk, WebKit2  # noqa: E402

URL = sys.argv[1]
TITULO = sys.argv[2] if len(sys.argv) > 2 else "Suite"
DATOS = Path(sys.argv[3]) if len(sys.argv) > 3 else Path(GLib.get_user_data_dir()) / "suite-kiosko/web"
LOCAL = {"127.0.0.1", "localhost", "::1", urlsplit(URL).hostname}

GLib.set_prgname("suite-web")
DATOS.mkdir(parents=True, exist_ok=True)
gestor = WebKit2.WebsiteDataManager(base_data_directory=str(DATOS), base_cache_directory=str(DATOS / "cache"))
contexto = WebKit2.WebContext.new_with_website_data_manager(gestor)
# una sola app local: sin caché de páginas anteriores, menos memoria
contexto.set_cache_model(WebKit2.CacheModel.DOCUMENT_VIEWER)

ajustes = WebKit2.Settings()
ajustes.set_enable_webgl(True)
ajustes.set_enable_media_stream(True)
ajustes.set_media_playback_requires_user_gesture(False)
ajustes.set_javascript_can_access_clipboard(True)
ajustes.set_enable_page_cache(False)
if not list(Path("/dev/dri").glob("renderD*")):
    ajustes.set_hardware_acceleration_policy(WebKit2.HardwareAccelerationPolicy.NEVER)

vista = WebKit2.WebView(web_context=contexto, settings=ajustes)
ventana = Gtk.Window(title=TITULO)
ventana.set_default_size(1280, 720)
ventana.add(vista)
ventana.connect("destroy", Gtk.main_quit)


def permiso(_vista, peticion):
    """Micrófono, cámara y portapapeles solo para la app local, no para una web externa."""
    if urlsplit(vista.get_uri() or "").hostname in LOCAL:
        peticion.allow()
    else:
        peticion.deny()
    return True


def nueva_ventana(_vista, accion):
    vista.load_uri(accion.get_request().get_uri())   # un kiosko no tiene pestañas


def descarga(_contexto, d):
    def destino(_d, nombre):
        carpeta = GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_DOWNLOAD) or str(Path.home())
        os.makedirs(carpeta, exist_ok=True)
        nombre = os.path.basename(nombre) or "descarga"
        base, ext = os.path.splitext(nombre)
        ruta, n = Path(carpeta) / nombre, 1
        while ruta.exists():
            ruta, n = Path(carpeta) / f"{base}-{n}{ext}", n + 1
        d.set_destination(ruta.as_uri())
        return True

    def acabada(_d):
        aviso = Gtk.MessageDialog(transient_for=ventana, modal=False, message_type=Gtk.MessageType.INFO,
                                  buttons=Gtk.ButtonsType.CLOSE, text="Descarga guardada")
        aviso.format_secondary_text(GLib.filename_from_uri(d.get_destination())[0])
        aviso.connect("response", lambda w, _r: w.destroy())
        aviso.show()

    d.connect("decide-destination", destino)
    d.connect("finished", acabada)


def tecla(_v, ev):
    ctrl, alt = ev.state & Gdk.ModifierType.CONTROL_MASK, ev.state & Gdk.ModifierType.MOD1_MASK
    n = Gdk.keyval_name(ev.keyval)
    if ctrl and n in ("r", "R") or n == "F5":
        vista.reload()
    elif alt and n == "Left":
        vista.go_back()
    elif ctrl and n in ("plus", "KP_Add", "equal"):
        vista.set_zoom_level(min(3, vista.get_zoom_level() + .1))
    elif ctrl and n in ("minus", "KP_Subtract"):
        vista.set_zoom_level(max(.4, vista.get_zoom_level() - .1))
    elif ctrl and n in ("0", "KP_0"):
        vista.set_zoom_level(1)
    elif ctrl and n in ("w", "W", "q", "Q"):
        ventana.close()
    else:
        return False
    return True


vista.connect("permission-request", permiso)
vista.connect("create", nueva_ventana)
vista.connect("close", lambda _v: ventana.close())
vista.connect("web-process-terminated", lambda _v, _r: vista.reload())
contexto.connect("download-started", descarga)
ventana.connect("key-press-event", tecla)
vista.load_uri(URL)
ventana.show_all()
Gtk.main()
