#include "rv_packet.h"

#include <math.h>
#include <string.h>

static inline void put_u16(uint8_t *p, uint16_t v)
{
    p[0] = (uint8_t)(v & 0xFF);
    p[1] = (uint8_t)(v >> 8);
}

static inline void put_u32(uint8_t *p, uint32_t v)
{
    p[0] = (uint8_t)(v & 0xFF);
    p[1] = (uint8_t)((v >> 8) & 0xFF);
    p[2] = (uint8_t)((v >> 16) & 0xFF);
    p[3] = (uint8_t)((v >> 24) & 0xFF);
}

static inline void put_u64(uint8_t *p, uint64_t v)
{
    put_u32(p, (uint32_t)(v & 0xFFFFFFFFu));
    put_u32(p + 4, (uint32_t)(v >> 32));
}

static inline void put_f32(uint8_t *p, float v)
{
    memcpy(p, &v, sizeof(v));   /* ESP32-C3 is little-endian */
}

void rv_summarize(const ld2450_frame_t *f, rv_summary_t *out)
{
    uint32_t speed_sum = 0;
    uint32_t n = 0;
    uint8_t flags = 0;
    int32_t nearest_sq = 0;
    float nearest_cm = 0.0f;

    for (int i = 0; i < LD2450_TARGETS; i++) {
        if (!f->target[i].active) {
            continue;
        }
        const int32_t x = f->target[i].x_mm;
        const int32_t y = f->target[i].y_mm;
        const int32_t s = f->target[i].speed_cms;
        const int32_t mag = s < 0 ? -s : s;
        const int32_t d_sq = x * x + y * y;   /* fits int32: max ~94e6 */

        speed_sum += (uint32_t)mag;
        n++;
        if (mag >= 5) {
            flags |= RV_FLAG_MOTION;
        }
        if (nearest_sq == 0 || d_sq < nearest_sq) {
            nearest_sq = d_sq;
        }
    }

    if (n > 0) {
        flags |= RV_FLAG_PRESENCE;
        nearest_cm = sqrtf((float)nearest_sq) / 10.0f;   /* one sqrt per frame */
    }

    out->n_targets = (uint8_t)n;
    out->flags = flags;
    out->mean_abs_speed = n ? (float)speed_sum / (float)n : 0.0f;
    out->nearest_cm = nearest_cm;
}

size_t rv_build_vitals(uint8_t out[RV_VITALS_LEN], uint8_t node_id,
                       const ld2450_frame_t *f, const rv_summary_t *s)
{
    memset(out, 0, RV_VITALS_LEN);

    put_u32(out + 0, RV_MAGIC_VITALS);
    out[4] = node_id;
    out[5] = s->flags;
    put_u16(out + 6, 0);                              /* breathing BPM*100 */
    put_u32(out + 8, 0);                              /* heart BPM*10000   */
    out[12] = 0;                                      /* RSSI              */
    out[13] = s->n_targets;
    /* 14-15 reserved */
    put_f32(out + 16, s->mean_abs_speed);
    put_f32(out + 20, (float)s->n_targets / (float)LD2450_TARGETS);
    put_u32(out + 24, (uint32_t)f->ts_ms);
    put_u32(out + 28, 0);                             /* reserved2         */
    return RV_VITALS_LEN;
}

size_t rv_build_fused(uint8_t out[RV_FUSED_LEN], uint8_t node_id,
                      const ld2450_frame_t *f, const rv_summary_t *s)
{
    const uint8_t present = s->n_targets > 0;

    memset(out, 0, RV_FUSED_LEN);

    put_u32(out + 0, RV_MAGIC_FUSED);
    out[4] = node_id;
    out[5] = s->flags | (present ? RV_FLAG_MMWAVE : 0);
    put_u16(out + 6, 0);                              /* fused breathing   */
    put_u32(out + 8, 0);                              /* fused heart rate  */
    out[12] = 0;                                      /* RSSI              */
    out[13] = s->n_targets;
    out[14] = RV_MMWAVE_TYPE_LD2450;
    out[15] = present ? 100 : 0;                      /* fusion_confidence */
    put_f32(out + 16, s->mean_abs_speed);
    put_f32(out + 20, (float)s->n_targets / (float)LD2450_TARGETS);
    put_u32(out + 24, (uint32_t)f->ts_ms);
    /* mmWave extension */
    put_f32(out + 28, 0.0f);                          /* mmwave_hr_bpm     */
    put_f32(out + 32, 0.0f);                          /* mmwave_br_bpm     */
    put_f32(out + 36, s->nearest_cm);                 /* mmwave_distance   */
    out[40] = s->n_targets;                           /* mmwave_targets    */
    out[41] = present ? 100 : 0;                      /* mmwave_confidence */
    put_u16(out + 42, 0);                             /* reserved3         */
    put_u32(out + 44, 0);                             /* reserved4         */
    return RV_FUSED_LEN;
}

size_t rv_build_features(uint8_t out[RV_FEATURE_LEN], uint8_t node_id,
                         const ld2450_frame_t *f, const rv_summary_t *s,
                         uint16_t seq, int64_t timestamp_us)
{
    /* Every byte of the 48-byte layout is written below, so no memset. */
    put_u32(out + 0, RV_MAGIC_FEATURE);
    out[4] = node_id;
    out[5] = 0;                                       /* reserved          */
    put_u16(out + 6, seq);
    put_u64(out + 8, (uint64_t)timestamp_us);

    for (int i = 0; i < LD2450_TARGETS; i++) {
        const float x = f->target[i].active ? (float)f->target[i].x_mm : 0.0f;
        const float y = f->target[i].active ? (float)f->target[i].y_mm : 0.0f;
        put_f32(out + 16 + (i * 2 + 0) * 4, x);
        put_f32(out + 16 + (i * 2 + 1) * 4, y);
    }
    put_f32(out + 40, (float)s->n_targets);           /* features[6]        */
    put_f32(out + 44, s->mean_abs_speed);             /* features[7]        */
    return RV_FEATURE_LEN;
}
