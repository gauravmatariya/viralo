// A projected ribbon of celluloid. Each tile follows the same bent film surface.
export function filmArt() {
  const layers = [];
  const point = (t, v) => {
    const a = t * Math.PI * 2;
    const x = 8 + 379 * t + 44 * Math.sin(a * 1.12 - 1);
    const y = 132 - 96 * t + 38 * Math.sin(a * 1.23 - 0.65);
    const twist = a * 1.05 - 0.8;
    return [
      x + v * (26 * Math.cos(twist) + 12),
      y + v * (34 * Math.sin(twist) + 28),
    ];
  };
  const tile = (a, b, lo, hi, color) => {
    const polys = [point(a, lo), point(b, lo), point(b, hi), point(a, hi)]
      .map((p) => p.map((n) => n.toFixed(2)).join(","))
      .join(" ");
    return (
      '<polygon points="' +
      polys +
      '" fill="' +
      color +
      '" stroke="' +
      color +
      '" stroke-width=".44"/>'
    );
  };
  for (let i = 0; i < 260; i++) {
    const a = i / 260,
      b = (i + 1) / 260,
      phase = a * Math.PI * 2;
    const light =
      43 + 24 * Math.cos(phase * 1.75 - 1) + 5 * Math.sin(phase * 4);
    const edge = "hsl(" + (258 + 12 * a) + " 88% " + light + "%)";
    const frame = "hsl(" + (254 + 12 * a) + " 70% " + light * 0.64 + "%)";
    let s = tile(a, b, -1, 1, edge);
    if (i % 39 > 2) s += tile(a, b, -0.63, 0.63, frame);
    if (i % 10 < 5) {
      s += tile(a, b, -0.91, -0.75, "#261637");
      s += tile(a, b, 0.75, 0.91, "#261637");
    }
    s += tile(a, b, -1, -0.978, "#c8a4ff");
    s += tile(a, b, 0.965, 1, "#a482fa");
    layers.push(s);
  }
  return (
    '<svg aria-hidden="true" viewBox="-20 -45 450 260" fill="none"><g transform="rotate(-10 200 90)">' +
    layers.join("") +
    "</g></svg>"
  );
}
