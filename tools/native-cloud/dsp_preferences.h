/* SPDX-License-Identifier: MIT
 * Save only the three requested bits. Active effects and HX votes are
 * decoder observations and must never survive a track or process restart. */
#ifndef ZX_CLOUD_DSP_PREFERENCES_H
#define ZX_CLOUD_DSP_PREFERENCES_H
#include "cloud_preference.h"
#define CLOUD_DSP_FILE "native-cloud-dsp"
static inline unsigned dsp_load_request(void){return cloud_load_digit(CLOUD_DSP_FILE);}
static inline bool dsp_save_request(unsigned mask){return cloud_save_digit(CLOUD_DSP_FILE,mask);}
#endif
