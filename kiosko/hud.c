// HUD del kiosko: la pantalla que lanza los proyectos. Lo arranca kiosko.py, que le pasa el catálogo
// y el estado por la entrada estándar y recibe por la salida lo que elige el usuario. No usa la
// gráfica ni un navegador (dibuja por software, solo cuando algo cambia) y se cierra al abrir un
// proyecto, para no ocupar nada mientras se usa.
//
//   cc -O2 hud.c -o suite-kiosko-hud $(pkg-config --cflags --libs sdl2 wayland-client) -lm
//
// Entrada, campos separados por tabuladores y «fin» para aplicar:
//   app  ID NOMBRE DESCRIPCION ESTADO RAM_MB PICO_MB MODOS MODO     ESTADO: parada pausa marcha cerrando servidor
//   aj   ID NOMBRE DESCRIPCION VALOR MENOS MAS INTRO      fila de «Personalizar»: su valor y lo que dicen los botones
//   sis  ID NOMBRE CONFIRMAR(0|1)
//   sel ID · msg TEXTO · abriendo NOMBRE · tema CLAVE RRGGBB · letra FACTOR · titulo TEXTO · ver lista|mosaico|sinreloj|sinmedidor
// Salida: foto (guardada en $SUITE_FOTO) · abrir ID MODO · modo ID MODO · cerrar ID · sis ID
//   aj ID -1|1|0 (0: Intro) · atras (Escape en «Personalizar»)
#define _GNU_SOURCE
#include <SDL.h>
#include <SDL_syswm.h>
#include <math.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <sys/mman.h>
#include <unistd.h>
#include <wayland-client.h>
#define STB_TRUETYPE_IMPLEMENTATION
#define STBTT_STATIC
#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Wunused-function"
#include "stb_truetype.h"
#pragma GCC diagnostic pop

#define MAX_APPS 96
#define MAX_SIS 12
typedef struct { char id[48], nombre[80], desc[320], estado[16], modos[16], modo[8]; int ram, pico; char valor[64], bot[3][32]; } App;
typedef struct { char id[32], nombre[48]; int confirmar; } Sis;
typedef struct {
  App apps[MAX_APPS]; int n;
  Sis sis[MAX_SIS]; int ns;
  char sel[48], msg[400], abriendo[80], titulo[48];
  Uint32 fondo, panel, linea, texto, tenue, acento, aviso;
  float letra; int mosaico, sinreloj, sinmedidor;
} Estado;

static Estado E, nuevo;             // E: lo que se ve; nuevo: lo que está llegando
static SDL_mutex *cerrojo;
static Uint32 EV_DATOS;
static SDL_Surface *S;
static float u = 1;                 // unidad: 1 a 1280x720
static int W, H, foco_sis = -1, sel = 0, scroll = 0, confirmando = -1, cols = 1;   // cols: columnas del mosaico (1: lista)

