/* Vamp's recognizer: detect.py in C (its comments say why). Times are in seconds before the
 * newest note, so floats are exact enough. Runs in the panel task on a copy of the notes.
 */
#include "vamp_state.h"

#define CLEAN 0.95f
#define LOOSE 0.80f
#define LOOSE_PASSES 2.5f
#define TOL 0.11f
#define FOLLOW 0.5f
#define MIN_LEN 0.9f
#define MAX_LEN 20.0f
#define MIN_WINDOW 1.0f
#define MIN_NOTES 4
#define SAME_NOTES 16
#define SAME_HITS 8                     /* ordinary pads, steady */
#define SAME_RHYTHM 5                   /* ordinary pads, uneven gaps */
#define UNEVEN 1.4f
#define CHORD 0.05f
#define BETTER 0.08f

#define N (V->copy)                     /* the notes; their times through tm() */

static float tm(int i, int n)           /* note i's time, the newest (n) at 0 */
{
    return (float)(N[i].t - N[n].t) * (1.0f / TK_PER_S);
}

static int same(int i, int k)
{
    return N[i].pad == N[k].pad && N[i].note == N[k].note;
}

float vamp_sin(float x)
{
    const float pi = 3.14159265f;
    x -= 2 * pi * (float)iround(x / (2 * pi));
    if (x > pi / 2)
        x = pi - x;
    else if (x < -pi / 2)
        x = -pi - x;
    float y = x * x;
    return x * (1 - y / 6 * (1 - y / 20 * (1 - y / 42 * (1 - y / 72))));
}

float vamp_atan2(float y, float x)
{
    const float pi = 3.14159265f;
    float ax = absf(x), ay = absf(y), big = ax > ay ? ax : ay;
    if (big == 0)
        return 0;
    float a = (ax < ay ? ax : ay) / big, s = a * a;
    float r = ((-0.0464964749f * s + 0.15931422f) * s - 0.327622764f) * s * a + a;
    if (ay > ax)
        r = pi / 2 - r;
    if (x < 0)
        r = pi - r;
    return y < 0 ? -r : r;
}

static float log_2(float m)
{
    float whole = 0;
    while (m >= 2) {
        m *= 0.5f;
        whole += 1;
    }
    while (m < 1) {
        m *= 2;
        whole -= 1;
    }
    float z = (m - 1) / (m + 1), zz = z * z;
    return whole + 2.8853901f * z * (1 + zz * (1 / 3.0f + zz * (0.2f + zz / 7)));
}

/* n^0.153, the weight of a riff with many notes (detect.py `evidence`) */
static float evidence(int n)
{
    float r = 1, term = 1, x = 0.153f * 0.69314718f * log_2((float)n);
    for (int i = 1; i < 8; i++) {
        term *= x / (float)i;
        r += term;
    }
    return r;
}

/* Assume note n repeats note i; returns the share of notes that match, and the length. */
static float compare(int last, int n, int i, float passes, float *length)
{
    float now = tm(n, last), lag = now - tm(i, last), first_lag = lag, lag_sum = 0;
    float window = passes * lag > MIN_WINDOW ? passes * lag : MIN_WINDOW;
    uint32_t used[MAX_HIST / 32] = {0};
    int matched = 0, total = 0, k = n;
    *length = first_lag;
    while (k >= 0 && (now - tm(k, last) < window - CHORD || total < MIN_NOTES)) {
        float t = tm(k, last), best_err = TOL;
        int best = -1;
        for (int j = k - 1; j >= 0 && tm(j, last) >= t - lag - TOL; j--) {
            float err = absf(t - lag - tm(j, last));
            if (err < best_err && same(j, k) && !(used[j / 32] >> (j % 32) & 1)) {
                best = j;
                best_err = err;
            }
        }
        total++;
        if (best >= 0) {
            float d = t - tm(best, last);
            used[best / 32] |= 1u << (best % 32);
            matched++;
            lag_sum += d;
            lag += FOLLOW * (d - lag);
        }
        k--;
    }
    if (matched < MIN_NOTES - 1)
        return 0;
    float lo = tm(k + 1, last) - lag - CHORD, hi = now - first_lag + CHORD;
    int earlier = 0;
    for (int j = 0; j < n; j++)
        earlier += tm(j, last) >= lo && tm(j, last) <= hi;
    *length = lag_sum / (float)matched;
    return 2.0f * (float)matched / (float)(total + (earlier > matched ? earlier : matched));
}

