// Las apps de Flutter para Linux nacen a 1280x720 y, al ponerlas a pantalla completa justo entonces, a veces se
// quedan congeladas en su primera imagen. El kiosko carga esto en ellas (LD_PRELOAD) para que su ventana nazca
// ya con el tamaño de la pantalla, que recibe en SUITE_PANTALLA (ANCHOxALTO), y no haya ningún cambio.
//   cc -shared -fPIC -O2 tamano.c -o suite-kiosko-tamano.so -ldl
#define _GNU_SOURCE
#include <dlfcn.h>
#include <stdio.h>
#include <stdlib.h>

static int ancho, alto, hecho;

__attribute__((constructor)) static void lee(void) {
  const char *t = getenv("SUITE_PANTALLA");
  if (!t || sscanf(t, "%dx%d", &ancho, &alto) != 2) ancho = alto = 0;
  unsetenv("LD_PRELOAD");   // solo para la app, no para los programas que abra
}

void gtk_window_set_default_size(void *ventana, int w, int h) {
  static void (*real)(void *, int, int);
  if (!real) real = (void (*)(void *, int, int))dlsym(RTLD_NEXT, "gtk_window_set_default_size");
  if (!hecho && ancho > 0 && alto > 0) { hecho = 1; w = ancho; h = alto; }   // la primera es la ventana principal
  if (real) real(ventana, w, h);
}
