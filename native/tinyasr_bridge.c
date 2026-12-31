/* Long-lived TinyASR bridge.
 *
 * Line protocol on stdin/stdout (tab-separated commands, JSON lines out):
 *   PRELOAD<TAB>asr_path<TAB>vad_path
 *   START<TAB>lang
 *   AUDIO<TAB>base64(float32 little-endian mono 16 kHz)
 *   FINISH
 *   PING
 *   QUIT
 *
 * Output lines:
 *   {"type":"ready","version":10,"chunk_ms":320,"langs":["fa",...]}
 *   {"type":"events","events":[...]}
 *   {"type":"done"}
 *   {"type":"error","message":"..."}
 */
#define _POSIX_C_SOURCE 200809L
#include <errno.h>
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#else
#include <time.h>
#include <unistd.h>
#endif

#include "tinyasr.h"

static tinyasr_models *g_models = NULL;
static tinyasr_session *g_session = NULL;

static double now_seconds(void) {
#ifdef _WIN32
    LARGE_INTEGER freq, counter;
    QueryPerformanceFrequency(&freq);
    QueryPerformanceCounter(&counter);
    return (double)counter.QuadPart / (double)freq.QuadPart;
#else
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (double)ts.tv_sec + (double)ts.tv_nsec * 1e-9;
#endif
}

static char *dup_string(const char *s) {
    size_t n = strlen(s ? s : "") + 1;
    char *out = (char *)malloc(n);
    if (out) memcpy(out, s ? s : "", n);
    return out;
}

static long cpu_count(void) {
#ifdef _WIN32
    DWORD n = GetActiveProcessorCount(ALL_PROCESSOR_GROUPS);
    return n > 0 ? (long)n : 1;
#else
    long n = sysconf(_SC_NPROCESSORS_ONLN);
    return n > 0 ? n : 1;
#endif
}

/* Portable getline(): returns line length, or -1 at EOF/error. */
static int read_line(FILE *f, char **buf, size_t *cap) {
    size_t len = 0;
    if (*buf == NULL || *cap == 0) {
        *cap = 256;
        *buf = (char *)malloc(*cap);
        if (!*buf) return -1;
    }
    for (;;) {
        if (len + 2 > *cap) {
            size_t ncap = (*cap) * 2;
            char *nb = (char *)realloc(*buf, ncap);
            if (!nb) return -1;
            *buf = nb;
            *cap = ncap;
        }
        int c = fgetc(f);
        if (c == EOF) {
            if (len == 0) return -1;
            (*buf)[len] = '\0';
            return (int)len;
        }
        if (c == '\n') {
            (*buf)[len] = '\0';
            return (int)len;
        }
        (*buf)[len++] = (char)c;
    }
}

static void print_json_string(FILE *f, const char *s) {
    fputc('"', f);
    for (; s && *s; s++) {
        unsigned char c = (unsigned char)*s;
        switch (c) {
        case '"': fputs("\\\"", f); break;
        case '\\': fputs("\\\\", f); break;
        case '\b': fputs("\\b", f); break;
        case '\f': fputs("\\f", f); break;
        case '\n': fputs("\\n", f); break;
        case '\r': fputs("\\r", f); break;
        case '\t': fputs("\\t", f); break;
        default:
            if (c < 0x20) fprintf(f, "\\u%04x", c);
            else fputc(c, f);
        }
    }
    fputc('"', f);
}

static void emit_error(const char *message) {
    fputs("{\"type\":\"error\",\"message\":", stdout);
    print_json_string(stdout, message ? message : "unknown error");
    fputs("}\n", stdout);
    fflush(stdout);
}

static void emit_events_kind(const char *json, const char *kind) {
    if (!json) return;
    /* Skip empty arrays so the Python side is not woken unnecessarily. */
    const char *p = json;
    while (*p == ' ' || *p == '\n' || *p == '\r' || *p == '\t') p++;
    if (*p == '\0') return;
    if (p[0] == '[' && p[1] == ']') return;
    fputs("{\"type\":\"", stdout);
    fputs(kind, stdout);
    fputs("\",\"events\":", stdout);
    fputs(p, stdout);
    fputs("}\n", stdout);
    fflush(stdout);
}

static void emit_events(const char *json) {
    emit_events_kind(json, "events");
}

static void emit_ready(const tinyasr_models *m) {
    fputs("{\"type\":\"ready\",\"version\":", stdout);
    fprintf(stdout, "%u", tinyasr_version());
    fputs(",\"chunk_ms\":", stdout);
    fprintf(stdout, "%u", tinyasr_chunk_ms(m));
    fputs(",\"langs\":[", stdout);
    uint32_t n = tinyasr_lang_count(m);
    for (uint32_t i = 0; i < n; i++) {
        if (i) fputc(',', stdout);
        print_json_string(stdout, tinyasr_lang(m, i));
    }
    fputs("]}\n", stdout);
    fflush(stdout);
}

static int b64_value(unsigned char c) {
    if (c >= 'A' && c <= 'Z') return c - 'A';
    if (c >= 'a' && c <= 'z') return c - 'a' + 26;
    if (c >= '0' && c <= '9') return c - '0' + 52;
    if (c == '+') return 62;
    if (c == '/') return 63;
    return -1;
}

