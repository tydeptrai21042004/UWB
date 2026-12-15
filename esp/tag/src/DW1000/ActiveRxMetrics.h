#pragma once
#include <stdint.h>
#include <math.h>
// Same DW1000 power formulas as the individual driver getters, using one snapshot.
namespace active_rx {
inline uint16_t u16(const uint8_t* b) { return uint16_t(b[0]) | (uint16_t(b[1]) << 8); }
inline float power(float numerator, uint16_t n, bool prf16) {
    if (!n || !(numerator > 0)) return NAN;
    float v = 10.0 * log10(numerator / (float(n)*float(n))) - (prf16 ? 113.77f : 121.74f);
    if (v > -88) v += (v+88)*(prf16 ? 2.3334f : 1.1667f);
    return v;
}
inline void decode(const uint8_t* q, const uint8_t* frame, const uint8_t* fp1, bool prf16, float& rx, float& fp, float& quality) {
    uint16_t n = (uint16_t(frame[2]) >> 4) | (uint16_t(frame[3]) << 4);
    float noise=u16(q), f1=u16(fp1), f2=u16(q+2), f3=u16(q+4), c=u16(q+6);
    rx=power(c*131072.0f,n,prf16);
    fp=power(f1*f1+f2*f2+f3*f3,n,prf16);
    quality=noise>0 ? f2/noise : NAN;
}
}
