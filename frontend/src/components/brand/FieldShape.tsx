import React, { useId, useMemo } from "react";

/**
 * Small, lightweight thumbnail of a field boundary (GeoJSON Polygon) drawn as SVG.
 * Used on cards instead of a full Leaflet map so lists stay fast.
 */
const FieldShape: React.FC<{ geometry: any; className?: string }> = ({ geometry, className }) => {
  const id = useId().replace(/:/g, "");

  const points = useMemo(() => {
    const ring: number[][] = geometry?.coordinates?.[0] ?? [];
    if (ring.length < 3) return null;
    const lons = ring.map((p) => p[0]);
    const lats = ring.map((p) => p[1]);
    const minX = Math.min(...lons);
    const maxX = Math.max(...lons);
    const minY = Math.min(...lats);
    const maxY = Math.max(...lats);
    // Correct for longitude shrinking with latitude so shapes keep their real proportions
    const kx = Math.cos(((minY + maxY) / 2) * (Math.PI / 180));
    const w = Math.max((maxX - minX) * kx, 1e-9);
    const h = Math.max(maxY - minY, 1e-9);
    const W = 160;
    const H = 100;
    const pad = 18;
    const scale = Math.min((W - pad * 2) / w, (H - pad * 2) / h);
    const ox = (W - w * scale) / 2;
    const oy = (H - h * scale) / 2;
    return ring
      .map(([lon, lat]) => `${(ox + (lon - minX) * kx * scale).toFixed(1)},${(oy + (maxY - lat) * scale).toFixed(1)}`)
      .join(" ");
  }, [geometry]);

  return (
    <svg className={className} viewBox="0 0 160 100" preserveAspectRatio="xMidYMid slice" aria-hidden="true">
      <defs>
        <pattern id={`${id}-grid`} width="16" height="16" patternUnits="userSpaceOnUse">
          <path d="M16 0H0V16" fill="none" stroke="#d3e6da" strokeWidth="0.8" />
        </pattern>
        <pattern id={`${id}-rows`} width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(-35)">
          <line x1="0" y1="0" x2="0" y2="6" stroke="#235347" strokeOpacity="0.35" strokeWidth="2" />
        </pattern>
      </defs>
      <rect width="160" height="100" fill="#eef6f0" />
      <rect width="160" height="100" fill={`url(#${id}-grid)`} />
      {points ? (
        <>
          <polygon points={points} fill="#c6e3cf" />
          <polygon points={points} fill={`url(#${id}-rows)`} />
          <polygon points={points} fill="none" stroke="#235347" strokeWidth="2" strokeLinejoin="round" />
        </>
      ) : (
        <circle cx="80" cy="50" r="6" fill="#235347" />
      )}
    </svg>
  );
};

export default FieldShape;
