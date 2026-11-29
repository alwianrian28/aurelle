import { useEffect, useRef, useState } from 'react';
import L from 'leaflet';
import 'leaflet/dist/leaflet.css';
import './LocationPicker.css';

export interface Point { latitude: number; longitude: number }

const JAKARTA: L.LatLngExpression = [-6.2, 106.82];
const pin = L.divIcon({ className: 'location-pin', iconSize: [28, 28], iconAnchor: [14, 28] });
/** Five decimals is about a metre: as fine as a pin on a street map can mean. */
const round = (n: number) => Math.round(n * 1e5) / 1e5;

/**
 * A map to mark exactly where a parcel goes (Leaflet, OpenStreetMap tiles). Click or tap the
 * map to drop the pin, drag it to adjust, or use the device's own location. Optional: instant
 * couriers need the pin, the regular ones do not.
 */
export default function LocationPicker({ value, onChange, labels }: {
  value: Point | null;
  onChange: (point: Point | null) => void;
  labels: { map: string; useMine: string; remove: string; denied: string; set: string; unset: string };
}) {
  const el = useRef<HTMLDivElement>(null);
  const map = useRef<L.Map | null>(null);
  const marker = useRef<L.Marker | null>(null);
  const change = useRef(onChange);
  useEffect(() => { change.current = onChange; });
  const [locating, setLocating] = useState(false);
  const [denied, setDenied] = useState(false);

  useEffect(() => {
    if (!el.current) return;
    // Scroll-wheel zoom stays off so the form keeps scrolling over the map.
    const m = L.map(el.current, { scrollWheelZoom: false }).setView(value ? [value.latitude, value.longitude] : JAKARTA, value ? 16 : 11);
    L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', { maxZoom: 19, attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors' }).addTo(m);
    m.on('click', (e) => change.current({ latitude: round(e.latlng.lat), longitude: round(e.latlng.lng) }));
    map.current = m;
    const resized = new ResizeObserver(() => m.invalidateSize({ animate: false }));
    resized.observe(el.current);
    return () => { resized.disconnect(); m.remove(); map.current = null; marker.current = null; };
    // The map is created once; later values move the pin in the effect below.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    const m = map.current;
    if (!m) return;
    if (!value) { marker.current?.remove(); marker.current = null; return; }
    const at: L.LatLngTuple = [value.latitude, value.longitude];
    if (marker.current) marker.current.setLatLng(at);
    else {
      marker.current = L.marker(at, { icon: pin, draggable: true, keyboard: false }).addTo(m);
      marker.current.on('dragend', () => { const p = marker.current!.getLatLng(); change.current({ latitude: round(p.lat), longitude: round(p.lng) }); });
    }
    if (!m.getBounds().contains(at)) m.setView(at, Math.max(m.getZoom(), 16));
  }, [value]);

  const useMine = () => {
    if (!navigator.geolocation) return setDenied(true);
    setLocating(true);
    setDenied(false);
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        setLocating(false);
        const point = { latitude: round(pos.coords.latitude), longitude: round(pos.coords.longitude) };
        change.current(point);
        map.current?.setView([point.latitude, point.longitude], 17);
      },
      () => { setLocating(false); setDenied(true); },
      { enableHighAccuracy: true, timeout: 10_000 },
    );
  };

  return (
    <div className="location-picker">
      <div ref={el} className="location-picker__map" role="application" aria-label={labels.map} />
      <div className="location-picker__bar">
        <span className={`location-picker__state${value ? ' is-set' : ''}`} role="status">{value ? labels.set : labels.unset}</span>
        <button type="button" id="addr-locate" className="link" onClick={useMine} disabled={locating}>{labels.useMine}</button>
        {value && <button type="button" id="addr-unpin" className="link" onClick={() => onChange(null)}>{labels.remove}</button>}
      </div>
      {denied && <span className="field-error" role="alert">{labels.denied}</span>}
    </div>
  );
}