/* Is the last pass just one note or chord, not yet repeated very often? */
static int monotone(int n, float length)
{
    int hits = 1, need = SAME_NOTES, plain = 1;
    float last = 0, shortest = 1e9f, longest = 0;
    for (int j = n; j >= 0 && j > n - 6 && -tm(j, n) < CHORD; j--)
        plain &= N[j].note == PLAIN;
    for (int k = n; k >= 0; k--) {
        int in = 0;
        for (int j = n; j >= 0 && j > n - 6; j--)
            in |= -tm(j, n) < CHORD && same(j, k);
        if (!in)
            break;
        float gap = last - tm(k, n);
        if (gap >= CHORD) {
            hits++;
            last = tm(k, n);
            shortest = gap < shortest ? gap : shortest;
            longest = gap > longest ? gap : longest;
        }
    }
    if (plain)                          /* a drum pad: here the rhythm is the riff */
        need = longest > UNEVEN * shortest ? SAME_RHYTHM : SAME_HITS;
    return hits < need && -last > length - TOL;
}

/* Is the last pass more like the one before the previous one: A A' A A'? */
static int alternates(int n, float lag, float score)
{
    int best = -1;
    float err = 2 * TOL, length;
    for (int i = 0; i < n; i++) {
        float d = absf(-tm(i, n) - 2 * lag);
        if (d < err && same(i, n)) {
            best = i;
            err = d;
        }
    }
    return best >= 0 && compare(n, n, best, 0.5f, &length) > score + 0.03f;
}

static const uint8_t BEATS[] = {2, 3, 4, 5, 6, 7, 8, 10, 12, 16, 20, 24, 28, 32, 48, 64};

static int count_beats(float length, const float *pos, int n)
{
    static const uint8_t PER_BEAT[4] = {1, 2, 4, 3};
    static const float EXTRA[4] = {0, 0.789f, 2.326f, 1.981f};
    int best = 4;
    float best_cost = 1e9f, weight = evidence(n);
    for (unsigned b = 0; b < sizeof BEATS; b++) {
        int beats = BEATS[b];
        float bpm = 60 * (float)beats / length, beat = length / (float)beats, fit = 1e9f;
        if (bpm < 55 || bpm > 200)
            continue;
        for (int q = 0; q < 4; q++) {
            float step = beat / (float)PER_BEAT[q];
            for (int k = -3; k < 4; k++) {
                float err = 0;
                for (int i = 0; i < n; i++) {
                    float x = (pos[i] + (float)k * 0.012f) / step;
                    float e = (x - (float)iround(x)) * step / 0.047f;
                    e *= e;
                    err += e < 6 ? e : 6;
                }
                err = weight * err / (float)n + EXTRA[q];
                if (err < fit)
                    fit = err;
            }
        }
        float tempo = bpm > 91.622f ? bpm / 91.622f : 91.622f / bpm;
        float odd = (beats & (beats - 1)) == 0 ? (beats == 2 ? 0.153f : 0) : beats % 3 == 0 ? 0.306f : 2.251f;
        float cost = fit + 1.527f * (tempo - 1) + odd;
        if (cost < best_cost) {
            best_cost = cost;
            best = beats;
        }
    }
    return best;
}

