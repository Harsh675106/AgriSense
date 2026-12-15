import { useEffect } from "react";
import { useMap } from "react-leaflet";

/**
 * Keeps a Leaflet map in sync with its container size.
 *
 * Leaflet only re-measures on window resize, so collapsing the sidebar (which changes the
 * map's width without resizing the window) left a grey strip without tiles. Render this
 * inside a <MapContainer>.
 */
const MapAutoResize: React.FC = () => {
  const map = useMap();

  useEffect(() => {
    if (typeof ResizeObserver === "undefined") return;
    let frame = 0;
    const observer = new ResizeObserver(() => {
      cancelAnimationFrame(frame);
      frame = requestAnimationFrame(() => map.invalidateSize());
    });
    observer.observe(map.getContainer());
    return () => {
      cancelAnimationFrame(frame);
      observer.disconnect();
    };
  }, [map]);

  return null;
};

export default MapAutoResize;
