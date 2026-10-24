/*
 * HLK-LD2450 streaming frame parser.
 *
 * Wire format (Hi-Link "LD2450 Serial Communication Protocol" V1.03, section 2.3):
 *
 *   AA FF 03 00 | target1 (8B) | target2 (8B) | target3 (8B) | 55 CC
 *
 *   256000 8N1, 10 frames/s, payload little-endian.
 *   Each target record: x int16, y int16, speed int16, distance-resolution u16.
 *
 *   Sign convention is NOT two's complement: bit 15 is a sign flag.
 *     x: bit15=1 -> positive, value = raw - 0x8000
 *        bit15=0 -> negative, value = -(int32)raw
 *     y: always positive, value = raw - 0x8000
 *     speed: bit15=1 -> positive, value = raw - 0x8000
 *            bit15=0 -> negative, value = -(int32)raw   (cm/s)
 *   An unused target slot is all-zero.
 */
#pragma once

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#define LD2450_FRAME_LEN    30
#define LD2450_TARGETS      3
#define LD2450_PAYLOAD_LEN  24
#define LD2450_TARGET_LEN   8

typedef struct {
    int16_t  x_mm;
    int16_t  y_mm;
    int16_t  speed_cms;
    uint16_t res_mm;
    bool     active;
} ld2450_target_t;

typedef struct {
    ld2450_target_t target[LD2450_TARGETS];
    uint8_t         n_targets;
    uint64_t        ts_ms;
    uint16_t        frames_bad;
    uint32_t        frames_ok;
} ld2450_frame_t;

typedef struct {
    uint8_t  state;                       /* 0..6 parser stage             */
    uint8_t  idx;                         /* payload byte index            */
    uint8_t  buf[LD2450_PAYLOAD_LEN];
    uint32_t frames_ok;
    uint32_t frames_bad;
    uint32_t resyncs;
    uint32_t bytes_in;
} ld2450_parser_t;

typedef void (*ld2450_frame_cb_t)(const ld2450_frame_t *frame, void *ctx);

void ld2450_parser_reset(ld2450_parser_t *p);
void ld2450_parser_feed(ld2450_parser_t *p, const uint8_t *data, size_t len,
                        uint64_t ts_ms, ld2450_frame_cb_t cb, void *ctx);
void ld2450_decode_target(const uint8_t *rec, ld2450_target_t *out);