static void make_loop(int n, float length)
{
    struct vfound *f = &V->found;
    /* Beat 1: the earliest note from which everything repeats one length later. */
    float start = -length, tol = 1.5f * TOL, lag = length;
    int misses = 0;
    for (int k = n; k >= 0 && misses < 2; k--) {
        float t = tm(k, n), hit = 0, err = 1e9f;
        for (int j = k + 1; j <= n; j++) {
            float d = tm(j, n) - t;
            if (same(j, k) && absf(d - lag) < tol && absf(d - lag) < err) {
                err = absf(d - lag);
                hit = d;
            }
        }
        if (err < 1e8f) {
            lag += FOLLOW * (hit - lag);
            start = t;
            misses = 0;
        } else if (t < -length) {
            misses++;
        }
    }
    /* Follow beat 1 to the last pass, so that tempo changes don't move it. */
    float one = start;
    for (int k = 0; k <= n;) {
        int best = -1;
        float err = 2 * TOL;
        for (; k <= n && tm(k, n) < one + length + 2 * TOL; k++) {
            float d = absf(tm(k, n) - one - length);
            if (d >= err)
                continue;
            for (int j = 0; j <= n; j++)
                if (absf(tm(j, n) - one) < CHORD && same(j, k)) {
                    best = k;
                    err = d;
                    break;
                }
        }
        if (best < 0)
            break;
        one = tm(best, n);
    }
    /* The notes of the last pass, sorted by position. */
    float pos[MAX_HIST];
    uint8_t of[MAX_HIST];
    int m = 0;
    for (int k = 0; k <= n; k++) {
        if (tm(k, n) <= -length + CHORD)
            continue;
        float x = tm(k, n) - one;
        x -= length * (float)ifloor(x / length);
        if (x > length - CHORD)
            x -= length;
        int i = m++;
        for (; i > 0 && pos[i - 1] > x; i--) {
            pos[i] = pos[i - 1];
            of[i] = of[i - 1];
        }
        pos[i] = x;
        of[i] = (uint8_t)k;
    }
    f->beats = count_beats(length, pos, m);
    f->length = iround(length * TK_PER_S);
    f->one = N[n].t + iround(one * TK_PER_S);
    f->n = m;
    for (int i = 0; i < m; i++) {
        f->notes[i].pos = iround(pos[i] * TK_PER_S);
        f->notes[i].pad = N[of[i]].pad;
        f->notes[i].note = N[of[i]].note;
        f->notes[i].vel = N[of[i]].vel;
    }
}

static int find(int count)
{
    int n = count - 1, any = 0;
    float length = 0, score = 0;
    for (int i = n - 1; i >= 0; i--) {
        float lag = -tm(i, n), len;
        if (lag > MAX_LEN)
            break;
        if (lag < MIN_LEN || !same(i, n))
            continue;
        float s = compare(n, n, i, 1, &len);
        if (s < CLEAN) {                /* a mistake or a changed ending: wait for more passes */
            float one_pass = s;
            s = compare(n, n, i, LOOSE_PASSES, &len);
            if (s < LOOSE || alternates(n, lag, one_pass))
                continue;
        }
        if (monotone(n, len))
            continue;
        if (!any || s >= score + BETTER) {      /* shortest first */
            any = 1;
            length = len;
            score = s;
        }
    }
    if (any)
        make_loop(n, length);
    return any;
}

/* ONCE: the length of a riff that was played a single time (once.py says why). t: its notes in
   seconds after the first, n of them; released: when the last pad came up. */
#define SLICE 1200                      /* beat lengths x notes per call: about 2 ms on the SP, estimated */
#define LONGEST 32.0f                   /* s; a longer riff is not for ONCE */

