import React, { useEffect, useRef } from "react";
import { Link } from "react-router-dom";
import {
  ArrowRight,
  CalendarCheck,
  Check,
  ClipboardList,
  CloudSun,
  Droplets,
  History,
  Layers,
  MapPinned,
  Radar,
  Satellite,
  ScanSearch,
  Sprout,
  Wheat,
} from "lucide-react";
import "@fontsource/instrument-serif/latin-400.css";
import "@fontsource/instrument-serif/latin-400-italic.css";
import LeafMark from "../components/LeafMark";
import ApiService from "../services/api";
import "./Landing.css";

const FLOW = [
  { icon: MapPinned, title: "Field mapped", text: "Search, use GPS or draw. AI confirms it's farmland." },
  { icon: Satellite, title: "Satellites read", text: "8 months of cloud-masked Sentinel-2 images, plus the same weeks in past years." },
  { icon: Sprout, title: "Answers ready", text: "Crop with its basis, growth stage, water stress and the next irrigation." },
];

const FEATURES = [
  { icon: Wheat, tone: "amber", title: "Crop identification", text: "Official district crop statistics and the field's own crop cycle give a probability with its basis. You confirm the crop." },
  { icon: Sprout, tone: "mint", title: "Growth stage and sowing date", text: "Your sowing date (or the satellite green-up date), adjusted for this season's temperatures, gives the stage now and the next one." },
  { icon: Droplets, tone: "sky", title: "Crop water stress", text: "Leaf water and greenness compared with your field in the same weeks of past years, and a soil water balance from your last irrigation." },
  { icon: Layers, tone: "mint", title: "10 m pixel maps", text: "Canopy and leaf-water maps of your field, so you can spot the dry corner, not just the average." },
  { icon: CloudSun, tone: "sky", title: "Irrigation date and amount", text: "FAO-56 crop water use with the 7-day forecast: when to irrigate and how many millimetres, for your crop and soil." },
  { icon: History, tone: "amber", title: "Field library", text: "Every field you map is saved. Re-open it any time and run the analysis again." },
];

const STEPS = [
  { icon: MapPinned, title: "Draw your field", text: "Search your village or use GPS, then trace the boundary on satellite imagery. AgriSense checks it's farmland before saving." },
  { icon: Satellite, title: "Satellites scan it", text: "Sentinel-2 images from the last 8 months and from the same weeks in earlier years are read for exactly that boundary. Clouds, haze and the field edge are left out." },
  { icon: ClipboardList, title: "Confirm and read", text: "Confirm the crop and sowing date. The report shows the growth stage, water stress and how each result was reached." },
  { icon: CalendarCheck, title: "Act on time", text: "Enter your last irrigation to get the date and amount of the next one, and use the forecast to plan spraying and field work." },
];

// Leaf-water percentile against the field's own past years (US Drought Monitor percentile classes)
const STRESS_SCALE = [
  { label: "No stress", range: "≥ 30th", color: "#2563eb" },
  { label: "Low", range: "20–30th", color: "#16a34a" },
  { label: "Moderate", range: "10–20th", color: "#ca8a04" },
  { label: "High", range: "5–10th", color: "#ea580c" },
  { label: "Severe", range: "< 5th", color: "#dc2626" },
];

const SIGNALS = [
  { k: "Root zone", label: "FAO-56 soil water balance since your last irrigation. Decides when you have entered it." },
  { k: "NDMI", label: "Leaf water compared with the same weeks in past years (percentile)." },
  { k: "VCI", label: "Greenness within the field's own range for this time of year." },
  { k: "TCI / VHI", label: "Landsat surface temperature against past years, combined with VCI." },
];

