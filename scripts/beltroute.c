/* Belt router: every net gets a path at once, crossings are priced up until none are left (negotiated congestion).
   cc -O2 -shared -fPIC -o beltroute.so beltroute.c
   Three things on a tile can be used once: its surface, and the underground lane in each axis. */
#include <stdlib.h>
#include <string.h>
#include <math.h>
static const int DX[4] = {0, 1, 0, -1}, DY[4] = {-1, 0, 1, 0};   /* N E S W */
typedef struct { float f; int s; } Q;
static Q *hp; static int hn, hc;
static void push(float f, int s) {
  if (hn == hc) { hc = hc ? hc * 2 : 4096; hp = realloc(hp, hc * sizeof(Q)); }
  int i = hn++; while (i && hp[(i - 1) / 2].f > f) { hp[i] = hp[(i - 1) / 2]; i = (i - 1) / 2; }
  hp[i].f = f; hp[i].s = s;
}
static Q pop(void) {
  Q r = hp[0], l = hp[--hn]; int i = 0;
  for (;;) { int c = 2 * i + 1; if (c >= hn) break; if (c + 1 < hn && hp[c + 1].f < hp[c].f) c++; if (hp[c].f >= l.f) break; hp[i] = hp[c]; i = c; }
  hp[i] = l; return r;
}
/* block: 1 = not free. under: bit 0 / bit 1 = an underground belt already runs there along x / y.
   own[t]: 0 anyone, k+1 only net k. nets: 6 ints (start x, y, heading in, goal x, y, heading out), directions 0..3.
   out: per net a list of (tile, direction, exit tile or -1), len[k] entries, at most cap entries in total. Returns the number of overused places (0 = done). */