// ---------------------------------------------------------------- pantalla
// SDL2 en Wayland solo da una superficie de ventana a través de OpenGL (decenas de MB de Mesa). Aquí se
// pinta en memoria compartida (wl_shm) y SDL se queda con la ventana y las entradas.
typedef struct { struct wl_buffer *b; SDL_Surface *s; void *m; size_t n; int ocupado; } Lienzo;
static struct { struct wl_display *d; struct wl_surface *s; struct wl_event_queue *q; struct wl_shm *shm; Lienzo l[3], *actual; } P;
static void libre(void *x, struct wl_buffer *b) { (void)b; ((Lienzo *)x)->ocupado = 0; }
static const struct wl_buffer_listener oye_lienzo = {libre};
static void global(void *x, struct wl_registry *r, uint32_t id, const char *i, uint32_t v) {
  (void)x; (void)v; if (!strcmp(i, "wl_shm")) P.shm = wl_registry_bind(r, id, &wl_shm_interface, 1);
}
static void global_fuera(void *x, struct wl_registry *r, uint32_t id) { (void)x; (void)r; (void)id; }
static const struct wl_registry_listener oye_registro = {global, global_fuera};
static void pantalla_inicia(SDL_Window *v) {
  SDL_SysWMinfo i; SDL_VERSION(&i.version);
  if (!SDL_GetWindowWMInfo(v, &i) || i.subsystem != SDL_SYSWM_WAYLAND) return;
  P.d = i.info.wl.display; P.s = i.info.wl.surface; P.q = wl_display_create_queue(P.d);
  struct wl_display *env = wl_proxy_create_wrapper(P.d); wl_proxy_set_queue((struct wl_proxy *)env, P.q);
  struct wl_registry *r = wl_display_get_registry(env); wl_proxy_wrapper_destroy(env);
  wl_registry_add_listener(r, &oye_registro, NULL); wl_display_roundtrip_queue(P.d, P.q);
}
static SDL_Surface *pantalla_toma(SDL_Window *v) {
  if (!P.shm) return SDL_GetWindowSurface(v);
  int w, h; SDL_GetWindowSize(v, &w, &h); wl_display_dispatch_queue_pending(P.d, P.q);
  Lienzo *l = NULL; for (int i = 0; i < 3 && !l; i++) if (!P.l[i].ocupado) l = &P.l[i];
  if (!l) return NULL;                              // el compositor aún los usa: se pinta en la próxima vuelta
  if (!l->s || l->s->w != w || l->s->h != h) {
    if (l->s) { wl_buffer_destroy(l->b); SDL_FreeSurface(l->s); munmap(l->m, l->n); memset(l, 0, sizeof *l); }
    size_t n = (size_t)w * h * 4; int fd = memfd_create("hud", MFD_CLOEXEC);
    if (fd < 0 || ftruncate(fd, n) < 0) { if (fd >= 0) close(fd); return NULL; }
    void *m = mmap(NULL, n, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
    if (m == MAP_FAILED) { close(fd); return NULL; }
    struct wl_shm_pool *p = wl_shm_create_pool(P.shm, fd, n);
    l->b = wl_shm_pool_create_buffer(p, 0, w, h, w * 4, WL_SHM_FORMAT_XRGB8888);
    wl_shm_pool_destroy(p); close(fd); wl_buffer_add_listener(l->b, &oye_lienzo, l);
    l->m = m; l->n = n; l->s = SDL_CreateRGBSurfaceWithFormatFrom(m, w, h, 32, w * 4, SDL_PIXELFORMAT_RGB888);
  }
  P.actual = l; return l->s;
}
static void pantalla_ensena(SDL_Window *v) {
  if (!P.shm) { SDL_UpdateWindowSurface(v); return; }
  P.actual->ocupado = 1; wl_surface_attach(P.s, P.actual->b, 0, 0);
  wl_surface_damage(P.s, 0, 0, W, H); wl_surface_commit(P.s); wl_display_flush(P.d);
}

// ---------------------------------------------------------------- texto
typedef struct { stbtt_fontinfo f; unsigned char *datos; float asc; } Fuente;
static Fuente F[2];                 // 0 normal, 1 seminegra
typedef struct { int fuente, px, cp, w, h, x, y; float av; unsigned char *b; } Glifo;
static Glifo cache[2048];

static int carga_fuente(int i, const char *dir, const char *nombre) {
  char ruta[1024]; snprintf(ruta, sizeof ruta, "%s/%s", dir, nombre);
  size_t n; F[i].datos = SDL_LoadFile(ruta, &n);
  if (!F[i].datos || !stbtt_InitFont(&F[i].f, F[i].datos, 0)) return 0;
  F[i].asc = .85f;                  // línea base que centra las mayúsculas en su caja
  return 1;
}
static int utf8(const char **p) {
  const unsigned char *s = (const unsigned char *)*p; int c = *s++, n = 0;
  if (c >= 0xf0) { c &= 7; n = 3; } else if (c >= 0xe0) { c &= 15; n = 2; } else if (c >= 0xc0) { c &= 31; n = 1; }
  while (n-- && (*s & 0xc0) == 0x80) c = c << 6 | (*s++ & 63);
  *p = (const char *)s; return c;
}
static Glifo *glifo(int fuente, int px, int cp) {
  unsigned h = (cp * 31u + px * 7919u + fuente * 104729u) % 2048;
  Glifo *g = &cache[h];
  if (g->px == px && g->cp == cp && g->fuente == fuente) return g;
  if (g->b) stbtt_FreeBitmap(g->b, NULL);
  float e = stbtt_ScaleForMappingEmToPixels(&F[fuente].f, px); int av, lsb;
  stbtt_GetCodepointHMetrics(&F[fuente].f, cp, &av, &lsb);
  *g = (Glifo){fuente, px, cp, 0, 0, 0, 0, av * e, NULL};
  g->b = stbtt_GetCodepointBitmap(&F[fuente].f, e, e, cp, &g->w, &g->h, &g->x, &g->y);
  return g;
}
static int px(float t) { return (int)(t * u * E.letra + .5f); }
static int ancho(int fuente, float t, const char *s) {
  float x = 0; while (*s) x += glifo(fuente, px(t), utf8(&s))->av;
  return (int)ceilf(x);
}
static void punto(int x, int y, Uint32 c, int a) {
  if (x < 0 || y < 0 || x >= W || y >= H || a <= 0) return;
  Uint32 *p = (Uint32 *)((Uint8 *)S->pixels + y * S->pitch) + x, d = *p; int b = 255 - a;
  *p = (((c >> 16 & 255) * a + (d >> 16 & 255) * b) / 255) << 16 | (((c >> 8 & 255) * a + (d >> 8 & 255) * b) / 255) << 8 |
       ((c & 255) * a + (d & 255) * b) / 255;
}
// Escribe s con la parte alta de la línea en y; si no cabe en maxw, corta con puntos suspensivos
static int escribe(int fuente, float t, int x, int y, Uint32 c, const char *s, int maxw) {
  int p = px(t), base = y + (int)(F[fuente].asc * p + .5f), corta = maxw > 0 && ancho(fuente, t, s) > maxw;
  float puntos = corta ? glifo(fuente, p, 0x2026)->av : 0, fx = x;
  while (*s) {
    int cp = utf8(&s); Glifo *g = glifo(fuente, p, cp);
    if (corta && fx + g->av + puntos > x + maxw) { g = glifo(fuente, p, 0x2026); s = ""; }
    int gx = (int)(fx + .5f) + g->x, gy = base + g->y;
    for (int j = 0; j < g->h; j++) for (int i = 0; i < g->w; i++) if (g->b[j * g->w + i]) punto(gx + i, gy + j, c, g->b[j * g->w + i]);
    fx += g->av;
  }
  return (int)(fx - x + .5f);
}
// Párrafo con salto de línea por palabras; devuelve la altura usada
static int parrafo(int fuente, float t, int x, int y, int maxw, int lineas, Uint32 c, const char *s) {
  int alto = px(t * 1.35f), y0 = y;
  while (*s && lineas-- > 0) {
    char l[400]; int n = 0, corte = 0;
    for (const char *p = s; *p && n < 390;) {
      const char *q = p; utf8(&q);
      memcpy(l + n, p, q - p); n += q - p; l[n] = 0;
      if (ancho(fuente, t, l) > maxw && lineas > 0) break;
      if (*q == ' ' || !*q) corte = n;
      p = q;
    }
    if (!corte) corte = n;
    l[corte] = 0; escribe(fuente, t, x, y, c, l, maxw);
    s += corte; while (*s == ' ') s++;
    y += alto;
  }
  return y - y0;
}
static void caja(int x, int y, int w, int h, Uint32 c) { SDL_Rect r = {x, y, w, h}; SDL_FillRect(S, &r, c); }
static int lin(void) { int l = (int)(u + .5f); return l < 1 ? 1 : l; }
static void marco(int x, int y, int w, int h, Uint32 c) {
  int l = lin(); caja(x, y, w, l, c); caja(x, y + h - l, w, l, c); caja(x, y, l, h, c); caja(x + w - l, y, l, h, c);
}

// ---------------------------------------------------------------- estado del equipo
static float cpu[60]; static int cpu_n;
static long ram_total, ram_libre; static int temp = -1, bateria = -1, cargando; static long vram_u = -1, vram_t;
static long lee(const char *r) { FILE *f = fopen(r, "r"); long v = -1; if (f) { if (fscanf(f, "%ld", &v) != 1) v = -1; fclose(f); } return v; }
static void mide(void) {
  static unsigned long long a_t, a_i; unsigned long long v[8] = {0}, t = 0; char l[256], r[300];
  FILE *f = fopen("/proc/stat", "r");
  if (f) {
    if (fscanf(f, "cpu %llu %llu %llu %llu %llu %llu %llu %llu", v, v+1, v+2, v+3, v+4, v+5, v+6, v+7) == 8) {
      for (int i = 0; i < 8; i++) t += v[i];
      unsigned long long i = v[3] + v[4];
      if (a_t && t > a_t) { memmove(cpu, cpu + 1, sizeof cpu - sizeof *cpu); cpu[59] = 1 - (float)(i - a_i) / (t - a_t); if (cpu_n < 60) cpu_n++; }
      a_t = t; a_i = i;
    }
    fclose(f);
  }
  if ((f = fopen("/proc/meminfo", "r"))) {
    while (fgets(l, sizeof l, f)) { sscanf(l, "MemTotal: %ld", &ram_total); sscanf(l, "MemAvailable: %ld", &ram_libre); }
    fclose(f);
  }
  static int vez; if (vez++ % 5) return;   // lo que cambia despacio, cada 5 s
  temp = -1; vram_u = -1; bateria = -1;
  for (int i = 0; i < 12; i++) {
    snprintf(r, sizeof r, "/sys/class/hwmon/hwmon%d/name", i);
    if (!(f = fopen(r, "r"))) continue;
    if (fscanf(f, "%200s", l) == 1 && (!strcmp(l, "k10temp") || !strcmp(l, "coretemp") || !strcmp(l, "zenpower"))) {
      snprintf(r, sizeof r, "/sys/class/hwmon/hwmon%d/temp1_input", i); long m = lee(r); if (m > 0) temp = m / 1000;
    }
    fclose(f);
  }
  for (int i = 0; i < 4 && vram_u < 0; i++) {
    snprintf(r, sizeof r, "/sys/class/drm/card%d/device/mem_info_vram_used", i); vram_u = lee(r);
    snprintf(r, sizeof r, "/sys/class/drm/card%d/device/mem_info_vram_total", i); vram_t = lee(r);
  }
  for (int i = 0; i < 3 && bateria < 0; i++) {
    snprintf(r, sizeof r, "/sys/class/power_supply/BAT%d/capacity", i); bateria = lee(r);
    snprintf(r, sizeof r, "/sys/class/power_supply/BAT%d/status", i);
    if ((f = fopen(r, "r"))) { cargando = fscanf(f, "%200s", l) == 1 && !strcmp(l, "Charging"); fclose(f); }
  }
}

// ---------------------------------------------------------------- datos de kiosko.py
static void copia(char *d, size_t n, const char *s) { snprintf(d, n, "%s", s ? s : ""); }
static void por_defecto(Estado *e) {
  memset(e, 0, sizeof *e); e->letra = 1; copia(e->titulo, sizeof e->titulo, "Suite");
  e->fondo = 0x0e121b; e->panel = 0x161c29; e->linea = 0x2b364b; e->texto = 0xe7ebf3; e->tenue = 0x97a3b9; e->acento = 0xe8a33d; e->aviso = 0xf07f6c;
}
static void linea(char *l) {
  char *c[10] = {0}; int n = 0;
  l[strcspn(l, "\n")] = 0;
  for (char *p = l; p && n < 10;) { c[n++] = p; p = strchr(p, '\t'); if (p) *p++ = 0; }
  #define C(i) (n > (i) ? c[i] : "")
  if (!strcmp(c[0], "app") && nuevo.n < MAX_APPS) {
    App *a = &nuevo.apps[nuevo.n++];
    copia(a->id, sizeof a->id, C(1)); copia(a->nombre, sizeof a->nombre, C(2)); copia(a->desc, sizeof a->desc, C(3));
    copia(a->estado, sizeof a->estado, C(4)); a->ram = atoi(C(5)); a->pico = atoi(C(6));
    copia(a->modos, sizeof a->modos, C(7)); copia(a->modo, sizeof a->modo, C(8));
  } else if (!strcmp(c[0], "aj") && nuevo.n < MAX_APPS) {
    App *a = &nuevo.apps[nuevo.n++];
    copia(a->id, sizeof a->id, C(1)); copia(a->nombre, sizeof a->nombre, C(2)); copia(a->desc, sizeof a->desc, C(3));
    copia(a->valor, sizeof a->valor, C(4)); for (int i = 0; i < 3; i++) copia(a->bot[i], sizeof a->bot[i], C(5 + i));
    copia(a->estado, sizeof a->estado, "parada"); copia(a->modos, sizeof a->modos, "aj");
  } else if (!strcmp(c[0], "sis") && nuevo.ns < MAX_SIS) {
    Sis *s = &nuevo.sis[nuevo.ns++]; copia(s->id, sizeof s->id, C(1)); copia(s->nombre, sizeof s->nombre, C(2)); s->confirmar = atoi(C(3));
  } else if (!strcmp(c[0], "sel")) copia(nuevo.sel, sizeof nuevo.sel, C(1));
  else if (!strcmp(c[0], "msg")) copia(nuevo.msg, sizeof nuevo.msg, C(1));
  else if (!strcmp(c[0], "abriendo")) copia(nuevo.abriendo, sizeof nuevo.abriendo, C(1));
  else if (!strcmp(c[0], "titulo")) copia(nuevo.titulo, sizeof nuevo.titulo, C(1));
  else if (!strcmp(c[0], "ver")) {
    if (!strcmp(C(1), "mosaico")) nuevo.mosaico = 1; else if (!strcmp(C(1), "sinreloj")) nuevo.sinreloj = 1;
    else if (!strcmp(C(1), "sinmedidor")) nuevo.sinmedidor = 1;
  } else if (!strcmp(c[0], "letra")) { float f = atof(C(1)); nuevo.letra = f < .7f ? .7f : f > 2 ? 2 : f; }
  else if (!strcmp(c[0], "tema")) {
    Uint32 v = strtoul(C(2), NULL, 16); const char *k = C(1);
    if (!strcmp(k, "fondo")) nuevo.fondo = v; else if (!strcmp(k, "panel")) nuevo.panel = v; else if (!strcmp(k, "linea")) nuevo.linea = v;
    else if (!strcmp(k, "texto")) nuevo.texto = v; else if (!strcmp(k, "tenue")) nuevo.tenue = v; else if (!strcmp(k, "acento")) nuevo.acento = v;
    else if (!strcmp(k, "aviso")) nuevo.aviso = v;
  } else if (!strcmp(c[0], "fin")) {
    SDL_LockMutex(cerrojo);
    char antes[48] = ""; if (E.n && sel < E.n) copia(antes, sizeof antes, E.apps[sel].id);
    int ajustes = E.n && !strcmp(E.apps[0].modos, "aj");
    E = nuevo; por_defecto(&nuevo);
    if (ajustes != (E.n && !strcmp(E.apps[0].modos, "aj"))) foco_sis = confirmando = -1, scroll = 0;   // entra o sale de «Personalizar»
    const char *busca = E.sel[0] ? E.sel : antes;
    int s = 0; for (int i = 0; i < E.n; i++) if (!strcmp(E.apps[i].id, busca)) s = i;
    sel = s; if (foco_sis >= E.ns) foco_sis = -1;
    SDL_UnlockMutex(cerrojo);
    SDL_Event ev = {.type = EV_DATOS}; SDL_PushEvent(&ev);
  }
}
static int lector(void *x) {
  (void)x; char l[2048];
  while (fgets(l, sizeof l, stdin)) linea(l);
  SDL_Event ev = {.type = SDL_QUIT}; SDL_PushEvent(&ev);   // kiosko.py ha cerrado la tubería
  return 0;
}
static void manda(const char *f, ...) { va_list a; va_start(a, f); vprintf(f, a); va_end(a); putchar('\n'); fflush(stdout); }

// ---------------------------------------------------------------- acciones
enum { Z_APP = 1, Z_SIS, Z_ABRIR, Z_MODO, Z_CERRAR, Z_MENOS, Z_MAS };
typedef struct { SDL_Rect r; int tipo, i; } Zona;
static Zona Z[MAX_APPS + MAX_SIS + 4]; static int nz;
static void zona(int x, int y, int w, int h, int tipo, int i) { if (nz < (int)SDL_arraysize(Z)) Z[nz++] = (Zona){{x, y, w, h}, tipo, i}; }

static int abierta(App *a) { return !strcmp(a->estado, "pausa") || !strcmp(a->estado, "marcha") || !strcmp(a->estado, "cerrando"); }
static int es_ajuste(void) { return sel < E.n && !strcmp(E.apps[sel].modos, "aj"); }
static void ajusta(int d) { if (es_ajuste() && (!d ? E.apps[sel].bot[2][0] : E.apps[sel].bot[0][0])) manda("aj\t%s\t%d", E.apps[sel].id, d); }
static void abre(void) {
  if (E.abriendo[0]) return;
  if (foco_sis >= 0) {
    Sis *s = &E.sis[foco_sis];
    if (s->confirmar && confirmando != foco_sis) { confirmando = foco_sis; return; }
    confirmando = -1; manda("sis\t%s", s->id); return;
  }
  if (es_ajuste()) { ajusta(E.apps[sel].bot[2][0] ? 0 : 1); return; }
  if (sel < E.n) manda("abrir\t%s\t%s", E.apps[sel].id, E.apps[sel].modo);
}
static void cambia_modo(void) {
  if (foco_sis >= 0 || sel >= E.n || E.abriendo[0]) return;
  App *a = &E.apps[sel]; if (!strstr(a->modos, "gui") || !strstr(a->modos, "tui") || abierta(a)) return;
  copia(a->modo, sizeof a->modo, strcmp(a->modo, "tui") ? "tui" : "gui"); manda("modo\t%s\t%s", a->id, a->modo);
}
static void cierra(void) { if (foco_sis < 0 && sel < E.n && !E.abriendo[0] && strcmp(E.apps[sel].estado, "parada")) manda("cerrar\t%s", E.apps[sel].id); }
static void mueve(int dx, int dy) {
  confirmando = -1;
  if (foco_sis >= 0) {
    if (dx) foco_sis = (foco_sis + dx + E.ns) % E.ns;
    if (dy < 0 && E.n) foco_sis = -1;
    if (dy > 0 && E.n) { foco_sis = -1; sel = 0; }
    return;
  }
  if (es_ajuste() && dx) { ajusta(dx); return; }
  if (cols > 1) {                    // mosaico: las cuatro flechas eligen y el modo se cambia con Tab
    int s = sel + dx + dy * cols;
    if (dy > 0 && s >= E.n && sel / cols < (E.n - 1) / cols) s = E.n - 1;
    if (s >= 0 && s < E.n) sel = s; else if (dy && E.ns) foco_sis = 0;
    return;
  }
  if (dx) { cambia_modo(); return; }
  if (dy > 0) { if (sel < E.n - 1) sel++; else if (E.ns) foco_sis = 0; }
  if (dy < 0) { if (sel > 0) sel--; else if (E.ns) foco_sis = 0; }
}
static void toca(int x, int y, int tactil) {
  for (int k = 0; k < nz; k++) {
    SDL_Point p = {x, y}; if (!SDL_PointInRect(&p, &Z[k].r)) continue;
    int i = Z[k].i;
    switch (Z[k].tipo) {
      case Z_APP: { int ya = foco_sis < 0 && sel == i; foco_sis = -1; sel = i; confirmando = -1; if ((ya || !tactil) && !es_ajuste()) abre(); break; }
      case Z_SIS: if (foco_sis != i) confirmando = -1; foco_sis = i; abre(); break;
      case Z_ABRIR: abre(); break;
      case Z_MODO: cambia_modo(); break;
      case Z_CERRAR: cierra(); break;
      case Z_MENOS: ajusta(-1); break;
      case Z_MAS: ajusta(1); break;
    }
    return;
  }
}

// ---------------------------------------------------------------- dibujo
static void mb(char *b, size_t n, long m) { if (m >= 1000) snprintf(b, n, "%.1f GB", m / 1024.f); else snprintf(b, n, "%ld MB", m); for (char *p = b; *p; p++) if (*p == '.') *p = ','; }
static int boton(int x, int y, int h, const char *t, int fuerte, int tipo) {
  int w = ancho(1, 19, t) + px(36);
  if (fuerte) caja(x, y, w, h, E.acento); else marco(x, y, w, h, E.tenue);
  escribe(1, 19, x + px(18), y + (h - px(19)) / 2, fuerte ? E.fondo : E.texto, t, 0);
  zona(x, y, w, h, tipo, 0);
  return w;
}
static void detalle(int x, int y, int w, int h) {
  if (sel >= E.n) return;
  App *a = &E.apps[sel]; char b[64], t[200]; int y0 = y, dos = strstr(a->modos, "gui") && strstr(a->modos, "tui");
  int estrecho = h < px(230), alto_b = px(48);
  y += escribe(1, estrecho ? 32 : 46, x, y, E.texto, a->nombre, w) ? px(estrecho ? 38 : 58) : 0;
  y += parrafo(0, 21, x, y, w < px(560) ? w : px(560), estrecho ? 2 : 4, E.tenue, a->desc) + px(10);
  if (es_ajuste()) {
    escribe(1, 30, x, y, E.acento, a->valor, w);
    int by = y0 + h - alto_b - (estrecho ? 0 : px(40)), bx = x;
    if (a->bot[0][0]) { bx += boton(bx, by, alto_b, a->bot[0], 0, Z_MENOS) + px(12); bx += boton(bx, by, alto_b, a->bot[1], !a->bot[2][0], Z_MAS) + px(12); }
    if (a->bot[2][0]) boton(bx, by, alto_b, a->bot[2], foco_sis < 0, Z_ABRIR);
    if (!estrecho) escribe(0, 17, x, y0 + h - px(22), E.tenue, a->bot[0][0] ? "Izquierda y derecha: cambiar    Escape: terminar" : "Intro: hacerlo    Escape: terminar", w);
    return;
  }
  t[0] = 0;
  if (!strcmp(a->estado, "pausa")) { mb(b, sizeof b, a->ram); snprintf(t, sizeof t, "En pausa, ocupa %s y nada de CPU", b); }
  else if (!strcmp(a->estado, "marcha")) { mb(b, sizeof b, a->ram); snprintf(t, sizeof t, "Abierta de fondo, ocupa %s", b); }
  else if (!strcmp(a->estado, "cerrando")) snprintf(t, sizeof t, "Cerrándose…");
  else if (!strcmp(a->estado, "servidor")) snprintf(t, sizeof t, "Su servidor ya está en marcha");
  else if (a->pico) { mb(b, sizeof b, a->pico); snprintf(t, sizeof t, "La última vez usó %s", b); }
  if (t[0]) escribe(0, 21, x, y, E.texto, t, w);
  int by = y0 + h - alto_b, bx = x;
  if (!estrecho) {
    by -= px(40);
    escribe(0, 17, x, y0 + h - px(22), E.tenue, abierta(a) ? "Intro: volver    Supr: cerrar    Super+Esc: traer el HUD desde un proyecto"
            : dos ? "Intro: abrir    Tab: gráfico o texto    Super+Esc: traer el HUD desde un proyecto" : "Intro: abrir    Super+Esc: traer el HUD desde un proyecto", w);
  }
  bx += boton(bx, by, alto_b, abierta(a) ? "Volver" : "Abrir", foco_sis < 0, Z_ABRIR) + px(12);
  if (dos && !abierta(a)) bx += boton(bx, by, alto_b, strcmp(a->modo, "tui") ? "Modo gráfico" : "Modo texto", 0, Z_MODO) + px(12);
  if (strcmp(a->estado, "parada")) boton(bx, by, alto_b, strcmp(a->estado, "servidor") ? "Cerrar" : "Parar servidor", 0, Z_CERRAR);
}
static void memoria(int x, int y, int w) {  // regla de RAM: lo usado, lo que ocupa lo abierto y lo que pedirá lo elegido
  char a[32], b[32], t[128]; long total = ram_total / 1024, libre = ram_libre / 1024, apps = 0;
  if (total <= 0) return;
  for (int i = 0; i < E.n; i++) if (abierta(&E.apps[i])) apps += E.apps[i].ram;
  if (apps > total - libre) apps = total - libre;
  #define AX(m) ((int)((double)(m) / total * w))
  int h = px(14), ty = y + px(28), base = AX(total - libre - apps), ab = AX(apps);
  caja(x, ty, w, h, E.panel); caja(x, ty, base, h, E.tenue); caja(x + base, ty, ab, h, E.acento);
  App *s = foco_sis < 0 && sel < E.n ? &E.apps[sel] : NULL;
  if (s && !abierta(s) && s->pico) {
    int ini = x + base + ab, p = AX(s->pico), falta = ini + p > x + w;
    if (falta) p = x + w - ini;
    for (int i = ini; i < ini + p; i++) for (int j = 0; j < h; j++) if ((i + j) / lin() % 6 < 2) punto(i, ty + j, falta ? E.aviso : E.acento, 255);
  }
  double paso = total > 100000 ? 16384 : total > 40000 ? 8192 : total > 20000 ? 4096 : total > 9000 ? 2048 : 1024;
  for (double m = paso; m < total; m += paso) caja(x + AX(m), ty + h, lin(), px(5), E.linea);
  mb(a, sizeof a, libre); mb(b, sizeof b, total); snprintf(t, sizeof t, "%s libres de %s", a, b);
  escribe(1, 19, x, y, E.texto, t, 0);
  char d[160] = ""; int n = 0;
  if (cpu_n) n += snprintf(d + n, sizeof d - n, "CPU %d %%", (int)(cpu[59] * 100 + .5f));
  if (temp >= 0) n += snprintf(d + n, sizeof d - n, "   %d °C", temp);
  if (vram_u >= 0 && vram_t > 0) { mb(a, sizeof a, vram_u >> 20); mb(b, sizeof b, vram_t >> 20); n += snprintf(d + n, sizeof d - n, "   VRAM %s de %s", a, b); }
  if (bateria >= 0) snprintf(d + n, sizeof d - n, "   Batería %d %%%s", bateria, cargando ? ", cargando" : "");
  int dw = ancho(0, 19, d), gw = px(90);
  escribe(0, 19, x + w - dw, y, E.tenue, d, 0);
  if (w > px(700)) for (int i = 60 - cpu_n; i < 60; i++) {      // último minuto de CPU
    int gh = (int)(cpu[i] * px(18)) + lin(), bw = gw / 60 < 1 ? 1 : gw / 60;
    caja(x + w - dw - gw - px(14) + i * gw / 60, y + px(20) - gh, bw, gh, E.linea);
  }
}
static int foto_hecha;                 // la pantalla «Abriendo…» se guarda una vez: queda de fondo al cerrarse el HUD
static int pinta(SDL_Window *v) {
  S = pantalla_toma(v); if (!S) return 0;
  W = S->w; H = S->h; int vertical = H > W;
  u = vertical ? fminf(W / 720.f, H / 1100.f) : fminf(W / 1280.f, H / 720.f); if (u < .6f) u = .6f;
  nz = 0; SDL_FillRect(S, NULL, E.fondo);
  int m = px(40), y = px(28); char t[128]; time_t ahora = time(NULL); struct tm *tm = localtime(&ahora);
  escribe(1, 24, m, y, E.acento, E.titulo, 0);
  strftime(t, sizeof t, "%H:%M", tm); if (!E.sinreloj) escribe(1, 24, W - m - ancho(1, 24, t), y, E.texto, t, 0);

  if (E.abriendo[0]) {
    snprintf(t, sizeof t, "Abriendo %s…", E.abriendo);
    escribe(1, 46, m, H / 2 - px(60), E.texto, t, W - 2 * m);
    parrafo(0, 21, m, H / 2 + px(4), W - 2 * m, 3, E.tenue, "Para volver aquí después: Super+Escape, o el botón central del mando.");
    if (!E.sinmedidor) memoria(m, H - px(76), W - 2 * m);
    pantalla_ensena(v);
    if (!foto_hecha && getenv("SUITE_FOTO")) { foto_hecha = 1; SDL_SaveBMP(S, getenv("SUITE_FOTO")); manda("foto"); }
    return 1;
  }
  foto_hecha = 0;
  // pie: memoria y acciones del sistema
  int y_mem = H - (E.sinmedidor ? 0 : px(76)), y_sis = y_mem - px(62), x = m;
  if (!E.sinmedidor) memoria(m, y_mem, W - 2 * m);
  int total = 0; for (int i = 0; i < E.ns; i++) total += ancho(0, 20, E.sis[i].nombre) + px(28);
  float ts = total > W - 2 * m + px(28) ? 20.f * (W - 2 * m) / total : 20;
  for (int i = 0; i < E.ns; i++) {
    int f = foco_sis == i, c = confirmando == i; const char *n = c ? "Pulsa otra vez" : E.sis[i].nombre;
    int w = ancho(f, ts, n) + px(28);
    if (f) caja(x - px(14), y_sis, w, px(40), c ? E.aviso : E.acento);
    escribe(f, ts, x, y_sis + (px(40) - px(ts)) / 2, f ? E.fondo : E.tenue, n, 0);
    zona(x - px(14), y_sis, w, px(40), Z_SIS, i); x += w;
  }
  if (E.msg[0]) { int h = px(22 * 1.35f * 2); y_sis -= h; parrafo(0, 20, m, y_sis - px(4), W - 2 * m, 2, E.aviso, E.msg); }
  // lista de proyectos y ficha del elegido
  int ly = px(84), fin = y_sis - px(14), fila = px(48), lw = vertical ? W - 2 * m : (int)(W * .40f), dh = px(270);
  int lh = (vertical ? fin - dh - px(20) : fin) - ly;
  if (!E.n) { parrafo(0, 24, m, ly, W - 2 * m, 4, E.texto, "No hay ningún proyecto instalado. Añade una ficha en /etc/suite/kiosko.d y aparecerá aquí."); }
  cols = 1;
  if (E.mosaico && E.n && !es_ajuste()) {
    int hueco = px(12), ancho_t = W - 2 * m, dh2 = vertical ? dh : px(185), alto = fin - dh2 - px(20) - ly;
    cols = ancho_t / px(270); if (cols < 2) cols = 2; if (cols > 6) cols = 6;
    int filas = (E.n + cols - 1) / cols, tw = (ancho_t - hueco * (cols - 1)) / cols, th = alto / SDL_max(1, SDL_min(filas, alto / px(74))) - hueco;
    if (th > px(130)) th = px(130);
    if (th < px(40)) th = px(40);
    int ven = SDL_max(1, (alto + hueco) / (th + hueco)), fs = sel / cols;
    if (fs < scroll) scroll = fs;
    if (fs >= scroll + ven) scroll = fs - ven + 1;
    if (scroll > filas - ven) scroll = SDL_max(0, filas - ven);
    for (int i = scroll * cols; i < E.n && i < (scroll + ven) * cols; i++) {
      App *a = &E.apps[i]; int f = i == sel, ab = abierta(a), tx = m + i % cols * (tw + hueco), ty = ly + (i / cols - scroll) * (th + hueco);
      caja(tx, ty, tw, th, E.panel);
      if (f) { Uint32 c = foco_sis < 0 ? E.acento : E.tenue; for (int k = 0; k < 3; k++) marco(tx + k * lin(), ty + k * lin(), tw - 2 * k * lin(), th - 2 * k * lin(), c); }
      escribe(f, 25, tx + px(16), ty + (th - px(ab ? 47 : 25)) / 2, f ? E.texto : E.tenue, a->nombre, tw - px(32));
      if (ab) escribe(0, 17, tx + px(16), ty + (th - px(47)) / 2 + px(29), E.acento, !strcmp(a->estado, "pausa") ? "en pausa" : !strcmp(a->estado, "marcha") ? "de fondo" : "cerrando", 0);
      zona(tx, ty, tw, th, Z_APP, i);
    }
    if (filas > ven) {
      int bx = W - m + px(8), t_h = ven * (th + hueco) - hueco, bh = t_h * ven / filas; caja(bx, ly, px(3), t_h, E.panel);
      caja(bx, ly + (t_h - bh) * scroll / (filas - ven), px(3), bh, E.tenue);
    }
    detalle(m, fin - dh2, W - 2 * m, dh2);
    pantalla_ensena(v); return 1;
  }
  int caben = lh / fila; if (caben < 1) caben = 1;
  if (sel < scroll) scroll = sel;
  if (sel >= scroll + caben) scroll = sel - caben + 1;
  if (scroll > E.n - caben) scroll = E.n > caben ? E.n - caben : 0;
  for (int i = scroll; i < E.n && i < scroll + caben; i++) {
    App *a = &E.apps[i]; int fy = ly + (i - scroll) * fila, f = i == sel;
    if (f) { caja(m - px(14), fy, lw, fila, E.panel); caja(m - px(14), fy, px(4), fila, foco_sis < 0 ? E.acento : E.tenue); }
    int mw = 0;
    if (a->valor[0]) { mw = SDL_min(ancho(0, 18, a->valor), lw / 2) + px(16); escribe(0, 18, m - px(14) + lw - mw, fy + (fila - px(18)) / 2, E.acento, a->valor, lw / 2); }
    if (abierta(a)) {
      const char *e = !strcmp(a->estado, "pausa") ? "en pausa" : !strcmp(a->estado, "marcha") ? "de fondo" : "cerrando"; mw = ancho(0, 18, e) + px(16);
      escribe(0, 18, m - px(14) + lw - mw, fy + (fila - px(18)) / 2, E.acento, e, 0);
    }
    escribe(f, 29, m + px(8), fy + (fila - px(29)) / 2, f ? E.texto : E.tenue, a->nombre, lw - mw - px(40));
    zona(m - px(14), fy, lw, fila, Z_APP, i);
  }
  if (E.n > caben) {
    int bx = m - px(14) + lw + px(6), bh = lh * caben / E.n; caja(bx, ly, px(3), lh, E.panel);
    caja(bx, ly + (lh - bh) * scroll / (E.n - caben), px(3), bh, E.tenue);
  }
  if (vertical) detalle(m, fin - dh, W - 2 * m, dh);
  else { int dx = m + lw + px(50); detalle(dx, ly + px(4), W - dx - m, SDL_min(fin - ly - px(4), px(400))); }
  pantalla_ensena(v); return 1;
}

int main(int argc, char **argv) {
  const char *fuentes = argc > 1 ? argv[1] : "/opt/suite/kiosko/fuentes";
  por_defecto(&E); por_defecto(&nuevo);
  if (!carga_fuente(0, fuentes, "SairaSemiCondensed-400.ttf") || !carga_fuente(1, fuentes, "SairaSemiCondensed-600.ttf")) {
    fprintf(stderr, "hud: no encuentro la tipografía en %s\n", fuentes); return 1;
  }
  setenv("SDL_VIDEO_WAYLAND_WMCLASS", "suite-hud", 1); setenv("SDL_VIDEO_X11_WMCLASS", "suite-hud", 1);
  SDL_SetHint(SDL_HINT_TOUCH_MOUSE_EVENTS, "0");
  if (SDL_Init(SDL_INIT_VIDEO) < 0) { fprintf(stderr, "hud: %s\n", SDL_GetError()); return 1; }
  if (SDL_InitSubSystem(SDL_INIT_GAMECONTROLLER) < 0) fprintf(stderr, "hud: sin mando: %s\n", SDL_GetError());
  SDL_Window *v = SDL_CreateWindow("Suite", SDL_WINDOWPOS_UNDEFINED, SDL_WINDOWPOS_UNDEFINED, 1280, 720, SDL_WINDOW_RESIZABLE | SDL_WINDOW_BORDERLESS);
  if (!v) { fprintf(stderr, "hud: %s\n", SDL_GetError()); return 1; }
  pantalla_inicia(v);
  cerrojo = SDL_CreateMutex(); EV_DATOS = SDL_RegisterEvents(1);
  SDL_DetachThread(SDL_CreateThread(lector, "lector", NULL));
  mide(); Uint32 t_mide = SDL_GetTicks(), t_eje = 0;
  for (int sigue = 1, sucio = 1; sigue;) {
    if (sucio) { SDL_LockMutex(cerrojo); sucio = !pinta(v); SDL_UnlockMutex(cerrojo); }
    SDL_Event e; Uint32 pasa = SDL_GetTicks() - t_mide;
    int hay = SDL_WaitEventTimeout(&e, sucio ? 15 : pasa >= 1000 ? 1 : 1000 - pasa);
    if (SDL_GetTicks() - t_mide >= 1000) { mide(); t_mide = SDL_GetTicks(); sucio = 1; }
    for (; hay; hay = SDL_PollEvent(&e)) {
      SDL_LockMutex(cerrojo);
      if (e.type == SDL_QUIT) sigue = 0;
      else if (e.type == EV_DATOS || e.type == SDL_WINDOWEVENT) sucio = 1;
      else if (e.type == SDL_KEYDOWN) {
        sucio = 1;
        switch (e.key.keysym.sym) {
          case SDLK_UP: mueve(0, -1); break; case SDLK_DOWN: mueve(0, 1); break;
          case SDLK_LEFT: mueve(-1, 0); break; case SDLK_RIGHT: mueve(1, 0); break;
          case SDLK_TAB: case SDLK_t: cambia_modo(); break;
          case SDLK_RETURN: case SDLK_KP_ENTER: case SDLK_SPACE: if (!e.key.repeat) abre(); break;
          case SDLK_DELETE: case SDLK_x: if (!e.key.repeat) cierra(); break;
          case SDLK_ESCAPE: if (es_ajuste()) manda("atras"); confirmando = -1; foco_sis = -1; break;
          case SDLK_HOME: foco_sis = -1; sel = 0; break;
          case SDLK_END: foco_sis = -1; sel = E.n ? E.n - 1 : 0; break;
        }
      } else if (e.type == SDL_CONTROLLERDEVICEADDED) SDL_GameControllerOpen(e.cdevice.which);
      else if (e.type == SDL_CONTROLLERBUTTONDOWN) {
        sucio = 1;
        switch (e.cbutton.button) {
          case SDL_CONTROLLER_BUTTON_DPAD_UP: mueve(0, -1); break; case SDL_CONTROLLER_BUTTON_DPAD_DOWN: mueve(0, 1); break;
          case SDL_CONTROLLER_BUTTON_DPAD_LEFT: mueve(-1, 0); break; case SDL_CONTROLLER_BUTTON_DPAD_RIGHT: mueve(1, 0); break;
          case SDL_CONTROLLER_BUTTON_A: abre(); break; case SDL_CONTROLLER_BUTTON_Y: cambia_modo(); break;
          case SDL_CONTROLLER_BUTTON_X: cierra(); break; case SDL_CONTROLLER_BUTTON_B: if (es_ajuste()) manda("atras"); confirmando = -1; foco_sis = -1; break;
        }
      } else if (e.type == SDL_CONTROLLERAXISMOTION && e.caxis.axis < 2) {
        static int fuera[2]; int a = e.caxis.axis, d = e.caxis.value > 18000 ? 1 : e.caxis.value < -18000 ? -1 : 0;
        if (!d) { if (abs(e.caxis.value) < 9000) fuera[a] = 0; }
        else if (fuera[a] != d && SDL_GetTicks() - t_eje > 120) { fuera[a] = d; t_eje = SDL_GetTicks(); mueve(a ? 0 : d, a ? d : 0); sucio = 1; }
      } else if (e.type == SDL_MOUSEBUTTONDOWN && e.button.button == SDL_BUTTON_LEFT && e.button.which != SDL_TOUCH_MOUSEID) { toca(e.button.x, e.button.y, 0); sucio = 1; }
      else if (e.type == SDL_MOUSEWHEEL && e.wheel.y) { mueve(0, e.wheel.y > 0 ? -1 : 1); sucio = 1; }
      else if (e.type == SDL_FINGERDOWN) { toca((int)(e.tfinger.x * W), (int)(e.tfinger.y * H), 1); sucio = 1; }
      SDL_UnlockMutex(cerrojo);
    }
  }
  fflush(NULL); _exit(0);   // el hilo lector puede seguir esperando en stdin
}
