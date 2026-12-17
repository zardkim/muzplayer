/* How loud each band of notes is through a song, for the bars that move with the music where the
 * page can't look at the sound itself (phones, the mini players): backend/app/spectrum.py.
 *
 *   ffmpeg ... -ac 1 -ar 32000 -f s16le - | spectrum > out
 *
 * In: mono 16-bit samples at RATE. Out: "MZS1", frames a second, bands, two zero bytes; then BANDS
 * bytes for each frame: level = (dB + 100) * 2.5, the high notes lifted as the page does (3.5 dB an
 * octave around 1 kHz). Bands run evenly by pitch from LOW to HIGH, as in spectrum.ts. */
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#define RATE 32000
#define N 2048
#define FPS 25
#define HOP (RATE / FPS)
#define BANDS 24
#define LOW 45.0
#define HIGH 15000.0

static double re[N], im[N], win[N], wr[N / 2], wi[N / 2];
static int rev[N];

static void fft(void) {
  for (int i = 0; i < N; i++)
    if (rev[i] > i) { double t = re[i]; re[i] = re[rev[i]]; re[rev[i]] = t; }
  for (int len = 2; len <= N; len <<= 1) {
    int half = len / 2, step = N / len;
    for (int i = 0; i < N; i += len)
      for (int k = 0; k < half; k++) {
        double c = wr[k * step], s = wi[k * step], *ar = re + i + k, *ai = im + i + k;
        double xr = ar[half] * c - ai[half] * s, xi = ar[half] * s + ai[half] * c;
        ar[half] = *ar - xr; ai[half] = *ai - xi;
        *ar += xr; *ai += xi;
      }
  }
}

int main(void) {
  static double buf[N];
  static int16_t in[HOP];
  static double db[N / 2];
  int bits = 0;
  while ((1 << bits) < N) bits++;
  for (int i = 0; i < N; i++) {
    double x = 2 * M_PI * i / N;
    win[i] = 0.42 - 0.5 * cos(x) + 0.08 * cos(2 * x); /* Blackman, as the browser's analyser */
    rev[i] = 0;
    for (int b = 0; b < bits; b++) if (i >> b & 1) rev[i] |= 1 << (bits - 1 - b);
    if (i < N / 2) { wr[i] = cos(x); wi[i] = -sin(x); }
  }
  uint8_t head[8] = {'M', 'Z', 'S', '1', FPS, BANDS, 0, 0};
  fwrite(head, 1, 8, stdout);
  double per = (double)RATE / N;
  size_t got;
  while ((got = fread(in, 2, HOP, stdin)) > 0) {
    memmove(buf, buf + HOP, (N - HOP) * sizeof *buf);
    for (int i = 0; i < HOP; i++) buf[N - HOP + i] = i < (int)got ? in[i] / 32768.0 : 0;
    for (int i = 0; i < N; i++) { re[i] = buf[i] * win[i]; im[i] = 0; }
    fft();
    for (int k = 0; k < N / 2; k++) db[k] = 10 * log10((re[k] * re[k] + im[k] * im[k]) / ((double)N * N) + 1e-14);
    uint8_t out[BANDS];
    for (int b = 0; b < BANDS; b++) {
      double from = LOW * pow(HIGH / LOW, (double)b / BANDS), to = LOW * pow(HIGH / LOW, (b + 1.0) / BANDS);
      double mid = (from + to) / 2, x = mid / per;
      int i = (int)x;
      double top = db[i] + (db[i + 1] - db[i]) * (x - i);
      for (int k = (int)ceil(from / per); k <= to / per && k < N / 2; k++) if (db[k] > top) top = db[k];
      double v = (top + 3.5 * log2(mid / 1000) + 100) * 2.5;
      out[b] = v < 0 ? 0 : v > 255 ? 255 : (uint8_t)(v + 0.5);
    }
    fwrite(out, 1, BANDS, stdout);
  }
  return ferror(stdin) || fflush(stdout) ? 1 : 0;
}
