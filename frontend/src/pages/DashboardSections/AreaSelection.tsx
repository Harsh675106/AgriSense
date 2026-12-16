import React, { useState, useEffect, useRef } from "react";
import { useNavigate } from "react-router-dom";
import {
    MapContainer,
    TileLayer,
    Marker,
    Popup,
    useMap,
    Polygon as LeafletPolygon,
    GeoJSON
} from "react-leaflet";
import L from "leaflet";
import "@geoman-io/leaflet-geoman-free";
import "leaflet/dist/leaflet.css";
import "@geoman-io/leaflet-geoman-free/dist/leaflet-geoman.css";

import {
    Search,
    Navigation,
    AlertTriangle,
    Info,
    Trash2,
    Globe,
    Map as MapIcon,
    CheckCircle,
    MapPin,
    Loader2
} from "lucide-react";

import ApiService from "../../services/api";
import { canopyColor, relativeMoistureColor } from "../../utils/mapClasses";
import MapAutoResize from "../../components/Dashboard/MapAutoResize";
import { useFieldContext } from "../../layouts/DashboardLayout";
import "../Dashboard.css";

// Fix Leaflet marker icon issues in React
// @ts-ignore
delete L.Icon.Default.prototype._getIconUrl;
L.Icon.Default.mergeOptions({
    iconRetinaUrl: "https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.7.1/images/marker-icon-2x.png",
    iconUrl: "https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.7.1/images/marker-icon.png",
    shadowUrl: "https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.7.1/images/marker-shadow.png",
});

const DEFAULT_CENTER: [number, number] = [30.9010, 75.8573]; // Ludhiana
const DEFAULT_ZOOM = 15;
const FIELD_PADDING: L.PointExpression = [50, 50];

// Satellite tiles exist up to z18 for most of Punjab; zooming past that upscales
// z18 instead of requesting tiles that don't exist.
const TILE_PERF_PROPS = { maxNativeZoom: 18, maxZoom: 20, updateWhenZooming: false } as const;

// Moves the map when search, GPS or a selected field changes the target.
// It jumps instead of flying: an animated flyTo downloads satellite tiles for every
// zoom level it passes through, which is what made the map slow.
const MapController: React.FC<{
    center: [number, number] | null;
    bounds: L.LatLngBoundsExpression | null;
}> = ({ center, bounds }) => {
    const map = useMap();
    const isFirstRun = useRef(true);

    useEffect(() => {
        // The MapContainer already opened at the right view; don't move it again on mount
        if (isFirstRun.current) {
            isFirstRun.current = false;
            return;
        }
        if (bounds) {
            map.fitBounds(bounds, { padding: FIELD_PADDING, maxZoom: 16, animate: false });
        } else if (center) {
            map.setView(center, Math.max(map.getZoom(), DEFAULT_ZOOM), { animate: false });
        }
    }, [center, bounds, map]);

    return null;
};

// Component to inject Geoman Controls and hook events
interface GeomanProps {
    onPolygonCreated: (coords: number[][][]) => void;
    onPolygonEdited: (coords: number[][][]) => void;
    onPolygonRemoved: () => void;
}

const GeomanControls: React.FC<GeomanProps> = ({
    onPolygonCreated,
    onPolygonEdited,
    onPolygonRemoved
}) => {
    const map = useMap();
    const createdLayerRef = useRef<L.Layer | null>(null);
    // The parent passes new handler functions on every render. Reading them through a ref
    // lets the effect below run once per map instead of removing and re-adding the draw
    // controls (and the pm:create listener) after every state change.
    const handlersRef = useRef({ onPolygonCreated, onPolygonEdited, onPolygonRemoved });
    useEffect(() => {
        handlersRef.current = { onPolygonCreated, onPolygonEdited, onPolygonRemoved };
    });

    useEffect(() => {
        if (!map) return;

        // Initialize Geoman Controls
        map.pm.addControls({
            position: "topright",
            drawMarker: false,
            drawCircleMarker: false,
            drawPolyline: false,
            drawRectangle: false,
            drawCircle: false,
            drawText: false,
            cutPolygon: false,
            dragMode: false,
            drawPolygon: true,
            editMode: true,
            removalMode: true,
            rotateMode: false,
            oneBlock: true
        });

        // Custom Green Styling for Drew Polygons
        map.pm.setPathOptions({
            color: "#16803d",
            fillColor: "#22c55e",
            fillOpacity: 0.3,
            weight: 3
        });

        // Hook Create Event
        map.on("pm:create", (e: any) => {
            const layer = e.layer;
            createdLayerRef.current = layer;

            const geojson = layer.toGeoJSON();
            const coords = geojson.geometry.coordinates; // [[[lng, lat], ...]]

            handlersRef.current.onPolygonCreated(coords);

            // Listen to edits on this layer
            layer.on("pm:edit", (evt: any) => {
                const updatedGeojson = evt.layer.toGeoJSON();
                handlersRef.current.onPolygonEdited(updatedGeojson.geometry.coordinates);
            });

            // Listen to removal
            layer.on("pm:remove", () => {
                createdLayerRef.current = null;
                handlersRef.current.onPolygonRemoved();
            });
        });

        return () => {
            map.off("pm:create");
            map.pm.removeControls();
        };
    }, [map]);

    return null;
};