/* Decode base64 into a freshly allocated byte buffer. Returns NULL on error. */
static unsigned char *b64_decode(const char *s, size_t slen, size_t *out_len) {
    size_t cap = (slen / 4 + 1) * 3;
    unsigned char *out = malloc(cap ? cap : 1);
    if (!out) return NULL;
    size_t o = 0;
    int val = 0, valb = -8;
    for (size_t i = 0; i < slen; i++) {
        unsigned char c = (unsigned char)s[i];
        if (c == '=' || c == '\r' || c == '\n' || c == ' ' || c == '\t') continue;
        int d = b64_value(c);
        if (d < 0) { free(out); return NULL; }
        val = (val << 6) + d;
        valb += 6;
        if (valb >= 0) {
            if (o + 1 > cap) {
                cap *= 2;
                unsigned char *n = realloc(out, cap);
                if (!n) { free(out); return NULL; }
                out = n;
            }
            out[o++] = (unsigned char)((val >> valb) & 0xFF);
            valb -= 8;
        }
    }
    *out_len = o;
    return out;
}

static int cmd_preload(const char *args) {
    /* args: asr_path<TAB>vad_path (vad_path optional: "-" means none) */
    char *copy = dup_string(args ? args : "");
    if (!copy) { emit_error("out of memory"); return -1; }
    char *asr = copy;
    char *vad = strchr(asr, '\t');
    if (vad) { *vad++ = '\0'; }
    if (!asr[0]) { free(copy); emit_error("PRELOAD needs an ASR model path"); return -1; }
    if (vad && strcmp(vad, "-") == 0) vad = NULL;

    if (g_models) { tinyasr_free(g_models); g_models = NULL; }
    if (g_session) { tinyasr_session_free(g_session); g_session = NULL; }

    char err[512] = {0};
    tinyasr_models *m = tinyasr_load_file(asr, vad, err, sizeof err);
    if (!m) {
        emit_error(err[0] ? err : "failed to load TinyASR model");
        free(copy);
        return -1;
    }
    long ncpu = cpu_count();
    uint32_t threads = (uint32_t)(ncpu > 4 ? 4 : ncpu);
    if (threads > 1) tinyasr_set_threads(m, threads);
    g_models = m;
    emit_ready(m);
    free(copy);
    return 0;
}

static int cmd_start(const char *lang) {
    if (!g_models) { emit_error("no model loaded"); return -1; }
    if (g_session) { tinyasr_session_free(g_session); g_session = NULL; }
    if (!lang || !lang[0]) { emit_error("START needs a language"); return -1; }
    char err[512] = {0};
    /* beam 0 = default (4); low_cpu 0 = full quality on the caller thread. */
    tinyasr_session *s = tinyasr_session_new(g_models, lang, now_seconds, 0, 0, err, sizeof err);
    if (!s) {
        emit_error(err[0] ? err : "failed to start TinyASR session");
        return -1;
    }
    g_session = s;
    return 0;
}

static int cmd_audio(const char *b64) {
    if (!g_session) { emit_error("AUDIO without START"); return -1; }
    if (!b64 || !b64[0]) return 0;
    size_t nbytes = 0;
    unsigned char *raw = b64_decode(b64, strlen(b64), &nbytes);
    if (!raw) { emit_error("invalid base64 audio"); return -1; }
    if (nbytes % 4 != 0) {
        free(raw);
        emit_error("audio payload length must be a multiple of 4");
        return -1;
    }
    size_t count = nbytes / 4;
    float *pcm = malloc((count ? count : 1) * sizeof(float));
    if (!pcm) { free(raw); emit_error("out of memory"); return -1; }
    /* The sender writes little-endian IEEE-754 float32. */
    for (size_t i = 0; i < count; i++) {
        uint32_t bits = (uint32_t)raw[i * 4] |
                        ((uint32_t)raw[i * 4 + 1] << 8) |
                        ((uint32_t)raw[i * 4 + 2] << 16) |
                        ((uint32_t)raw[i * 4 + 3] << 24);
        float f;
        memcpy(&f, &bits, sizeof f);
        pcm[i] = f;
    }
    free(raw);
    const char *events = tinyasr_session_push(g_session, pcm, count);
    emit_events(events);
    free(pcm);
    return 0;
}

static int cmd_finish(void) {
    if (!g_session) { emit_error("FINISH without START"); return -1; }
    const char *events = tinyasr_session_finish(g_session);
    emit_events_kind(events, "finish_events");
    tinyasr_session_free(g_session);
    g_session = NULL;
    fputs("{\"type\":\"done\"}\n", stdout);
    fflush(stdout);
    return 0;
}

int main(int argc, char **argv) {
    (void)argc;
    (void)argv;
    setvbuf(stdout, NULL, _IOLBF, 0);
    char *line = NULL;
    size_t cap = 0;
    int n;
    while ((n = read_line(stdin, &line, &cap)) >= 0) {
        while (n > 0 && (line[n - 1] == '\n' || line[n - 1] == '\r')) line[--n] = '\0';
        if (n == 0) continue;
        char *tab = strchr(line, '\t');
        char *args = NULL;
        if (tab) { *tab = '\0'; args = tab + 1; }
        if (strcmp(line, "QUIT") == 0) {
            break;
        } else if (strcmp(line, "PING") == 0) {
            fputs("{\"type\":\"pong\"}\n", stdout);
            fflush(stdout);
        } else if (strcmp(line, "PRELOAD") == 0) {
            cmd_preload(args);
        } else if (strcmp(line, "START") == 0) {
            cmd_start(args);
        } else if (strcmp(line, "AUDIO") == 0) {
            cmd_audio(args);
        } else if (strcmp(line, "FINISH") == 0) {
            cmd_finish();
        } else {
            emit_error("unknown command");
        }
    }
    free(line);
    if (g_session) { tinyasr_session_free(g_session); g_session = NULL; }
    if (g_models) { tinyasr_free(g_models); g_models = NULL; }
    return 0;
}