const Landing: React.FC = () => {
  const signedIn = ApiService.isAuthenticated();

  const primary = signedIn
    ? { to: "/home", label: "Open dashboard" }
    : { to: "/register", label: "Get started" };

  const pageRef = useRef<HTMLDivElement>(null);
  const stepsRef = useRef<HTMLOListElement>(null);

  // "How it works" scroll effects:
  //  1. elements marked .lp-reveal fade up the first time they scroll into view
  //  2. each step card stays stuck while the next slides over it; the covered card
  //     shrinks and darkens a little (--covered goes 0 → 1), so they pile up like a deck
  useEffect(() => {
    const page = pageRef.current;
    const list = stepsRef.current;
    if (!page || !list) return;

    const reveal = new IntersectionObserver(
      (entries) =>
        entries.forEach((entry) => {
          if (entry.isIntersecting) {
            entry.target.classList.add("is-in");
            reveal.unobserve(entry.target);
          }
        }),
      { root: page, threshold: 0.15 },
    );
    page.querySelectorAll(".lp-reveal").forEach((el) => reveal.observe(el));

    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      return () => reveal.disconnect();
    }

    const cards = Array.from(list.querySelectorAll<HTMLElement>(".lp-step"));
    let frame = 0;
    const update = () => {
      frame = 0;
      cards.forEach((card, i) => {
        const next = cards[i + 1];
        if (!next) return;
        const a = card.getBoundingClientRect();
        const b = next.getBoundingClientRect();
        const covered = Math.min(1, Math.max(0, (a.bottom - b.top) / a.height));
        card.style.setProperty("--covered", covered.toFixed(3));
      });
    };
    const onScroll = () => {
      if (!frame) frame = requestAnimationFrame(update);
    };

    page.addEventListener("scroll", onScroll, { passive: true });
    update();
    return () => {
      page.removeEventListener("scroll", onScroll);
      cancelAnimationFrame(frame);
      reveal.disconnect();
    };
  }, []);

  return (
    <div className="lp" ref={pageRef}>
      {/* ---------- Floating nav ---------- */}
      <header className="lp-nav">
        <div className="lp-nav-bar">
          <Link to="/" className="lp-brand" aria-label="AgriSense home">
            <span className="lp-brand-mark"><LeafMark size={18} /></span>
            agrisense
          </Link>
          <nav className="lp-links" aria-label="Sections">
            <a href="#features">Features</a>
            <a href="#how">How it works</a>
            <a href="#science">The science</a>
          </nav>
          <div className="lp-nav-cta">
            {!signedIn && <Link to="/login" className="lp-signin">Sign in</Link>}
            <Link to={primary.to} className="lp-btn lp-btn--sm">
              {primary.label}
              <ArrowRight size={15} />
            </Link>
          </div>
        </div>
      </header>

      {/* ---------- Hero ---------- */}
      <section className="lp-hero">
        <span className="lp-pill">
          <ScanSearch size={14} />
          Satellite crop intelligence for Punjab
        </span>

        <h1 className="lp-title">
          <span>Know what your <em>field</em> needs.</span>
          <span className="lp-title-accent">From <em>satellites</em>, not guesswork.</span>
        </h1>

        <p className="lp-lead">
          AgriSense reads <strong>Sentinel-2, Sentinel-1 radar, Landsat thermal and ECMWF weather</strong> for the
          exact field you draw, then turns them into <span className="lp-hl">crop, growth stage and water stress answers</span>.
        </p>

        <div className="lp-actions">
          <Link to={primary.to} className="lp-btn lp-btn--lg">{primary.label}</Link>
          <a href="#how" className="lp-btn lp-btn--ghost lp-btn--lg">See how it works</a>
        </div>

        <ol className="lp-flow" aria-label="How AgriSense works">
          {FLOW.map((step, i) => {
            const Icon = step.icon;
            return (
              <React.Fragment key={step.title}>
                <li className="lp-flow-card">
                  <span className="lp-tile lp-tile--mint"><Icon size={18} /></span>
                  <div>
                    <strong>{step.title}</strong>
                    <span>{step.text}</span>
                  </div>
                </li>
                {i < FLOW.length - 1 && (
                  <li className="lp-flow-link" aria-hidden="true">
                    <i />
                    <span><Check size={12} strokeWidth={3} /></span>
                    <i />
                  </li>
                )}
              </React.Fragment>
            );
          })}
        </ol>
      </section>

      {/* ---------- Statement band ---------- */}
      <section className="lp-band">
        <div className="lp-container lp-statement">
          <p>
            AgriSense is the eye in the sky for your farm. <span>It reads the satellites already passing over
            Punjab every few days, and turns their images into plain answers about each field you own.</span>
          </p>
          <p>
            For farmers, agronomists and cooperatives. <span>No soil probes, no drones, no guessing which field
            needs water first. Draw a boundary once and check back whenever you need to.</span>
          </p>
        </div>
      </section>

      {/* ---------- Features ---------- */}
      <section className="lp-section" id="features">
        <div className="lp-container">
          <div className="lp-head">
            <h2>From satellite pixels to <em>confident field decisions</em></h2>
            <p>Everything AgriSense does is built to shorten the path from imagery to action.</p>
          </div>
          <div className="lp-features">
            {FEATURES.map((f) => {
              const Icon = f.icon;
              return (
                <article key={f.title} className="lp-feature">
                  <span className={`lp-tile lp-tile--${f.tone}`}><Icon size={18} /></span>
                  <h3>{f.title}</h3>
                  <p>{f.text}</p>
                </article>
              );
            })}
          </div>
        </div>
      </section>

      {/* ---------- How it works ---------- */}
      <section className="lp-how" id="how">
        <div className="lp-container lp-how-grid">
          <div className="lp-how-intro lp-reveal">
            <h2>Draw. Scan. Read. <em>Act.</em></h2>
            <p>Map a field once. AgriSense does the satellite work and gives you answers you can act on.</p>
            <Link to={primary.to} className="lp-btn lp-btn--light">
              {primary.label}
              <ArrowRight size={15} />
            </Link>
          </div>
          {/* Cards stick one over another while scrolling (see the scroll effect above) */}
          <ol className="lp-steps" ref={stepsRef}>
            {STEPS.map((step, i) => {
              const Icon = step.icon;
              return (
                <li
                  key={step.title}
                  className="lp-step lp-reveal"
                  style={{ "--i": i } as React.CSSProperties}
                >
                  <span className="lp-step-icon"><Icon size={20} /></span>
                  <span className="lp-step-num">0{i + 1}</span>
                  <h3>{step.title}</h3>
                  <p>{step.text}</p>
                </li>
              );
            })}
            {/* Keeps the finished stack pinned on screen for a while before it scrolls away */}
            <li className="lp-steps-hold" aria-hidden="true" />
          </ol>
        </div>
      </section>

      {/* ---------- Science ---------- */}
      <section className="lp-section" id="science">
        <div className="lp-container lp-science">
          <div>
            <span className="lp-pill lp-pill--left"><Radar size={14} /> The science</span>
            <h2>Water stress, <em>compared with your own field</em></h2>
            <p>
              Each signal compares the crop with the same field in the same weeks of earlier years. A missing signal is
              shown as missing, never filled in. Bare or harvested fields are not reported as stressed.
            </p>
            <ul className="lp-weights">
              {SIGNALS.map((w) => (
                <li key={w.k}>
                  <span><strong>{w.k}</strong> {w.label}</span>
                </li>
              ))}
            </ul>
          </div>
          <div className="lp-card">
            <h3>Stress classes (leaf-water percentile)</h3>
            <div className="lp-scale">
              {STRESS_SCALE.map((s) => (
                <span key={s.label} style={{ background: s.color }} />
              ))}
            </div>
            <ul className="lp-scale-legend">
              {STRESS_SCALE.map((s) => (
                <li key={s.label}>
                  <strong>{s.label}</strong>
                  <span>{s.range}</span>
                </li>
              ))}
            </ul>
            <div className="lp-stats">
              <div><strong>10 m</strong><span>pixel size</span></div>
              <div><strong>8</strong><span>months of imagery</span></div>
              <div><strong>2019+</strong><span>baseline years</span></div>
            </div>
          </div>
        </div>
      </section>

      {/* ---------- Final CTA ---------- */}
      <section className="lp-final">
        <h2>Start with <em>one field</em>.</h2>
        <p>Create an account, draw a boundary, and get your first report in a few minutes.</p>
        <div className="lp-actions">
          <Link to={primary.to} className="lp-btn lp-btn--lg">{primary.label}</Link>
          {!signedIn && <Link to="/login" className="lp-btn lp-btn--ghost lp-btn--lg">Sign in</Link>}
        </div>
      </section>

      <footer className="lp-footer">
        <div className="lp-container lp-footer-inner">
          <span className="lp-brand lp-brand--sm">
            <span className="lp-brand-mark"><LeafMark size={15} /></span>
            agrisense
          </span>
          <p>Satellite data: Copernicus Sentinel-1/2 and USGS Landsat via Google Earth Engine. Weather: ECMWF IFS via Open-Meteo. Crop statistics: DES / UPAg, Government of India. Soil: OpenLandMap. Currently for fields in Punjab, India.</p>
        </div>
      </footer>
    </div>
  );
};

export default Landing;