int route(int W, int H, const unsigned char *block, const unsigned char *under, const int *own, int K, const int *nets, int iters,
          int *out, int *len, int cap, int *bad) {
  int T = W * H, S = T * 4, res = 1;
  float *hist = calloc(3 * T, sizeof(float)), *g = malloc(S * sizeof(float)); int *occ = calloc(3 * T, sizeof(int)), *par = malloc(S * sizeof(int)), *stamp = calloc(S, sizeof(int)), *jump = malloc(S * sizeof(int));
  int **path = calloc(K, sizeof(int *)), *pn = calloc(K, sizeof(int)); int tick = 0; float pf = .6f;
  for (int it = 0; it < iters; it++) {
    for (int k = 0; k < K; k++) {
      /* on later rounds only nets that touch an overused place move */
      if (it) {
        int hit = 0;
        for (int i = 0; i < pn[k] && !hit; i++) {
          int t = path[k][3 * i], d = path[k][3 * i + 1], b = path[k][3 * i + 2];
          if (occ[3 * t] > 1) hit = 1;
          if (b >= 0) { int ax = d & 1 ? 1 : 2; if (occ[3 * b] > 1) hit = 1; for (int u = t;; u += DX[d] + DY[d] * W) { if (occ[3 * u + ax] > 1) hit = 1; if (u == b) break; } }
        }
        if (!hit && pn[k]) continue;
      }
      for (int sgn = -1, i = 0; i < pn[k]; i++) {
        int t = path[k][3 * i], d = path[k][3 * i + 1], b = path[k][3 * i + 2]; occ[3 * t] += sgn;
        if (b >= 0) { occ[3 * b] += sgn; int ax = d & 1 ? 1 : 2; for (int u = t;; u += DX[d] + DY[d] * W) { occ[3 * u + ax] += sgn; if (u == b) break; } }
      }
      const int *n = nets + 6 * k; int st = n[1] * W + n[0], go = n[4] * W + n[3], gx = n[3], gy = n[4]; tick++; hn = 0;
#define FREE(x, y) ((x) >= 0 && (y) >= 0 && (x) < W && (y) < H && !block[(y) * W + (x)] && (!own[(y) * W + (x)] || own[(y) * W + (x)] == k + 1))
#define COST(r) ((1 + hist[r]) * (1 + pf * occ[r]))
#define HEUR(x, y) (abs((x) - gx) + abs((y) - gy))
      int s0 = st * 4 + n[2]; g[s0] = COST(3 * st); par[s0] = -1; jump[s0] = -1; stamp[s0] = tick; push(HEUR(n[0], n[1]), s0); int end = -1;
      while (hn) {
        Q q = pop(); int s = q.s, t = s / 4, d = s & 3, x = t % W, y = t / W;
        if (q.f > g[s] + HEUR(x, y) + 1e-3f) continue;
        if (t == go) { if (d != ((n[5] + 2) & 3)) { end = s; break; } continue; }
        for (int o = 0; o < 4; o++) {
          if (o == ((d + 2) & 3)) continue;
          int X = x + DX[o], Y = y + DY[o]; if (!FREE(X, Y)) continue;
          int u = Y * W + X, z = u * 4 + o; float c = g[s] + COST(3 * u) + (o != d ? .3f : 0);
          if (stamp[z] != tick || c < g[z] - 1e-4f) { stamp[z] = tick; g[z] = c; par[z] = s; jump[z] = -1; push(c + HEUR(X, Y), z); }
        }
        float c = g[s] + 4; int ax = d & 1 ? 1 : 2;
        if (!(under[t] >> (ax - 1) & 1)) {
          c += COST(3 * t + ax) - 1;
          for (int j = 1; j <= 5; j++) {
            int X = x + DX[d] * j, Y = y + DY[d] * j; if (X < 0 || Y < 0 || X >= W || Y >= H) break;
            int b = Y * W + X; if (under[b] >> (ax - 1) & 1) break;
            c += COST(3 * b + ax);
            if (j < 2 || b == go || !FREE(X, Y)) continue;
            int A = X + DX[d], B = Y + DY[d]; if (!FREE(A, B)) continue;
            int u = B * W + A, z = u * 4 + d; float e = c + COST(3 * b) - 1 + COST(3 * u);
            if (stamp[z] != tick || e < g[z] - 1e-4f) { stamp[z] = tick; g[z] = e; par[z] = s; jump[z] = b; push(e + HEUR(A, B), z); }
          }
        }
      }
      pn[k] = 0; if (end < 0) { *bad = k; res = -1; goto done; }
      int m = 0; for (int s = end; s >= 0; s = par[s]) m++;
      path[k] = realloc(path[k], 3 * m * sizeof(int)); pn[k] = m;
      int od = n[5], jb = -1; for (int s = end, i = m - 1; s >= 0; s = par[s], i--) { path[k][3 * i] = s / 4; path[k][3 * i + 1] = od; path[k][3 * i + 2] = jb; od = s & 3; jb = jump[s]; if (jb >= 0) od = s & 3; }
      for (int i = 0; i < m; i++) {
        int t = path[k][3 * i], d = path[k][3 * i + 1], b = path[k][3 * i + 2]; occ[3 * t]++;
        if (b >= 0) { occ[3 * b]++; int ax = d & 1 ? 1 : 2; for (int u = t;; u += DX[d] + DY[d] * W) { occ[3 * u + ax]++; if (u == b) break; } }
      }
    }
    res = 0; for (int r = 0; r < 3 * T; r++) if (occ[r] > 1) { res++; hist[r] += .5f * (occ[r] - 1); }
    if (!res) break; pf *= 1.25f; if (pf > 200) pf = 200;
  }
  if (res) for (int k = 0; k < K; k++) for (int i = 0; i < pn[k]; i++) if (occ[3 * path[k][3 * i]] > 1) { *bad = k; bad[1] = path[k][3 * i]; }
done:;
  int c = 0; for (int k = 0; k < K; k++) { len[k] = pn[k]; for (int i = 0; i < 3 * pn[k]; i++) if (c < cap) out[c++] = path[k][i]; free(path[k]); }
  free(hist); free(g); free(occ); free(par); free(stamp); free(jump); free(path); free(pn); return res;
}
