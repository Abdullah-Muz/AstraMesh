/* The storm watch in the browser (DL-178): what build() in storm_watch.py does, from the same two
   NOAA feeds. Every constant comes from the Python code through `model`, and
   tests/unit/test_storm_watch.py runs both on the same inputs and compares them.
   Times are Unix seconds. A missing value is NaN here and null in the result. */
'use strict';

function stormState(model, protons, dstRecords, now) {
  const {step, horizon, limits, orbit: o, cutoff, igrf} = model;
  const rad = x => x * Math.PI / 180, deg = x => x * 180 / Math.PI;
  const unix = s => Math.floor(Date.parse(/(Z|[+-]\d\d:?\d\d)$/.test(s) ? s : s + 'Z') / 1000);
  const orNull = x => Number.isFinite(x) ? x : null;

  // Feeds: values in time order, each with the time from which it may be used
  function feed(rows, delay, maxAge) {
    const t = [...rows.keys()].sort((a, b) => a - b);
    if (!t.length || !t.every(Number.isFinite)) throw new Error('unreadable feed');
    const all = t.map(k => [k + delay, rows.get(k)]), good = all.filter(q => Number.isFinite(q[1]));
    let i = -1;
    return {all, at(s) {  // latest valid value; call with increasing times
      while (i + 1 < good.length && good[i + 1][0] <= s) i++;
      return i >= 0 && s - good[i][0] <= maxAge ? good[i][1] : NaN;
    }};
  }
  const flux10 = new Map(), dstRows = new Map();
  let satellite = 0;
  for (const r of protons) {
    if (r.energy !== '>=10 MeV') continue;
    flux10.set(unix(r.time_tag), Number.isFinite(r.flux) && r.flux >= 0 ? r.flux : NaN);
    satellite = Math.trunc(r.satellite);
  }
  for (const r of dstRecords) dstRows.set(unix(r.time_tag), Number.isFinite(r.dst) && r.dst > -2000 && r.dst < 1000 ? r.dst : NaN);
  const flux = feed(flux10, model.latency.flux, model.max_age.flux);
  const dst = feed(dstRows, model.latency.dst, model.max_age.dst);
  const t0 = Math.max(flux.all[0][0], dst.all[0][0]);
  const n = Math.floor((now - t0) / step) + 1;
  if (!(n >= 2)) throw new Error('no data before now');

  // Magnetic dipole and the region that storm protons reach
  function dipoleAxis(s) {
    const y = new Date(s * 1000).getUTCFullYear(), a = Date.UTC(y, 0, 1), b = Date.UTC(y + 1, 0, 1);
    const dy = y + (s * 1000 - a) / (b - a) - 2025;
    if (!(dy >= 0 && dy <= 5)) throw new Error('magnetic field model ends in 2030');
    const [g10, g11, h11] = igrf.nt.map((g, i) => g + dy * igrf.per_year[i]), m = Math.hypot(g10, g11, h11);
    return [-g11 / m, -h11 / m, -g10 / m];
  }
  function invariantLat(x, y, z, axis) {
    const r = Math.hypot(x, y, z), s = (x * axis[0] + y * axis[1] + z * axis[2]) / r;
    const c2 = Math.max(0, 1 - s * s) / (r / model.r_ref);
    return deg(Math.acos(Math.sqrt(Math.min(1, c2))));
  }
  function cutoffDeg(d) {
    const shift = Number.isFinite(d) ? Math.min(cutoff.slope * Math.max(-d, 0), cutoff.max_shift) : cutoff.max_shift;
    return Math.max(cutoff.quiet - shift, 0);
  }

  // Orbit: circular, J2 secular rates, mean sidereal time
  const a = model.r_earth + o.altitude_km * 1e3, inc = rad(o.inclination_deg), ci = Math.cos(inc), si = Math.sin(inc);
  const motion = Math.sqrt(model.gm / a ** 3), k = model.j2 * (model.r_earth / a) ** 2;
  const rate = motion * (1 + 0.75 * k * (8 * ci ** 2 - 2)), node = -1.5 * motion * k * ci;
  function position(s, j) {
    const e = s - model.epoch, u = rad(o.arg_latitude_deg) + rate * e - j * model.spacing_m / a;
    const lon = rad(o.raan_deg) + node * e - rad((280.46061837 + 360.98564736629 * ((s - 946728000) / 86400)) % 360);
    const c = Math.cos(lon), d = Math.sin(lon), x = Math.cos(u), y = Math.sin(u) * ci;
    return [a * (x * c - y * d), a * (x * d + y * c), a * Math.sin(u) * si];
  }

  // Inputs at every step
  const F = new Float64Array(n), G = new Float64Array(n), edge = new Float64Array(n);
  for (let i = 0; i < n; i++) {
    F[i] = flux.at(t0 + i * step);
    G[i] = dst.at(t0 + i * step);
    edge[i] = cutoffDeg(G[i]);
  }

  // Protection supervisor (src/astramesh/agents/supervisor.py) without battery, faults or peers
  const S = model.supervisor;
  function protect(risk, orbital) {
    let mode = 'NOMINAL', since = null, invalidSince = null;
    const out = [[t0, mode]];
    const go = (t, m) => { mode = m; since = null; out.push([t, m]); };
    const held = (ok, t, need) => {
      if (!ok) { since = null; return false; }
      if (since === null) since = t;
      return t - since >= need;
    };
    for (let i = 0; i < n; i++) {
      const t = t0 + i * step, r = risk[i], b = orbital(i), known = !Number.isNaN(r), invalid = !known || Number.isNaN(b);
      invalidSince = invalid ? invalidSince ?? t : null;
      const calm = known && r < S.release_ratio;
      if (mode === 'NOMINAL' && (r >= S.watch_ratio || b >= S.watch_ratio
          || (invalidSince !== null && t - invalidSince > S.invalid_to_watch))) go(t, 'STORM_WATCH');
      if (mode === 'STORM_WATCH') {
        if (r >= S.protect_ratio) go(t, 'PROTECTIVE');
        else if (held(!invalid && r < S.watch_release_ratio && b < S.watch_release_ratio, t, S.watch_release_dwell)) go(t, 'NOMINAL');
      } else if (mode === 'PROTECTIVE') {
        if (held(calm, t, S.release_dwell)) { go(t, 'RECOVERY'); since = t; }
      } else if (mode === 'RECOVERY') {
        if (r >= S.protect_ratio) go(t, 'PROTECTIVE');
        else if (held(calm, t, S.recovery_min_dwell)) go(t, 'NOMINAL');
      }
    }
    return out;
  }
  const axis = dipoleAxis(t0), W = horizon / step + 1, N = n + W - 1;
  const modes = limits.map((limit, j) => {
    const lat = new Float64Array(N), queue = new Int32Array(N), risk = new Float64Array(n);
    for (let i = 0; i < N; i++) lat[i] = invariantLat(...position(t0 + i * step, j), axis);
    let head = 0, tail = 0;  // indices ahead with decreasing latitude: the first is the maximum
    for (let i = N - 1; i >= 0; i--) {
      while (tail > head && lat[queue[tail - 1]] <= lat[i]) tail--;
      queue[tail++] = i;
      while (queue[head] >= i + W) head++;
      if (i < n) risk[i] = !Number.isNaN(F[i]) && lat[queue[head]] < edge[i] ? 0 : F[i] / limit;
    }
    return protect(risk, i => Math.max(-G[i], 0) / model.orbital_tolerance_nt);
  });

  // The map: edge of the region at the orbit's height, and the path over the next hour
  const nowAxis = dipoleAxis(now), nowCutoff = cutoffDeg(G[n - 1]);
  const boundary = sign => {
    const line = [];
    for (let lon = -180; lon <= 180; lon += 4) {
      const c = Math.cos(rad(lon)), d = Math.sin(rad(lon));
      let q = 900;
      const at = i => { const p = rad(i / 10); return invariantLat(a * Math.cos(p) * c, a * Math.cos(p) * d, sign * a * Math.sin(p), nowAxis); };
      while (q >= 0 && !(at(q) < nowCutoff)) q--;
      line.push([lon, sign * (q < 0 ? 0 : Math.min(q + 1, 900) / 10)]);
    }
    return line;
  };
  const track = [];
  for (let i = n - 1; i < N; i += 6) {
    const [x, y, z] = position(t0 + i * step, 0);
    track.push([deg(Math.atan2(y, x)), deg(Math.asin(z / Math.hypot(x, y, z)))]);
  }

  const seen = flux.all.filter(q => q[0] <= now), valid = seen.filter(q => Number.isFinite(q[1]));
  const peak = valid.length ? valid.reduce((m, q) => Math.max(m, q[1]), 0) : null;
  const iso = s => new Date(s * 1000).toISOString().replace('.000Z', 'Z');
  return {
    now: iso(now), source: `GOES-${satellite}`, replay: false,
    last_record: valid.length ? iso(valid[valid.length - 1][0] - model.latency.flux) : null,
    flux_now: orNull(F[n - 1]), dst_now: orNull(G[n - 1]), peak,
    candidate: peak !== null && peak >= model.candidate_pfu, limits, modes,
    flux: seen.map(q => [q[0] - model.latency.flux, orNull(q[1])]),
    track, zone: {north: boundary(1), south: boundary(-1)},
  };
}

if (typeof module !== 'undefined') module.exports = {stormState};
