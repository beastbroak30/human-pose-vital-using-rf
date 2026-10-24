/*
 * RuView wire packets - byte-compatible with firmware/esp32-csi-node.
 *
 * Nothing bespoke here. The node emits three packet types that already exist in
 * upstream RuView, so the sensing server and our desktop app use one decoder:
 *
 *   0xC5110002  edge_vitals_pkt_t        32 B  (ADR-039)
 *   0xC5110003  edge_feature_pkt_t       48 B  (ADR-069)
 *   0xC5110004  edge_fused_vitals_pkt_t  48 B  (ADR-063 mmWave fusion)
 *
 * Field layouts are copied from firmware/esp32-csi-node/main/edge_processing.h
 * and must stay byte-identical.
 *
 * Mapping from the HLK-LD2450 (which has no heart/breath):
 *   vitals / fused : presence, occupancy, motion energy, nearest distance (cm)
 *   features[8]    : x1,y1, x2,y2, x3,y3 (mm), n_targets, mean |speed| (cm/s)
 */
#pragma once

#include <stddef.h>
#include <stdint.h>

#include "ld2450.h"

#define RV_MAGIC_CSI     0xC5110001u
#define RV_MAGIC_VITALS  0xC5110002u
#define RV_MAGIC_FEATURE 0xC5110003u
#define RV_MAGIC_FUSED   0xC5110004u

#define RV_VITALS_LEN    32u
#define RV_FEATURE_LEN   48u
#define RV_FUSED_LEN     48u

/* edge_vitals_pkt_t.flags */
#define RV_FLAG_PRESENCE   0x01u
#define RV_FLAG_FALL       0x02u
#define RV_FLAG_MOTION     0x04u
#define RV_FLAG_MMWAVE     0x08u   /* fused packet only */

/* mmwave_type_t from mmwave_sensor.h. Upstream has no LD2450 member; the
 * Hi-Link 24 GHz presence+distance type is the compatible value. */
#define RV_MMWAVE_TYPE_LD2410 2u

/* One-pass summary of a radar frame. The publisher computes it once and hands
 * it to all three builders, instead of every builder re-scanning the targets
 * (the old code did 9 loops + 9 sqrtf per frame). */
typedef struct {
    uint8_t n_targets;
    uint8_t flags;          /* RV_FLAG_PRESENCE | RV_FLAG_MOTION */
    float   mean_abs_speed; /* cm/s, 0 when idle */
    float   nearest_cm;     /* Euclidean distance to the closest target */
} rv_summary_t;

void rv_summarize(const ld2450_frame_t *f, rv_summary_t *out);

size_t rv_build_vitals(uint8_t out[RV_VITALS_LEN], uint8_t node_id,
                       const ld2450_frame_t *f, const rv_summary_t *s);

size_t rv_build_fused(uint8_t out[RV_FUSED_LEN], uint8_t node_id,
                      const ld2450_frame_t *f, const rv_summary_t *s);

size_t rv_build_features(uint8_t out[RV_FEATURE_LEN], uint8_t node_id,
                         const ld2450_frame_t *f, const rv_summary_t *s,
                         uint16_t seq, int64_t timestamp_us);
