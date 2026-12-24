// common/wind.glsl - how far the wind bends a point (ADR-047). The same in every pass that
// draws it, or a plant would leave its own shadow and depth. Include draw.glsl and frame.glsl first.
// world: the point; foot: the instance's own place; the higher over it, the further.
vec3 inTheWind(vec3 world, vec3 foot, uint material) {
    GpuMaterial mat = materials[material];
    if ((mat.flags.x & kMatSway) == 0u) {
        return world;
    }
    float high = max(world.y - foot.y, 0.0);
    float amount = uintBitsToFloat(mat.flags.w) * min(high * (0.6 + 0.4 * high), 60.0);
    float t = frame.lampShadows.y;
    // Gusts wander over the land; each plant answers a little later than its neighbour.
    float place = dot(foot.xz, vec2(0.131, 0.093));
    float gust = 0.55 + 0.45 * sin(t * 0.43 - place * 0.5) * sin(t * 0.27 + place * 0.23);
    float slow = sin(t * 1.35 - place * 2.0) * 0.7 + 0.45;
    float quick = sin(t * 4.1 + dot(world, vec3(1.7, 0.9, 2.3))) * 0.22;
    vec3 way = vec3(0.86, 0.0, 0.51);
    world += way * (amount * gust * (slow + quick));
    world.y -= amount * gust * abs(slow) * 0.18; // it bends, it does not stretch
    // Who walks through pushes the upper part aside and down; the foot stays. Nothing over
    // 2.2 m gives way: that is a tree.
    float reach = frame.walker.w;
    if (reach > 0.0 && abs(foot.y - frame.walker.y) < 1.8) {
        vec2 away = world.xz - frame.walker.xz;
        float d = length(away);
        if (d < reach) {
            float push = (1.0 - smoothstep(0.0, reach, d)) * smoothstep(0.02, 0.55, high) * (1.0 - smoothstep(1.6, 2.2, high));
            world.xz += away / max(d, 0.05) * (push * 0.7);
            world.y -= push * min(high, 1.2) * 0.35;
        }
    }
    return world;
}
