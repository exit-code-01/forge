// common/haze.glsl - how much haze lies between the camera and a point (optical depth). The even
// haze of the place, and the mist on its ground, which thins out with height: that integral along
// a straight line has a closed form. Include frame.glsl first.
float hazeBetween(vec3 eye, vec3 to, float dist) {
    float depth = frame.fogColor.a * dist;
    if (frame.counts.z > 0.0) {
        float thin = frame.counts.w;
        float start = frame.counts.z * exp(-clamp((eye.y - frame.lampShadows.z) * thin, -3.0, 30.0));
        float climb = (to.y - eye.y) * thin;
        float share = abs(climb) > 1e-3 ? (1.0 - exp(-clamp(climb, -20.0, 60.0))) / climb : 1.0 - 0.5 * climb;
        depth += min(start * share * dist, 60.0);
    }
    return depth;
}
