// One local whisper.cpp context per listening session. stdin carries
// length-prefixed 16 kHz mono PCM blocks, stdout returns one line per result.
#include <whisper.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>

// Report the backend Whisper actually initialized, independent of build flags.
static char backend[32] = "CPU";

static void monitor_log(enum ggml_log_level level, const char *text, void *unused) {
    (void)level;
    (void)unused;
    fputs(text, stderr);
    const char *start = strstr(text, "using ");
    if (start && strstr(start, " backend")) {
        char device[32];
        if (sscanf(start, "using %31[A-Za-z0-9_]", device) == 1 &&
            (!strncmp(device, "CUDA", 4) || !strncmp(device, "Vulkan", 6))) {
            snprintf(backend, sizeof backend, "%s", device);
        }
    }
}

int main(int argc, char **argv) {
    if (argc != 4) return 1;
    // Keep library and debugger output away from the caption protocol.
    int fd = dup(STDOUT_FILENO);
    if (fd < 0 || dup2(STDERR_FILENO, STDOUT_FILENO) < 0) return 1;
    FILE *reply = fdopen(fd, "w");
    if (!reply) return 1;
    whisper_log_set(monitor_log, NULL);
    struct whisper_context_params config = whisper_context_default_params();
    if (strcmp(argv[3], "cpu") == 0) {
        config.use_gpu = false;
        config.flash_attn = false;
    }
    struct whisper_context *ctx = whisper_init_from_file_with_params(argv[1], config);
    if (!ctx) return 2;
    struct whisper_full_params p = whisper_full_default_params(WHISPER_SAMPLING_GREEDY);
    p.n_threads = 6;
    int lock_language = strcmp(argv[2], "stable") == 0;
    int candidate = -1;
    p.language = lock_language ? "auto" : argv[2];
    p.translate = false;
    p.max_tokens = 128;
    p.no_context = true;
    p.no_timestamps = true;
    p.single_segment = true;
    p.print_progress = p.print_realtime = p.print_timestamps = false;
    // Whisper groups ♪ and ♫ with non-speech tokens. Let the model emit them.
    p.suppress_nst = false;
    p.greedy.best_of = 1;
    p.temperature_inc = 0;
    static float samples[16 * WHISPER_SAMPLE_RATE];
    static int16_t pcm[16 * WHISPER_SAMPLE_RATE];
    uint32_t count;
    fprintf(reply, "ready\t%s\n", backend);
    fflush(reply);
    while (fread(&count, sizeof count, 1, stdin) == 1) {
        if (count > sizeof pcm / sizeof *pcm || fread(pcm, sizeof *pcm, count, stdin) != count)
            return 3;
        for (uint32_t i = 0; i < count; ++i) samples[i] = pcm[i] / 32768.f;
        if (whisper_full(ctx, p, samples, count)) return 4;
        // Avoid redetecting an accent on every short preview. Wait for two
        // consistent results using at least three seconds of audio each.
        if (lock_language && count >= 3 * WHISPER_SAMPLE_RATE && whisper_full_n_segments(ctx)) {
            int id = whisper_full_lang_id(ctx);
            if (id >= 0 && id == candidate && whisper_lang_str(id)) {
                p.language = whisper_lang_str(id);
                lock_language = 0;
                fprintf(reply, "language\t%s\n", p.language);
            }
            candidate = id;
        }
        fputs("caption\t", reply);
        for (int i = 0; i < whisper_full_n_segments(ctx); ++i) {
            const char *s = whisper_full_get_segment_text(ctx, i);
            for (; *s; ++s) fputc(*s == '\n' || *s == '\r' ? ' ' : *s, reply);
        }
        fputc('\n', reply);
        fflush(reply);
    }
    whisper_free(ctx);
    return 0;
}