const AreaSelection: React.FC = () => {
    const navigate = useNavigate();
    const {
        setActiveFieldId,
        selectedFieldData,
        setSelectedFieldData,
        areaUnit,
        mapOverlayMode,
        cropGrid,
        moistureGrid
    } = useFieldContext();

    // Open the map straight at its final view (the saved field, or Ludhiana), so it
    // doesn't first download tiles for one place and then jump somewhere else.
    const [initialView] = useState<{ bounds?: L.LatLngBounds; center: [number, number] }>(() => {
        const ring: number[][] | undefined = selectedFieldData?.geometry?.coordinates?.[0];
        if (ring && ring.length > 2) {
            return {
                bounds: L.latLngBounds(ring.map((pt) => [pt[1], pt[0]] as [number, number])),
                center: [selectedFieldData.latitude, selectedFieldData.longitude],
            };
        }
        return { center: DEFAULT_CENTER };
    });

    // Map settings
    const [mapCenter, setMapCenter] = useState<[number, number]>(initialView.center);
    const [mapBounds, setMapBounds] = useState<L.LatLngBoundsExpression | null>(null);
    const [isSatellite, setIsSatellite] = useState<boolean>(true); // True = Satellite Imagery default

    // Search states
    const [searchQuery, setSearchQuery] = useState("");
    const [searchResults, setSearchResults] = useState<any[]>([]);
    const [isSearching, setIsSearching] = useState(false);
    const [searchError, setSearchError] = useState<string | null>(null);

    const [gpsLocation, setGpsLocation] = useState<[number, number] | null>(null);
    const [isLocating, setIsLocating] = useState(false);
    const [gpsError, setGpsError] = useState<string | null>(null);

    // Validation/API Response State
    const [validationData, setValidationData] = useState<any | null>(null);
    const [isValidating, setIsValidating] = useState(false);
    const [validationError, setValidationError] = useState<string | null>(null);

    // AI Field Verification Middleware State
    const [isVerifyingAI, setIsVerifyingAI] = useState(false);
    const [aiRejectionData, setAiRejectionData] = useState<{
        land_type: string;
        user_friendly_category?: string;
        reason: string;
        confidence: number;
        visual_features_observed?: string[];
        all_possibilities?: Record<string, number>;
    } | null>(null);
    const [aiErrorData, setAiErrorData] = useState<string | null>(null);

    // Confirmation/Registration State
    const [isSaving, setIsSaving] = useState(false);
    const [saveSuccessMsg, setSaveSuccessMsg] = useState<string | null>(null);
    const [registeredFieldId, setRegisteredFieldId] = useState<string | null>(null);

    const mapRef = useRef<any>(null);
    // Incremented per validation request so a slower, older response can't overwrite a newer one.
    const validationSeqRef = useRef(0);

    // If a field was selected from History context, center map and display it
    useEffect(() => {
        if (selectedFieldData) {
            // It is already saved: mark it confirmed so "Confirm Field" can't register a duplicate.
            setRegisteredFieldId(selectedFieldData.field_id ?? null);
            setValidationData({
                valid: true,
                geometry_valid: true,
                area_valid: true,
                area_m2: selectedFieldData.area_m2,
                area_hectares: selectedFieldData.area_hectares,
                area_acres: selectedFieldData.area_acres,
                perimeter_m: selectedFieldData.perimeter_m,
                centroid: {
                    latitude: selectedFieldData.latitude,
                    longitude: selectedFieldData.longitude
                },
                location: {
                    village: selectedFieldData.village,
                    district: selectedFieldData.district,
                    state: selectedFieldData.state,
                    country: selectedFieldData.country,
                    postal_code: selectedFieldData.postal_code
                },
                geometry: selectedFieldData.geometry,
                message: "Field fetched from history database."
            });

            // Center map on centroid
            setMapCenter([selectedFieldData.latitude, selectedFieldData.longitude]);

            // Calculate Bounds to fit
            const outerRing = selectedFieldData.geometry.coordinates[0];
            const latLngs = outerRing.map((pt: number[]) => [pt[1], pt[0]] as [number, number]);
            const bounds = L.latLngBounds(latLngs);
            setMapBounds(bounds);
        }
    }, [selectedFieldData]);

    // Geolocation API handler
    const handleUseMyLocation = () => {
        if (!navigator.geolocation) {
            setGpsError("This browser can't share your location. Search for your village instead.");
            return;
        }

        setGpsError(null);
        setIsLocating(true);

        const onSuccess = (position: GeolocationPosition) => {
            const { latitude, longitude } = position.coords;
            const coords: [number, number] = [latitude, longitude];
            setGpsLocation(coords);
            setMapCenter(coords);
            // Clean bounds so it flies to center
            setMapBounds(null);
            setIsLocating(false);
        };

        const onFinalError = (error: GeolocationPositionError) => {
            setIsLocating(false);
            if (error.code === error.PERMISSION_DENIED) {
                setGpsError("Location access is blocked for this site. Allow it from the icon at the left of the address bar, then try again.");
            } else if (error.code === error.TIMEOUT) {
                setGpsError("Finding your location took too long. Try again, or search for your village instead.");
            } else {
                setGpsError("Your device couldn't find its location. On a Mac, turn on Location Services for your browser in System Settings → Privacy & Security → Location Services. Or search for your village instead.");
            }
        };

        // Try precise GPS first. Laptops have no GPS chip, so if that fails or is slow,
        // fall back to Wi-Fi/network location, which is what most computers can provide.
        navigator.geolocation.getCurrentPosition(
            onSuccess,
            (error) => {
                if (error.code === error.PERMISSION_DENIED) {
                    onFinalError(error);
                    return;
                }
                navigator.geolocation.getCurrentPosition(onSuccess, onFinalError, {
                    enableHighAccuracy: false,
                    timeout: 15000,
                    maximumAge: 5 * 60 * 1000,
                });
            },
            { enableHighAccuracy: true, timeout: 7000, maximumAge: 60 * 1000 }
        );
    };

    // Location search using OpenStreetMap Nominatim Search API
    const handleSearch = async (e: React.FormEvent) => {
        e.preventDefault();
        if (!searchQuery.trim()) return;

        setIsSearching(true);
        setSearchError(null);
        setSearchResults([]);

        const url = `https://nominatim.openstreetmap.org/search?q=${encodeURIComponent(searchQuery)}&format=json&limit=5&addressdetails=1`;
        try {
            const res = await fetch(url, {
                headers: { "User-Agent": "AgriSense-Advisor/1.0" }
            });
            if (res.ok) {
                const data = await res.json();
                if (data.length === 0) {
                    setSearchError("No locations found. Try entering a village, town, or district name.");
                } else {
                    setSearchResults(data);
                }
            } else {
                setSearchError("Search API failed. Please try again.");
            }
        } catch {
            setSearchError("Unable to reach search service. Check internet connection.");
        } finally {
            setIsSearching(false);
        }
    };

    const handleSelectSearchResult = (res: any) => {
        const lat = parseFloat(res.lat);
        const lon = parseFloat(res.lon);
        setMapCenter([lat, lon]);
        setMapBounds(null);
        setSearchResults([]);
        setSearchQuery(res.display_name);
    };

    // Geometry Validation Endpoint triggers
    const triggerGeometryValidation = async (coords: number[][][]) => {
        const seq = ++validationSeqRef.current;
        setIsValidating(true);
        setValidationError(null);
        setSaveSuccessMsg(null);
        setRegisteredFieldId(null);

        const geometry = {
            type: "Polygon",
            coordinates: coords
        };

        try {
            const result = await ApiService.validateField(geometry);
            if (seq !== validationSeqRef.current) return;
            setValidationData(result);
            if (!result.valid) {
                setValidationError(result.message);
            }
        } catch (err: any) {
            if (seq !== validationSeqRef.current) return;
            setValidationError(err.message || "Failed to validate field boundary with backend service.");
        } finally {
            if (seq === validationSeqRef.current) {
                setIsValidating(false);
            }
        }
    };

    // Layer Drawing Callback triggers
    const onPolygonCreated = (coords: number[][][]) => {
        triggerGeometryValidation(coords);
    };

    const onPolygonEdited = (coords: number[][][]) => {
        triggerGeometryValidation(coords);
    };

    const onPolygonRemoved = () => {
        validationSeqRef.current++; // drop any validation still in flight for the removed shape
        setIsValidating(false);
        setValidationData(null);
        setValidationError(null);
        setSaveSuccessMsg(null);
        setRegisteredFieldId(null);
        setActiveFieldId(null);
        setAiRejectionData(null);
        setAiErrorData(null);
    };

    // Reset drawing layers on map
    const handleRedraw = () => {
        if (mapRef.current) {
            const map = mapRef.current;
            // Clear only the polygons drawn with Geoman. React-managed layers (GPS marker,
            // saved field outline, overlays) are removed through state instead.
            map.pm.getGeomanDrawLayers().forEach((layer: L.Layer) => map.removeLayer(layer));
        }
        setSelectedFieldData(null);
        onPolygonRemoved();
    };

    // Save the Field (Confirm Field) with AI Field Verification Middleware
    const handleConfirmField = async () => {
        if (!validationData || !validationData.valid || !validationData.geometry) return;

        setIsVerifyingAI(true);
        setAiRejectionData(null);
        setAiErrorData(null);
        setValidationError(null);
        setSaveSuccessMsg(null);

        try {
            // Step 1: AI Field Verification Middleware
            const aiResult = await ApiService.verifyFieldAI(validationData.geometry);

            if (!aiResult.is_field) {
                setAiRejectionData({
                    land_type: aiResult.land_type,
                    user_friendly_category: aiResult.user_friendly_category,
                    reason: aiResult.reason,
                    confidence: aiResult.confidence,
                    visual_features_observed: aiResult.visual_features_observed,
                    all_possibilities: aiResult.all_possibilities
                });
                setIsVerifyingAI(false);
                return;
            }

            // Step 2: Valid agricultural field -> Proceed to save and navigate to Phase 2
            setIsSaving(true);
            const fieldPayload = {
                geometry: validationData.geometry,
                location: validationData.location
            };

            const savedField = await ApiService.createField(fieldPayload.geometry, fieldPayload.location);

            setSaveSuccessMsg("Field successfully registered.");
            setRegisteredFieldId(savedField.field_id);
            setActiveFieldId(savedField.field_id);
            setSelectedFieldData(savedField);
            sessionStorage.setItem("agrisense_stage_direction", "forward");
            navigate("/crop-analysis");
        } catch (err: any) {
            const errorMsg = err.message || "Failed to verify or register field. Please retry.";
            setValidationError(errorMsg);
            setAiErrorData(errorMsg);
        } finally {
            setIsVerifyingAI(false);
            setIsSaving(false);
        }
    };

    const formatArea = (ha: number, ac: number) => {
        if (areaUnit === "acres") {
            return `${ac.toFixed(2)} ac`;
        }
        return `${ha.toFixed(2)} ha`;
    };

    return (
        <div className="dashboard-grid-container">

            {/* Title Banner */}
            <div className="dashboard-section-header select-area-header">
                <h1 className="dashboard-section-title select-area-title">
                    <MapPin size={32} />
                    <span>Select your field</span>
                </h1>
                <p className="dashboard-section-subtitle select-area-subtitle">
                    Search a village, use GPS, or draw the boundary with the map tools on the right.
                </p>
            </div>

            {/* SUCCESS / ERROR ALERTS */}
            {validationError && (
                <div className="alert-container alert-danger" style={{ marginBottom: 0 }}>
                    <AlertTriangle size={18} style={{ flexShrink: 0 }} />
                    <div>
                        <strong>Validation Alert: </strong>
                        <span>{validationError}</span>
                    </div>
                </div>
            )}

            {saveSuccessMsg && (
                <div className="alert-container alert-success" style={{ marginBottom: 0 }}>
                    <CheckCircle size={18} style={{ flexShrink: 0 }} />
                    <div>
                        <strong>Success: </strong> {saveSuccessMsg}{" "}
                        {registeredFieldId && (
                            <span>
                                Registered Field ID: <strong>{registeredFieldId}</strong>. Ready for satellite analysis.
                            </span>
                        )}
                    </div>
                </div>
            )}

            {/* DASHBOARD INPUT BLOCK: THREE COLUMNS */}
            <div className="dashboard-three-columns">

                {/* COLUMN 1: FIELD SEARCH & LOCATION SELECTION PANEL */}
                <div className="field-search-panel">
                    <div>
                        <h3 className="field-search-title">Find location</h3>
                        <p className="field-search-subtitle">
                            Search a place or use your GPS position
                        </p>
                    </div>

                    {/* Search Box */}
                    <form className="search-form" onSubmit={handleSearch}>
                        <input
                            type="text"
                            placeholder="Search location, village, city..."
                            value={searchQuery}
                            onChange={(e) => setSearchQuery(e.target.value)}
                            disabled={isSearching}
                        />
                        <button
                            type="submit"
                            disabled={isSearching}
                        >
                            <Search size={16} />
                        </button>
                    </form>

                    {/* Search dropdown results */}
                    {searchResults.length > 0 && (
                        <div className="search-results-dropdown">
                            {searchResults.map((res, i) => (
                                <div
                                    key={i}
                                    onClick={() => handleSelectSearchResult(res)}
                                    className="search-result-row"
                                >
                                    {res.display_name}
                                </div>
                            ))}
                        </div>
                    )}

                    {searchError && (
                        <span style={{ fontSize: "11px", color: "var(--color-danger)" }}>{searchError}</span>
                    )}

                    {/* GPS Button */}
                    <button
                        onClick={handleUseMyLocation}
                        className="gps-btn"
                        disabled={isLocating}
                    >
                        {isLocating ? <Loader2 size={14} className="animate-spin" /> : <Navigation size={14} />}
                        <span>{isLocating ? "Finding your location…" : "Use My Location (GPS)"}</span>
                    </button>

                    {gpsError && (
                        <span role="alert" style={{ fontSize: "12px", lineHeight: 1.45, color: "var(--color-danger)" }}>{gpsError}</span>
                    )}

                    <hr style={{ border: 0, borderTop: "1px solid var(--border-color)" }} />

                    {/* Selected Address Display */}
                    <div className="location-display">
                        <h4 className="location-label">
                            Selected Location
                        </h4>

                        <div className="location-info-container">
                            <div className="location-info-row">
                                <span className="location-info-label">Village:</span>
                                <span className="location-info-value">
                                    {validationData?.location?.village || selectedFieldData?.village || "—"}
                                </span>
                            </div>
                            <div className="location-info-row">
                                <span className="location-info-label">District:</span>
                                <span className="location-info-value">
                                    {validationData?.location?.district || selectedFieldData?.district || "—"}
                                </span>
                            </div>
                            <div className="location-info-row">
                                <span className="location-info-label">State:</span>
                                <span className="location-info-value">
                                    {validationData?.location?.state || selectedFieldData?.state || "—"}
                                </span>
                            </div>
                            <div className="location-info-row">
                                <span className="location-info-label">Area:</span>
                                <span className="location-area-value">
                                    {validationData?.area_hectares ? formatArea(validationData.area_hectares, validationData.area_acres) : "—"}
                                </span>
                            </div>
                        </div>
                    </div>

                    {/* Confirm field submission button */}
                    <button
                        onClick={handleConfirmField}
                        disabled={!validationData?.valid || isValidating || isSaving || isVerifyingAI || !!registeredFieldId}
                        className="confirm-field-btn"
                    >
                        {isVerifyingAI ? "Verifying Field with AI..." : isSaving ? "Registering Field..." : registeredFieldId ? "Field Confirmed ✓" : "Confirm Field"}
                    </button>
                </div>

                {/* COLUMN 2: INTERACTIVE LEAFLET MAP */}
                <div className="map-container">
                    <div className="map-wrapper">
                        <MapContainer
                            // react-leaflet ignores `bounds` when center+zoom are given, so pass one or the other
                            {...(initialView.bounds
                                ? { bounds: initialView.bounds, boundsOptions: { padding: FIELD_PADDING, maxZoom: 16 } }
                                : { center: initialView.center, zoom: DEFAULT_ZOOM })}
                            maxZoom={20}
                            className="map-leaflet"
                            ref={(ref) => { if (ref) mapRef.current = ref; }}
                        >
                            {/* Tile Switcher (Satellite vs Standard Vector) */}
                            {isSatellite ? (
                                <TileLayer
                                    attribution="Esri, DigitalGlobe, GeoEye, Earthstar Geographics, CNES/Airbus DS, USDA, USGS, AeroGRID, IGN, and the GIS User Community"
                                    url="https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}"
                                    {...TILE_PERF_PROPS}
                                />
                            ) : (
                                <TileLayer
                                    attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
                                    url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
                                    maxZoom={19}
                                    updateWhenZooming={false}
                                />
                            )}

                            {/* GPS Point Marker */}
                            {gpsLocation && (
                                <Marker position={gpsLocation}>
                                    <Popup>Your current location</Popup>
                                </Marker>
                            )}

                            <MapAutoResize />

                            {/* Center Controller helper */}
                            <MapController
                                center={mapCenter}
                                bounds={mapBounds}
                            />

                            {/* Geoman Drawing Controls */}
                            <GeomanControls
                                onPolygonCreated={onPolygonCreated}
                                onPolygonEdited={onPolygonEdited}
                                onPolygonRemoved={onPolygonRemoved}
                            />

                            {/* Draw Existing Field Geometry from History */}
                            {selectedFieldData && (
                                <LeafletPolygon
                                    positions={selectedFieldData.geometry.coordinates[0].map((pt: number[]) => [pt[1], pt[0]])}
                                    pathOptions={{ color: "#16803d", fillColor: "#22c55e", fillOpacity: 0.35, weight: 3 }}
                                />
                            )}

                            {/* Crop Overlay Grid */}
                            {mapOverlayMode === "crop" && cropGrid && (
                                <GeoJSON
                                    key={`crop-grid-${cropGrid.features?.length}`}
                                    data={cropGrid}
                                    style={(feature: any) => {
                                        const fillColor = canopyColor(feature?.properties?.class);
                                        return {
                                            color: fillColor,
                                            fillColor,
                                            fillOpacity: 0.85,
                                            weight: 1
                                        };
                                    }}
                                    pointToLayer={(feature: any, latlng: L.LatLng) => {
                                        const fillColor = canopyColor(feature?.properties?.class);
                                        
                                        return L.circle(latlng, {
                                            radius: 5,
                                            color: fillColor,
                                            fillColor: fillColor,
                                            fillOpacity: 0.85,
                                            weight: 1
                                        });
                                    }}
                                />
                            )}

                            {/* Moisture Overlay Grid */}
                            {mapOverlayMode === "moisture" && moistureGrid && (
                                <GeoJSON
                                    key={`moisture-grid-${moistureGrid.features?.length}`}
                                    data={moistureGrid}
                                    style={(feature: any) => {
                                        const fillColor = relativeMoistureColor(feature?.properties?.relative_class);
                                        return {
                                            color: fillColor,
                                            fillColor,
                                            fillOpacity: 0.85,
                                            weight: 1
                                        };
                                    }}
                                    pointToLayer={(feature: any, latlng: L.LatLng) => {
                                        const fillColor = relativeMoistureColor(feature?.properties?.relative_class);
                                        
                                        return L.circle(latlng, {
                                            radius: 5,
                                            color: fillColor,
                                            fillColor: fillColor,
                                            fillOpacity: 0.85,
                                            weight: 1
                                        });
                                    }}
                                />
                            )}
                        </MapContainer>

                        {/* Map Layer Switcher Button floating top-left */}
                        <div style={{ position: "absolute", top: "12px", left: "50px", zIndex: 10 }}>
                            <button
                                onClick={() => setIsSatellite(!isSatellite)}
                                className="layer-toggle-btn"
                            >
                                {isSatellite ? <Globe size={14} /> : <MapIcon size={14} />}
                                <span>{isSatellite ? "Switch to Map" : "Switch to Satellite"}</span>
                            </button>
                        </div>

                        {/* Bottom Info Status Overlay (Area & Perimeter & Redraw) */}
                        <div className="map-bottom-bar">
                            <div className="map-status-text">
                                {validationData ? (
                                    <span>
                                        Area: <strong className="map-stats-strong">{formatArea(validationData.area_hectares, validationData.area_acres)}</strong>
                                        <span className="map-stat-separator">|</span>
                                        Perimeter: <strong className="map-stats-strong">{(validationData.perimeter_m / 1000).toFixed(2)} km</strong>
                                    </span>
                                ) : (
                                    <span className="map-status-muted">Sketch a polygon on map to calculate metrics</span>
                                )}
                            </div>

                            <div className="map-actions">
                                <button
                                    onClick={handleRedraw}
                                    className="redraw-btn"
                                >
                                    <Trash2 size={12} />
                                    <span>Redraw</span>
                                </button>
                            </div>
                        </div>
                    </div>
                </div>

                {/* COLUMN 3: FIELD DETAILS & VALIDATION SUMMARY CARD */}
                <div className="field-details-panel">
                    {/* Header Details */}
                    <div>
                        <h3 className="field-details-title">Field details</h3>
                        <p className="field-details-subtitle">
                            Calculated from the boundary you draw
                        </p>
                    </div>

                    {/* Latitude & Longitude Details */}
                    <div className="coordinates-grid">
                        <div className="coordinate-card">
                            <div className="coordinate-label">
                                <MapPin size={12} color="var(--primary-green)" />
                                <span>Latitude</span>
                            </div>
                            <span className="coordinate-value">
                                {validationData?.centroid?.latitude ? `${validationData.centroid.latitude.toFixed(5)}° N` : "—"}
                            </span>
                        </div>

                        <div className="coordinate-card">
                            <div className="coordinate-label">
                                <MapPin size={12} color="var(--primary-green)" />
                                <span>Longitude</span>
                            </div>
                            <span className="coordinate-value">
                                {validationData?.centroid?.longitude ? `${validationData.centroid.longitude.toFixed(5)}° E` : "—"}
                            </span>
                        </div>
                    </div>

                    <div className="area-perimeter-grid">
                        <div className="metric-card">
                            <span className="metric-label">Area (Hectares)</span>
                            <span className="metric-value metric-value-green">
                                {validationData?.area_hectares ? `${validationData.area_hectares.toFixed(2)} ha` : "—"}
                            </span>
                        </div>

                        <div className="metric-card">
                            <span className="metric-label">Perimeter</span>
                            <span className="metric-value">
                                {validationData?.perimeter_m ? `${(validationData.perimeter_m / 1000).toFixed(2)} km` : "—"}
                            </span>
                        </div>
                    </div>

                    <hr style={{ border: 0, borderTop: "1px solid var(--border-color)" }} />

                    {/* Validation Summary checklist */}
                    <div className="validation-checklist">
                        <h4 className="checklist-title">
                            Field Validation Checklist
                        </h4>

                        <div className="checklist-items">
                            {/* Checkbox item: Boundary valid */}
                            <div className="checklist-item">
                                <div className={validationData?.geometry_valid ? "checklist-item-valid" : ""}>
                                    <CheckCircle size={16} fill={validationData?.geometry_valid ? "#d1fae5" : "transparent"} />
                                </div>
                                <span className={validationData?.geometry_valid ? "checklist-item-text" : "checklist-item-text-pending"}>Boundary Valid</span>
                            </div>

                            {/* Checkbox item: Coordinates valid */}
                            <div className="checklist-item">
                                <div className={validationData?.geometry_valid ? "checklist-item-valid" : ""}>
                                    <CheckCircle size={16} fill={validationData?.geometry_valid ? "#d1fae5" : "transparent"} />
                                </div>
                                <span className={validationData?.geometry_valid ? "checklist-item-text" : "checklist-item-text-pending"}>Coordinates Valid</span>
                            </div>

                            {/* Checkbox item: Geometry valid */}
                            <div className="checklist-item">
                                <div className={validationData?.geometry_valid ? "checklist-item-valid" : ""}>
                                    <CheckCircle size={16} fill={validationData?.geometry_valid ? "#d1fae5" : "transparent"} />
                                </div>
                                <span className={validationData?.geometry_valid ? "checklist-item-text" : "checklist-item-text-pending"}>Geometry Valid</span>
                            </div>

                            {/* Checkbox item: Area calculated */}
                            <div className="checklist-item">
                                <div className={validationData?.area_valid ? "checklist-item-valid" : ""}>
                                    <CheckCircle size={16} fill={validationData?.area_valid ? "#d1fae5" : "transparent"} />
                                </div>
                                <span className={validationData?.area_valid ? "checklist-item-text" : "checklist-item-text-pending"}>Area Calculated</span>
                            </div>

                            {/* Checkbox item: Location identified */}
                            <div className="checklist-item">
                                <div className={validationData?.location?.country ? "checklist-item-valid" : ""}>
                                    <CheckCircle size={16} fill={validationData?.location?.country ? "#d1fae5" : "transparent"} />
                                </div>
                                <span className={validationData?.location?.country ? "checklist-item-text" : "checklist-item-text-pending"}>Location Identified</span>
                            </div>
                        </div>

                        {/* Validation Badge */}
                        <div className={`field-status ${validationData?.valid ? "field-status--ready" : ""}`}>
                            <Info size={14} />
                            <span>{isValidating ? "Validating field boundary…" : validationData?.valid ? "Ready for analysis" : "Draw a boundary to validate"}</span>
                        </div>
                    </div>
                </div>

            </div>

            {/* AI Field Verification Rejection Modal */}
            {aiRejectionData && (
                <div className="ai-verification-backdrop" onClick={() => setAiRejectionData(null)}>
                    <div className="ai-verification-modal" onClick={(e) => e.stopPropagation()}>
                        <div className="ai-modal-icon-wrapper">
                            <AlertTriangle size={32} />
                        </div>

                        <h3 className="ai-modal-title">Selected Region Is Not a Field</h3>

                        <p className="ai-modal-desc">
                            The selected boundary does not appear to be an agricultural field. Please select a valid cultivated farmland area.
                        </p>

                        {aiRejectionData.user_friendly_category && (
                            <div className="ai-detected-pill">
                                <strong>Detected:</strong>
                                <span>{aiRejectionData.user_friendly_category}</span>
                            </div>
                        )}

                        {aiRejectionData.reason && (
                            <div className="ai-reason-box">
                                <strong>Why (AI check of the satellite image):</strong>
                                <span>{aiRejectionData.reason}</span>
                            </div>
                        )}

                        {Array.isArray(aiRejectionData.visual_features_observed) && aiRejectionData.visual_features_observed.length > 0 && (
                            <div className="ai-reason-box">
                                <strong>Seen in the image:</strong>
                                <span>{aiRejectionData.visual_features_observed.join(", ")}</span>
                            </div>
                        )}

                        {typeof aiRejectionData.confidence === "number" && (
                            <p className="ai-modal-desc">
                                AI confidence: {Math.round(aiRejectionData.confidence * 100)}%. If this is farmland, redraw the boundary inside the cultivated area only.
                            </p>
                        )}

                        <div className="ai-modal-actions">
                            <button
                                className="ai-modal-btn-primary"
                                onClick={() => {
                                    setAiRejectionData(null);
                                    handleRedraw();
                                }}
                            >
                                <Trash2 size={16} />
                                <span>Try Another Region</span>
                            </button>
                        </div>
                    </div>
                </div>
            )}

            {/* AI Field Verification In-Progress Loading Modal */}
            {isVerifyingAI && (
                <div className="ai-verification-backdrop">
                    <div className="ai-verification-modal ai-verification-modal--loading">
                        <div className="ai-modal-icon-wrapper ai-modal-icon-wrapper--loading">
                            <Loader2 size={32} className="analysis-loading-spinner" />
                        </div>

                        <h3 className="ai-modal-title">Verifying selected field...</h3>

                        <p className="ai-modal-desc" style={{ marginBottom: 0 }}>
                            AI is checking whether the selected region appears to be agricultural farmland.
                        </p>
                    </div>
                </div>
            )}

            {/* AI Error Modal */}
            {aiErrorData && !aiRejectionData && (
                <div className="ai-verification-backdrop" onClick={() => setAiErrorData(null)}>
                    <div className="ai-verification-modal" onClick={(e) => e.stopPropagation()}>
                        <div className="ai-modal-icon-wrapper">
                            <AlertTriangle size={32} />
                        </div>

                        <h3 className="ai-modal-title">Verification Error</h3>

                        <p className="ai-modal-desc">
                            {aiErrorData}
                        </p>

                        <div className="ai-modal-actions">
                            <button
                                className="ai-modal-btn-secondary"
                                onClick={() => setAiErrorData(null)}
                            >
                                Cancel
                            </button>
                            <button
                                className="ai-modal-btn-primary"
                                onClick={() => {
                                    setAiErrorData(null);
                                    handleConfirmField();
                                }}
                            >
                                Retry Verification
                            </button>
                        </div>
                    </div>
                </div>
            )}
            
        </div>
    );
};

export default AreaSelection;
