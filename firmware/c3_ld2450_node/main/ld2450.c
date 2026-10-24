#include "ld2450.h"

#include <string.h>

static inline uint16_t rd_u16(const uint8_t *p)
{
    return (uint16_t)p[0] | ((uint16_t)p[1] << 8);
}

/* bit15 is a sign flag, not two's complement. */
static inline int16_t sign_magnitude(uint16_t raw)
{
    if (raw & 0x8000u) {
        return (int16_t)(raw - 0x8000u);
    }
    return (int16_t)(-(int32_t)raw);
}

void ld2450_decode_target(const uint8_t *rec, ld2450_target_t *out)
{
    const uint16_t x_raw = rd_u16(rec + 0);
    const uint16_t y_raw = rd_u16(rec + 2);
    const uint16_t v_raw = rd_u16(rec + 4);
    const uint16_t res   = rd_u16(rec + 6);

    out->x_mm      = sign_magnitude(x_raw);
    out->y_mm      = (int16_t)((int32_t)y_raw - 0x8000);
    out->speed_cms = sign_magnitude(v_raw);
    out->res_mm    = res;
    out->active    = !(x_raw == 0 && y_raw == 0 && v_raw == 0);
}

void ld2450_parser_reset(ld2450_parser_t *p)
{
    p->state = 0;
    p->idx = 0;
    p->frames_ok = 0;
    p->frames_bad = 0;
    p->resyncs = 0;
    p->bytes_in = 0;
    memset(p->buf, 0, sizeof(p->buf));
}

static void emit(const ld2450_parser_t *p, ld2450_frame_cb_t cb, void *ctx,
                 uint64_t ts_ms)
{
    ld2450_frame_t f;
    uint8_t n = 0;

    memset(&f, 0, sizeof(f));
    for (int i = 0; i < LD2450_TARGETS; i++) {
        ld2450_decode_target(p->buf + i * LD2450_TARGET_LEN, &f.target[i]);
        if (f.target[i].active) {
            n++;
        }
    }
    f.n_targets = n;
    f.ts_ms = ts_ms;
    f.frames_ok = p->frames_ok;
    f.frames_bad = (uint16_t)(p->frames_bad & 0xFFFFu);
    if (cb) {
        cb(&f, ctx);
    }
}

void ld2450_parser_feed(ld2450_parser_t *p, const uint8_t *data, size_t len,
                        uint64_t ts_ms, ld2450_frame_cb_t cb, void *ctx)
{
    p->bytes_in += (uint32_t)len;

    for (size_t i = 0; i < len; i++) {
        const uint8_t b = data[i];

        switch (p->state) {
        case 0:                                   /* hunt for 0xAA */
            if (b == 0xAA) p->state = 1;
            break;
        case 1:                                   /* expect 0xFF */
            if (b == 0xFF)      p->state = 2;
            else if (b == 0xAA) p->state = 1;
            else                p->state = 0;
            break;
        case 2:                                   /* expect 0x03 */
            if (b == 0x03)      p->state = 3;
            else if (b == 0xAA) p->state = 1;
            else                p->state = 0;
            break;
        case 3:                                   /* expect 0x00 */
            if (b == 0x00) {
                p->state = 4;
                p->idx = 0;
            } else if (b == 0xAA) {
                p->state = 1;
            } else {
                p->state = 0;
            }
            break;
        case 4:                                   /* 24-byte payload */
            p->buf[p->idx++] = b;
            if (p->idx == LD2450_PAYLOAD_LEN) {
                p->state = 5;
            }
            break;
        case 5:                                   /* expect 0x55 */
            if (b == 0x55) {
                p->state = 6;
            } else {
                p->resyncs++;
                p->state = (b == 0xAA) ? 1 : 0;
            }
            break;
        case 6:                                   /* expect 0xCC */
            if (b == 0xCC) {
                p->frames_ok++;
                p->state = 0;
                emit(p, cb, ctx, ts_ms);
            } else {
                p->frames_bad++;
                p->resyncs++;
                p->state = (b == 0xAA) ? 1 : 0;
            }
            break;
        default:
            p->state = 0;
            break;
        }
    }
}