/* Returns 1 when done; until then it must be called again with the same notes. */
static int guess(const float *heard, int count, int hint, float released, float fixed, struct vsearch *srch)
{
    static const uint8_t PER_BEAT[4] = {1, 2, 4, 3};
    static const float EXTRA[4] = {0, 0.839f, 2.148f, 1.656f};
    const float pi2 = 6.2831853f;
    float pos[MAX_HIST], gaps[MAX_HIST];
    struct vplan *out = &srch->best;
    int n = 0, g = 0;
    if (srch->beat == 0) {
        srch->cost = 1e9f;
        out->length = out->beats = out->meter = 0;
    }
    for (int i = 0; i < count; i++)
        if (!n || heard[i] - pos[n - 1] > 0.05f)
            pos[n++] = heard[i];
    if (n < 3 || pos[n - 1] > LONGEST)
        return 1;
    for (int i = 1; i < n; i++) {
        float d = pos[i] - pos[i - 1];
        int k = g++;
        for (; k > 0 && gaps[k - 1] > d; k--)
            gaps[k] = gaps[k - 1];
        gaps[k] = d;
    }
    float usual = gaps[g / 2], last = pos[n - 1];
    float finer = 1 + (0.02f / last < 0.01f ? 0.02f / last : 0.01f);
    float beat = fixed > 0 ? fixed : srch->beat == 0 ? 60 / 200.0f : srch->beat;  /* fixed: another track's */
    for (int left = SLICE / n + 1; beat <= 60 / 55.0f; beat *= finer) {
        if (left-- == 0) {
            srch->beat = beat;
            return 0;
        }
        float tempo = 1.276f * absf(log_2(60 / beat / 81.153f)), fit = 1e9f, shift = 0;
        for (int q = 0; q < 4; q++) {
            float step = beat / (float)PER_BEAT[q], w = pi2 / step, si = 0, co = 0, err = 0;
            for (int i = 0; i < n; i++) {
                si += vamp_sin(w * pos[i]);
                co += vamp_sin(w * pos[i] + pi2 / 4);
            }
            float s = vamp_atan2(si, co) / w;
            for (int i = 0; i < n; i++) {
                float e = (pos[i] - s - step * (float)iround((pos[i] - s) / step)) / 0.03f;
                e *= e;
                err += e < 6 ? e : 6;
            }
            float c = err / (float)n + EXTRA[q];
            if (c < fit) {
                fit = c;
                shift = s;
            }
        }
        for (int m = hint ? hint : 4; m >= (hint ? hint : 3); m--) {
            int k = (int)((last - shift) / beat / (float)m + 0.12f / (float)m) + 1;
            for (int bars = k; bars <= k + 1; bars++) {
                float length = (float)(bars * m) * beat, tail = length - last;
                if (released > length + 0.5f * beat || length < 0.9f)
                    continue;
                float cost = fit + tempo + (m == 3 && !hint ? 0.226f : 0);
                cost += (bars & (bars - 1)) == 0 ? 0 : 1.788f;
                cost += tail > usual ? 0.841f * (tail - usual) / beat : 0;
                cost += tail < usual ? 1.722f * (1 - tail / usual) : 0;
                if (cost < srch->cost) {
                    srch->cost = cost;
                    out->length = iround(length * TK_PER_S);
                    out->beats = bars * m;
                    out->meter = m;
                }
            }
        }
        if (fixed > 0)
            break;
    }
    return 1;
}

static void plan_poll(int32_t now)
{
    uint32_t asked = V->plan_asked;
    int n = V->heard_n, cells = !vamp_listening();     /* cells: the bare riff is looping already */
    if (V->plan_for == asked || !n || (cells ? !V->bare : !V->once))
        return;
    float t[MAX_HIST];
    for (int i = 0; i < n; i++) {
        if (!cells && V->heard[i].dur < 0)
            return;                     /* a pad is still held */
        t[i] = (float)(V->heard[i].t - V->heard[0].t) * (1.0f / TK_PER_S);
    }
    int32_t quiet = now - V->heard[n - 1].t;
    float released = (float)(V->released - V->heard[0].t) * (1.0f / TK_PER_S);
    int32_t wait = V->once == MODE_RESTS ? TK(0.1f) : TK(0.3f);    /* RESTS: its bar line comes soon */
    if (V->plan_asked != asked || (!cells && (quiet < wait || now - V->released < TK(CHORD))))
        return;
    struct vsearch *srch = &V->search;
    if (srch->asked != asked) {
        srch->asked = asked;
        srch->beat = 0;
    }
    int32_t fixed = vamp_fixed_beat();
    if (!guess(t, n, V->meter, released, fixed ? (float)fixed * (1.0f / TK_PER_S) : 0, srch))
        return;                         /* goes on at the next tick */
    srch->beat = 0;
    struct vplan p = srch->best;
    if (V->plan_asked != asked)
        return;                         /* a new note: too late */
    /* SMPL_TASK can ask again at any moment, but then plan_for no longer matches */
    V->plan.length = p.length;
    V->plan.meter = p.meter;
    V->plan.beats = p.beats;
    __asm__ volatile("" ::: "memory");
    V->plan_for = asked;
}

void vamp_find_poll(int32_t now)
{
    if (V->once || V->bare) {
        plan_poll(now);
        return;
    }
    uint32_t count = V->heard_count;
    int n = V->heard_n;
    if (!vamp_listening() || V->found_ready || count == V->looked_at || n < 2)
        return;
    for (int i = 0; i < n; i++)
        V->copy[i] = V->heard[i];
    if (V->heard_count != count || now - V->copy[n - 1].t < TK(CHORD))
        return;                         /* a new note came in, or the chord isn't complete: next time */
    V->looked_at = count;
    if (!find(n))
        return;
    V->found.heard = count;
    __asm__ volatile("" ::: "memory");
    if (V->looked_at == count)          /* not cleared meanwhile */
        V->found_ready = 1;
}
